"""Mevcut Voxel adaptörlerini geçici proje, sabit testler ve belgelerle ölç."""
import json, tempfile, time
from pathlib import Path
from unittest.mock import patch
import model_olc as bench
from model_olc import ajan, dosya, motor, gorev
import medya

def verify(temp,engine):
    root=temp/"demo"
    root.mkdir()
    session=ajan.Session(engine,root=root)
    memo=gorev.Lessons(root)
    memo.settings(training=True)
    source=root/"hesap.py"
    original="def toplam(a,b):return a-b\n"
    source.write_text(original,"utf8")
    checks={"test_pozitif.py":"assert toplam(3,5)==8",
            "test_negatif.py":"assert toplam(-3,-4)==-7"}
    tests={k:"from hesap import toplam\n"+v+"\n" for k,v in checks.items()}
    for name,data in tests.items():(root/name).write_text(data,"utf8")
    def permit(kind,name,*args,**kwargs):
        if kind=="write" and name=="Ders Notu":return
        if kind=="write" and name=="hesap.py":return
        if kind=="run" and name in tests and (root/name).read_text("utf8")==tests[name]:
            code="".join(source.read_text("utf8").split())
            if code in ("deftoplam(a,b):returna-b","deftoplam(a,b):returna+b"):return
        raise ValueError("Deneme yalnız sabit toplama görevine izin veriyor.")
    session.confirm=permit
    result={}
    def ask(q,mode="assistant",doc=""):
        session.reset()
        start=time.monotonic()
        session.work(q,mode,"",media=doc)
        last=session.messages[-1]
        print(mode,round(time.monotonic()-start,1),last["text"][:150],flush=True)
        return last["text"] if last["kind"]=="assistant" else ""
    result["clock"]=ask("Saat 14.25'te başlayan toplantı 45 dakika sonra biterse saat kaç olur? Yalnız SS:DD yaz.").strip()=="15:10"
    folder=medya.folder(session)
    pdf=medya.create(folder,"pdf",title="Rapor",text="Deneme verisi\n"*950+"Kutu sayısı 5729.")
    answer=ask("Belgede 'Kutu sayısı' ifadesini ara. Kaç kutu var? Sayfa numarasını da ver.",doc=pdf)
    result["pdf_search"]="5729" in answer and any(m["text"].startswith("PDF incelendi") for m in session.messages)
    short=medya.create(folder,"pdf",title="Konu",text="KNN en yakın komşulara dayanır. Karar ağacı veriyi kurallarla böler.\n"*50)
    ask("KNN ve karar ağaçlarını karşılaştır, Ders Notu başlıklı kısa bir PDF oluştur.",doc=short)
    result["pdf_create"]=any("KNN" in medya.pdf_inspect(folder,p.name).upper() for p in folder.glob("Ders Notu*.pdf"))
    ask("Önce test_pozitif.py dosyasını çalıştır. hesap.py dosyasını düzelt ve test_pozitif.py ve test_negatif.py dosyalarını çalıştır. run_python kullan.","coder")
    events=[(m["text"],m["detail"].splitlines()[0]) for m in session.messages if m["text"].startswith("Python çalıştı")]
    print(events,flush=True)
    result["initial_failure"]=bool(events and events[0][1]=="Çıkış kodu 1")
    result["two_tests"]=all(any(title.endswith(n) and code=="Çıkış kodu 0" for title,code in events) for n in tests)
    result["learning"]=memo.examples.exists()
    if session.changes:session.undo_last()
    result["undo"]=source.read_text("utf8")==original and result["two_tests"]
    return result

if __name__=="__main__":
    engine=motor.ModeEngine()
    with tempfile.TemporaryDirectory() as tmp, patch.object(ajan,"notes",return_value=[]), patch.object(ajan,"get_prefs",return_value=""), patch.object(ajan,"near_example",return_value=None):
        motor.DATA=dosya.DATA=Path(tmp)
        motor.child_guard()
        try:
            engine.start()
            if not engine.ready:raise RuntimeError(engine.status)
            result=verify(Path(tmp),engine)
            print(json.dumps(result),flush=True)
            if not all(result.values()):raise SystemExit(1)
        finally:engine.close()
