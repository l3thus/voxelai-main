import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, dosya, gorev
from testler.test_gorev import tool, PLAN, END

class Evidence(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"demo"
        self.root.mkdir()
        self.input=self.root/"tablo.csv"
        self.input.write_text("Kum,Emre","utf8")
        self.output=self.root/"hedef.txt"
        self.enterContext(patch.object(dosya,"DATA",self.root.parent/"data"))
        for name,value in (("get_prefs",""),("notes",[]),("near_example",None)):
            self.enterContext(patch.object(ajan,name,return_value=value))
        self.engine=Mock(ctx=12288,ready=True,vision=False)
        self.s=ajan.Session(self.engine,root=self.root,automatic=True)
        self.ask="Projedeki kayıtlardan Kum sahibini bul. hedef.txt dosyasına sadece ismi yaz."
        self.read=tool("read_file","tablo.csv")
        self.write=tool("write_file","hedef.txt",content="Emre")

    def work(self,actions):
        self.engine.chat.side_effect=actions
        self.s.work(self.ask,"coder","")
        last=self.s.messages[-1]
        self.assertEqual(last["kind"],"assistant",last)
        return last["text"]

    def test_early_answer_requires_read_and_save(self):
        result=self.work([PLAN,END,self.read,self.write,END])
        self.assertEqual(self.output.read_text("utf8"),"Emre")
        self.assertIn("Bitti",result)

    def test_cannot_write_without_evidence(self):
        self.work([PLAN,self.write,END,END])
        self.assertFalse(self.output.exists())

    def test_stale_source_before_write(self):
        def actions():
            yield PLAN
            yield self.read
            self.input.write_text("Kum,Asli","utf8")
            yield self.write
        self.assertIn("Kaynak değişti",self.work(actions()))
        self.assertFalse(self.output.exists())

    def test_stale_source_after_write(self):
        def actions():
            yield PLAN
            yield self.read
            yield self.write
            self.input.write_text("Kum,Ece","utf8")
            yield END
        self.assertIn("geçersiz",self.work(actions()))

    def test_resume_reopens_stale_result(self):
        def actions():
            yield PLAN
            yield self.read
            yield self.write
            self.input.write_text("Kum,Ece","utf8")
            yield END
        self.work(actions())
        self.assertTrue(self.s.resume)
        self.ask="Devam et"
        self.assertNotIn("Bitti",self.work([END,END,END]))
        self.assertEqual(self.output.read_text("utf8"),"Emre")
        self.work([self.read,tool("read_file","hedef.txt"),
                   tool("write_file","hedef.txt",content="Ece"),END])
        self.assertEqual(self.output.read_text("utf8"),"Ece")

    def test_change_during_preview(self):
        def change(*args):
            self.input.write_text("Kum,Fatma","utf8")
        self.s.confirm=change
        self.work([PLAN,self.read,self.write,END,END])
        self.assertFalse(self.output.exists())
        self.assertIn("Onay sırasında kaynak değişti",str(self.s.messages))

    def test_source_code_allowed_but_test_is_not_source(self):
        sources=gorev.Progress(ajan.normal(self.ask),True,True).sources
        sources.observe("test_girdi.py","v1")
        self.assertFalse(sources.read)
        sources.observe("girdi.py","v2")
        self.assertEqual(sources.read,{"girdi.py":"v2"})

    def test_every_named_source_is_required(self):
        self.ask="Tablo.csv ve ekip.txt dosyalarını karşılaştır. hedef.txt dosyasına ismi yaz."
        (self.root/"ekip.txt").write_text("Emre","utf8")
        self.work([PLAN,self.read,self.write,tool("read_file","ekip.txt"),self.write,END])
        self.assertEqual(self.output.read_text("utf8"),"Emre")
        self.assertNotIn("write_file",{t["function"]["name"] for t in self.engine.chat.call_args_list[2].args[1]})

    def test_unrelated_write_and_readonly(self):
        self.assertFalse(gorev.Progress("a.txt dosyasina merhaba yaz",True,False).targets)
        self.assertFalse(gorev.Progress(ajan.normal(self.ask),False,False).targets)

    def test_grading_requires_correct_order_and_content(self):
        from testler.bagimsiz_9b import grade
        read=dict(kind="step",text="Okundu • a.txt")
        save=dict(kind="step",text="Kaydedildi • sonuc.txt")
        ok=dict(kind="step",text="Python çalıştı • test_bicim.py",detail="Çıkış kodu 0")
        fail=dict(ok,detail="Çıkış kodu 1")
        reply=dict(kind="assistant",text="Bitti")
        def passed(events,answer="KORU"):
            return grade(["a.txt"],"KORU",answer,events+[reply])["passed"]
        self.assertTrue(passed([read,save,ok]))
        self.assertFalse(passed([read,save,ok],"YANL"))
        self.assertFalse(passed([read,save,ok,fail]))
        self.assertFalse(passed([read,save,ok,save]))
        self.assertFalse(passed([save,read,ok]))
