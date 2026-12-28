"""Gerçek modeli yalnızca geçici bir örnekte dene. Üretilen rastgele kod çalışmaz."""
from pathlib import Path
import shutil, tempfile, sys, time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from motor import Engine, child_guard
import dosya
from ajan import Session

def test(session, prompt, agent=True, attachment=""):
    start=time.monotonic()
    index=len(session.messages)
    session.ask(prompt,agent,attachment)
    while session.active:
        p=session.pending
        if p and session.answer is None:
            print("ONAY",p["kind"],p["name"],p["diff"][:450],flush=True)
            if p["kind"]=="run":
                ok=p["name"]=="test_hesap.py" and (session.root/"test_hesap.py").read_bytes()==(dosya.ATOLYE/"test_hesap.py").read_bytes() and (session.root/"hesap.py").read_text().strip()=="def toplam(a, b):\n    return a + b"
            else:
                ok=p["name"] in ("hesap.py","liste.txt","merhaba.py")
            session.decide(p["id"],ok)
        if time.monotonic()-start>160:
            session.cancel()
            raise TimeoutError
        time.sleep(.15)
    print("SONUÇ",round(time.monotonic()-start,2),"sn",session.engine.speed,"tok/sn",session.messages[index:],flush=True)

if __name__=="__main__":
    child_guard()
    engine=Engine()
    try:
        engine.start()
        assert engine.ready,engine.status
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            dosya.DATA=root/"_backup"
            p=dosya.ATOLYE/"test_hesap.py"
            assert dosya.digest(p.read_bytes())=="7d3145d745644eb5701bab6c2835a4f9d687e79c1f24bdcc3d9f7939f7678cbc","Örnek test değişmiş."
            shutil.copy(p,root)
            (root/"hesap.py").write_bytes(b"def toplam(a, b):\n    return a - b\n")
            original=(root/"hesap.py").read_bytes()
            s=Session(engine,root=root)
            test(s,"hesap.py içindeki toplama hatasını düzelt ve test_hesap.py dosyasını çalıştır.")
            assert any("Çıkış kodu 0" in m.get("detail","") for m in s.messages)
            s.undo_last()
            assert (root/"hesap.py").read_bytes()==original
            s.reset()
            test(s,"merhaba.py adında yeni bir dosya oluştur. Python ile Merhaba Dünya yazdırsın.")
            assert (root/"merhaba.py").exists()
            s=Session(engine,mobile=True,root=root)
            (root/"liste.txt").write_text("ekmek\nsüt\nelma\n",encoding="utf8")
            test(s,"Bu listeyi alfabetik sırala, aynı dosyaya kaydet.",True,"liste.txt")
            assert dosya.read(root,"liste.txt").strip()=="ekmek\nelma\nsüt"
            test(s,"Yarın için 3 maddelik ders programı öner.",False)
    finally:
        engine.close()

