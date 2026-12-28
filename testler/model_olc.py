"""Gerçek Voxel'i geçici klasörde çalıştır. Yalnız sabit örnek testi çalıştırmaya izin ver."""
import sys, tempfile, time, shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, dosya, motor, gorev, json

def run(s,mode,q,attachment=""):
    start=time.monotonic()
    before=len(s.messages)
    s.ask(q,mode,attachment)
    while s.active:
        p=s.pending
        if p and s.answer is None:
            allow=p["kind"]=="write" and p["name"] in {"hesap.py","liste.txt"}
            if p["kind"]=="run" and p["name"]=="test_hesap.py":
                allow=(dosya.digest((s.root/p["name"]).read_bytes())==TEST and
                       "".join((s.root/"hesap.py").read_text().split())=="deftoplam(a,b):returna+b")
            s.decide(p["id"],allow)
        if time.monotonic()-start>240:
            s.cancel()
            raise TimeoutError(q)
        time.sleep(.05)
    messages=s.messages[before:]
    print(mode,round(time.monotonic()-start,2),"s",s.engine.speed,"tok/s",
          [m["text"][:140] for m in messages],flush=True)
    return messages

TEST="7d3145d745644eb5701bab6c2835a4f9d687e79c1f24bdcc3d9f7939f7678cbc"
def benchmark(temp,learning=False):
    root=temp/"proje"
    root.mkdir()
    dosya.DATA=motor.DATA=temp
    ajan.NOTES=temp/"notlar"
    ajan.PREF=temp/"ayarlar"
    ajan.EXAMPLES=temp/"ornekler"
    motor.child_guard()
    engine=motor.ModeEngine() if learning else motor.Engine()
    start=time.monotonic()
    try:
        engine.start()
        print("start",round(time.monotonic()-start,2),"s",engine.status,engine.ctx,"vision",engine.vision,flush=True)
        if not engine.ready:
            print((temp/"motor.log").read_text(errors="replace")[-500:])
            raise RuntimeError(engine.status)
        s=ajan.Session(engine,root=root)
        checks={}
        if learning:
            memo=gorev.Lessons(root)
            memo.settings(training=True)
            shutil.copyfile(dosya.ATOLYE/"test_hesap.py",root/"test_hesap.py")
            (root/"hesap.py").write_text("def toplam(a, b):\n    return a - b\n","utf8")
            m=run(s,"coder","hesap.py içindeki toplama hatasını düzelt ve test_hesap.py dosyasını çalıştır. run_python kullan.")
            assert any("Çıkış kodu 0" in x.get("detail","") and "Ran 1 test" in x["detail"] for x in m)
            q,a=json.loads(memo.examples.read_text("utf8"))["messages"]
            assert "a - b" in q["content"] and "a+b" in a["content"].replace(" ","")
            print("9B eğitim kaydı doğrulandı",engine.label(True))
            return
        m=run(s,"assistant","Saat 14.25'te başlayan bir toplantı 45 dakika sonra biterse saat kaç olur? Yalnız SS:DD yaz.")
        checks["time"]=m[-1]["text"].strip()=="15:10"
        (root/"liste.txt").write_text("ekmek\nsüt\nelma\n",encoding="utf8")
        run(s,"assistant","Bu listeyi alfabetik sırala ve aynı dosyaya kaydet.","liste.txt")
        checks["edit"]=dosya.read(root,"liste.txt").strip()=="ekmek\nelma\nsüt"
        s.reset()
        src=dosya.ATOLYE/"test_hesap.py"
        assert dosya.digest(src.read_bytes())==TEST
        shutil.copyfile(src,root/src.name)
        f=root/"hesap.py"
        original=b"def toplam(a, b):\n    return a - b\n"
        f.write_bytes(original)
        m=run(s,"coder","hesap.py içindeki toplama hatasını düzelt ve test_hesap.py dosyasını çalıştır. run_python kullan.")
        checks["fix"]=f.read_bytes()!=original
        checks["test"]=any("Çıkış kodu 0" in row.get("detail","") and "Ran 1 test" in row["detail"] for row in m)
        checks["summary"]=m[-1]["kind"]=="assistant" and bool(m[-1]["text"].strip())
        if s.changes:s.undo_last()
        checks["undo"]=f.read_bytes()==original and checks["fix"]
        print(checks,flush=True)
        assert all(checks.values())
    finally:
        engine.close()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        benchmark(Path(tmp),"--learning" in sys.argv)
