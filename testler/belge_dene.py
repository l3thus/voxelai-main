"""Geçici paylaşım klasöründen gerçek modele belge ve görsel soruları sorar."""
import sys, tempfile, time, zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, medya, motor, esitle

def run(root):
    motor.DATA=root
    esitle.ROOT=root/"paylasim"
    motor.child_guard()
    engine=motor.Engine()
    try:
        engine.start()
        assert engine.ready,engine.status
        s=ajan.Session(engine,mobile=True,root=root)
        s.device=lambda:"a"*40
        folder=medya.folder(s)
        pdf=medya.create(folder,"pdf",title="Haftalık rapor",text="Kutu sayısı 3987.")
        img=medya.create(folder,"card",title="Kutu sayısı 7452",text="Sevkiyat")
        cases=[(pdf,"3987"),(img,"7452")]
        for ext,part,n in [("docx","word/document.xml","1936"),("pptx","ppt/slides/slide1.xml","5247"),("xlsx","xl/worksheets/sheet1.xml","2746")]:
            name="deneme."+ext
            with zipfile.ZipFile(folder/name,"w") as z:
                tag=f"<row><c r='A1'><v>Kutu sayısı</v></c><c r='B1'><v>{n}</v></c></row>" if ext=="xlsx" else f"<p><t>Kutu sayısı {n}</t></p>"
                z.writestr(part,f"<root>{tag}</root>")
            cases.append((name,n))
        for name,n in cases:
            s.reset()
            s.ask("Ekteki kutu sayısı kaç? Sadece rakamları yaz.","assistant",media=name)
            start=time.monotonic()
            while s.active:
                if s.pending:s.decide(s.pending["id"],False)
                if time.monotonic()-start>80:raise TimeoutError(name)
                time.sleep(.05)
            msg=s.messages[-1]
            print(name,msg["kind"],msg["text"][:120],flush=True)
            assert msg["kind"]=="assistant" and n in msg["text"].replace(".","").replace(",","")
    finally:
        engine.close()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
