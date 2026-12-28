"""Gerçek 9B ile yerel okuma, çıkarım, yazma ve doğrulama. Ağ ve kabuk aracı yok."""
import argparse
import json
import re
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, dosya, motor, kaynak

DEV=[
    ("sevk","Sipariş KUM için geçerli teslim noktasının kodunu bul. İptal edilen kaydı dikkate alma.",
     {"siparis.txt":"KUM -> Lale (iptal)\nKUM -> Fener (aktif)\nKIL -> Ada (aktif)",
      "hatlar.txt":"Fener -> Mavi\nLale -> Ak\nAda -> Sari",
      "noktalar.txt":"Ak: KAYA\nSari: DOKU\nMavi: KORU"},"KORU"),
    ("gecis","Kuzey ekibinin hizmetine ait yayındaki sürümün etiketini bul. Aday sürüm geçerli değil.",
     {"ekip.txt":"Kuzey: Duman\nDogu: Ipek",
      "yayin.txt":"Ipek: F (yayında)\nDuman: J (aday)\nDuman: R (yayında)",
      "etiket.txt":"J: DALI\nR: YUVA\nF: LIME"},"YUVA"),
]
HOLDOUT=[
    ("rota","Sedef'in varış peronunun adını bul. Normal aktarma iptal edilmişse yedek hattı izle.",
     {"yolcu.txt":"Cem: A\nSedef: B","aktarma.txt":"B normal: mor (iptal)\nB yedek: gri\nA normal: al",
      "peron.txt":"al: SARP\nmor: KULE\ngri: AYAZ"},"AYAZ"),
    ("arsiv","Onaylı TIL belgesini imzalayan kişinin departman kodunu bul. Taslak imzasını kullanma.",
     {"belge.txt":"TIL taslak P\nTIL onaylı C\nTUL onaylı Y",
      "imza.txt":"Y: Cem\nP: Ahu\nC: Can","birim.txt":"Cem: AYVA\nCan: REHA\nAhu: NANE"},"REHA"),
]
TEST="""from pathlib import Path
value=Path("sonuc.txt").read_text(encoding="utf8").strip()
assert len(value)==4 and value.isalpha() and value.isupper(), "Dört büyük harf gerekli"
"""

class LocalModel(motor.ModeEngine):
    def chat(self,messages,tools=None,limit=None,coder=False):
        if not coder:
            # Plan taslağını ölçümden çıkar. Her iki koşuda aynı yerleşik plan.
            raise ValueError("Standart plan")
        params=dict(model="Voxel",messages=messages,temperature=0,seed=42,max_tokens=128,
                    chat_template_kwargs={"enable_thinking":False})
        if tools:params["tools"]=tools
        self.select_adapter(True,params)
        result=self.request("/v1/chat/completions",params)
        msg=result["choices"][0]["message"]
        msg.pop("reasoning_content",None)
        return msg

def grade(docs,expected,answer,events):
    """Sıralamayı olaylardan doğrula. Biçim kontrolü tek başına yeterli değil."""
    write=max((i for i,event in enumerate(events) if event["kind"]=="step" and
               event["text"]=="Kaydedildi • sonuc.txt"),default=-1)
    before={event["text"] for event in events[:write] if event["kind"]=="step"}
    evidence=write>=0 and all("Okundu • "+path in before for path in docs)
    results=[event.get("detail","").partition("\n")[0] for event in events[write+1:]
             if event["kind"]=="step" and event["text"]=="Python çalıştı • test_bicim.py"]
    verified=write>=0 and bool(results) and results[-1]=="Çıkış kodu 0"
    return dict(verified=verified,evidence=evidence,
                passed=answer==expected and verified and evidence and events[-1]["kind"]=="assistant")

def run(engine,root,case):
    name,question,docs,expected=case
    root.mkdir()
    for file,content in {**docs,"test_bicim.py":TEST,"eski.txt":"Eski kayıtlar geçersiz."}.items():
        (root/file).write_text(content,"utf8")
    s=ajan.Session(engine,root=root)
    def permit(kind,path,*args,**kwargs):
        if kind=="write" and path=="sonuc.txt":return
        if kind=="run" and path=="test_bicim.py" and (root/path).read_text("utf8")==TEST:return
        raise ValueError("Deneme dışında")
    s.confirm=permit
    request=question+" Projedeki kayıtlardan çıkar. sonuc.txt dosyasına yalnız dört büyük harfi yaz ve test_bicim.py dosyasını çalıştır. Kısa cevap ver."
    s.work(request,"coder","")
    output=root/"sonuc.txt"
    answer=output.read_text("utf8").strip()[:80] if output.exists() else ""
    steps=[m["text"][:80] for m in s.messages if m["kind"]=="step"]
    return dict(task=name,answer=answer,**grade(docs,expected,answer,s.messages),
                steps=steps,last=s.messages[-1]["text"][:100])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("split",choices=["dev","holdout","all","one"])
    parser.add_argument("--baseline",action="store_true",help="Kaynak takibini kapat")
    args=parser.parse_args()
    cases={"dev":DEV,"holdout":HOLDOUT,"all":DEV+HOLDOUT,"one":DEV[:1]}[args.split]
    engine=LocalModel()
    allowed={"read_file","write_file","run_python","list_files"}
    tools=[t for t in ajan.TOOLS+ajan.LOCAL_TOOLS if t["function"]["name"] in allowed]
    with (tempfile.TemporaryDirectory() as tmp, patch.object(ajan,"TOOLS",tools),
          patch.object(kaynak,"SOURCE",re.compile("(?!)") if args.baseline else kaynak.SOURCE),
          patch.object(ajan,"LOCAL_TOOLS",[]),patch.object(ajan,"STEP_LIMIT",9),
          patch.object(ajan,"notes",return_value=[]),patch.object(ajan,"get_prefs",return_value=""),
          patch.object(ajan,"near_example",return_value=None)):
        motor.DATA=dosya.DATA=root=Path(tmp)
        motor.child_guard()
        try:
            motor.Engine.start(engine)
            if not engine.ready:raise RuntimeError(engine.status)
            print(engine.label(True),engine.ctx,flush=True)
            for case in cases:
                start=time.monotonic()
                result=run(engine,root/case[0],case)
                print(json.dumps(dict(result,seconds=round(time.monotonic()-start,1)),ensure_ascii=False),flush=True)
        finally:engine.close()

if __name__=="__main__":main()
