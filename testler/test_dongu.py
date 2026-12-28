"""Çevrimdışı öğrenme döngüsü, model seçimi ve geri dönüş."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"Egitim9B"))
import dongu,kabul,alistirma
import motor,surum,egitim,ajan

class Cycle(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)
        self.models=self.data/"model"
        self.models.mkdir()
        self.base=self.models/surum.DEFAULT
        self.base.write_bytes(b"base")
        self.new=self.models/"Voxel-1999999999.gguf"
        self.new.write_bytes(b"new")
        self.old=[True]*5+[False]
        self.good=[True]*6
        self.report=dict(initial_loss=2.1,final_loss=1.5)
        self.enterContext(patch.object(motor,"DATA",self.data))
        self.enterContext(patch.object(motor,"LORA_500",self.base))

    def test_package(self):
        path=self.data/"dogrulanmis"/"test.jsonl"
        for i in range(6):self.assertFalse(egitim.record(path,f"{i} ile çarp","x=0",f"x=a*{i}"))
        with contextlib.redirect_stdout(io.StringIO()):folder=dongu.prepare(self.data)
        book=json.loads((folder/"Voxel_Gorev_9B.ipynb").read_text("utf8"))
        code="\n".join("".join(c["source"]) for c in book["cells"] if c["cell_type"]=="code")
        self.assertIn(dongu.fingerprint(folder),code)
        self.assertIn("dataset=DATASET",code)
        self.assertIn("if current!=DATASET",code)
        self.assertIn("GPU_KARSILASTIR.cmd",str(book["cells"][-1]))
        self.assertNotIn("runner",code)
        report=dict(self.report,dataset=dongu.fingerprint(folder),train_count=5,test_count=1,
                    model=dongu.colab.MODEL,revision=dongu.colab.REVISION)
        q,a=json.loads((folder/"sinama.jsonl").read_text("utf8"))["messages"]
        report["examples"]=[dict(context=[q],reference=a["content"])]
        self.assertRaises(ValueError,dongu.dataset,self.data,dict(report,examples=[]))
        self.assertEqual(dongu.dataset(self.data,report)[0],folder)
        archive=self.data/"test.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("karsilastirma.json",json.dumps(dict(report,final_loss=3)))
            z.writestr("adapter_model.safetensors",b"unused")
            z.writestr("adapter_config.json","{}")
        with patch.object(dongu,"compare") as compare,contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(dongu.install(archive))
            compare.assert_not_called()
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("karsilastirma.json",json.dumps(report))
            z.writestr("adapter_model.safetensors",b"test")
            z.writestr("adapter_config.json","{}")
        def convert(args,check):
            self.assertTrue(check)
            (Path(args[-1])/f"Voxel-{args[-2]}.gguf").write_bytes(b"trained")
        with patch.object(dongu.subprocess,"run",side_effect=convert),patch.object(dongu,"compare") as compare,contextlib.redirect_stdout(io.StringIO()):
            compare.return_value=(self.good+[False],self.good+[True])
            self.assertFalse(dongu.install(archive))
            compare.assert_not_called()
            self.assertEqual(surum.current(self.data,self.models),self.base)
            self.assertTrue(dongu.install(archive,allow_gpu=True))
            self.assertEqual(len(compare.call_args.args[2]),1)
        self.assertEqual(surum.current(self.data,self.models).read_bytes(),b"trained")
        self.assertEqual(self.base.read_bytes(),b"base")
        (folder/"sinama.jsonl").write_text("{}",encoding="utf8")
        self.assertRaises(ValueError,dongu.dataset,self.data,report)

    def test_reject(self):
        for scores in (self.old,[False]+self.good[1:]):
            self.assertFalse(surum.promote(self.data,self.models,self.base,self.new,self.report,self.old,scores)[0])
            self.assertEqual(surum.current(self.data,self.models),self.base)
        self.assertFalse(surum.decision(dict(self.report,final_loss=float("nan")),self.old,self.good)[0])
        self.assertTrue(kabul.matches("def add(a, b):\n    return a + b","def add(a,b): return a+b"))
        self.assertFalse(kabul.matches("pass","def add(a,b): return a+b"))

    def test_same_code_stays_together(self):
        path=self.data/"dogrulanmis"/"test.jsonl"
        for i in range(8):egitim.record(path,str(i),"x=0","x="+str(1+i%2))
        dest=self.data/"split"
        egitim.export(self.data/"ornekler.jsonl",dest)
        a,b=[{json.loads(line)["messages"][1]["content"] for line in p.read_text("utf8").splitlines()}
             for p in dest.glob("*.jsonl")]
        self.assertFalse(a&b)

    def test_feedback_exclusion(self):
        source=self.data/"ornekler.jsonl"
        with patch.object(ajan,"EXAMPLES",source):
            for q in ("bir","iki","üçüncü"):ajan.save_example(q,"yanıt "+q)
            item=egitim.manage(source,{})["items"][0]
            self.assertIn("üçüncü",ajan.near_example("üçüncü"))
            egitim.manage(source,dict(action="exclude",id=item["id"]))
            self.assertIsNone(ajan.near_example("üçüncü"))
            self.assertEqual(egitim.export(source,self.data/"split"),(1,1))
            self.assertNotIn("üçüncü","".join(p.read_text("utf8") for p in (self.data/"split").glob("*.jsonl")))

    def test_exercise_export_is_separate(self):
        import lora_dene
        with patch.object(ajan,"EXAMPLES",self.data/"ornekler.jsonl"):
            ajan.save_example("Kişisel örnek A","yanıt A")
            ajan.save_example("Kişisel örnek B","yanıt B")
        egitim.export(self.data/"ornekler.jsonl",self.data/"egitim-01")
        pool=self.data/"alistirma"
        with contextlib.redirect_stdout(io.StringIO()):
            report=alistirma.collect(pool,["python"])
            alistirma.collect(pool,["python"])
            folder=dongu.prepare(self.data,exercise=True)
        self.assertTrue(all("0" in r["before"] and "0" not in r["after"] for r in report))
        source=pool/"ornekler.jsonl"
        self.assertEqual(egitim.manage(source,{})["total"],len(alistirma.GROUPS["python"]))
        self.assertNotIn("Kişisel örnek",(folder/"Voxel_Gorev_9B.ipynb").read_text("utf8"))
        with patch.object(lora_dene,"DATA",self.data):
            self.assertEqual(lora_dene.dataset()[0],self.data/"egitim-01")

    def test_exercise_rejects_false_pass(self):
        with patch.object(alistirma,"evaluate",return_value=["111"]*len(alistirma.GROUPS["python"])):
            self.assertRaises(ValueError,alistirma.collect,self.data,["python"])
        self.assertFalse((self.data/"ornekler.jsonl").exists())

    def test_changed_answer_or_missing_check_cannot_be_exported(self):
        folder=self.data/"alistirma"
        with contextlib.redirect_stdout(io.StringIO()):
            alistirma.collect(folder,["python"])
        path=folder/"ornekler.jsonl"
        lines=path.read_text("utf8").splitlines()
        for field in ("answer","checks","score","duplicate"):
            item=json.loads(lines[0])
            if field=="answer":item["messages"][1]["content"]="def tekil(xs):return []"
            elif field=="duplicate":item=json.loads(lines[1])
            else:item["meta"][field]+=1
            path.write_text("\n".join([json.dumps(item)]+lines[1:]),"utf8")
            self.assertRaises(ValueError,egitim.export,path,self.data/"split",exercise=True)
            self.assertFalse((self.data/"split").exists())

    def test_source_quality(self):
        path=self.data/"examples.jsonl"
        for bad in ("...", "pass", "x = ", "x=1\n", "x=1\n<<<<<<< ours", "x='\u202e'"):
            self.assertTrue(egitim.task(path,"Kaynağı düzelt",{"a.py":"x=1"},{"a.py":bad},"python",[],{}))
        self.assertFalse(path.exists())
        meta=dict(origin="exercise",runner="python",files=1,failures=1,
                  checks=3,failedBefore=1,testId="0"*64)
        self.assertLess(egitim.quality(meta),egitim.quality(dict(meta,checks=5,failedBefore=2)))
        self.assertRaises(ValueError,egitim.quality,dict(meta,failedBefore=0))

    def test_partial_or_contradictory_results(self):
        import kanit
        xml=b'<test-run result="Passed" passed="2" failed="0"><test-case result="Passed"/></test-run>'
        self.assertFalse(kanit.xml_passed(xml))
        self.assertFalse(kanit.xml_passed(xml.replace(b'passed="2"',b'passed="1" skipped="1"')))
        self.assertFalse(kanit.passed("node","Çıkış kodu 0\n# pass 1\n# fail 0\n# fail 1"))
        self.assertFalse(kanit.passed("dotnet","Çıkış kodu 0\nFailed: 0, Passed: 1, Skipped: 2"))

    def test_local_functional_gate(self):
        import yerel_olc
        yes=dict(checks="111",passed=True)
        no=dict(checks="101",passed=False)
        before={i:yes if i else no for i in range(19)}
        after=dict(before)
        def decision():
            return yerel_olc.functional_decision(dict(previous=dict(details=before),candidate=dict(details=after)))
        self.assertFalse(decision()[0])
        after[0]=yes
        self.assertTrue(decision()[0])
        after[1]=no
        self.assertEqual(decision(),(False,[1],[0]))
        after.pop(2)
        self.assertRaises(ValueError,decision)

    def test_comparison_formats(self):
        self.assertTrue(kabul.matches("```csharp\nclass C {}\n```","class C {}"))
        self.assertTrue(kabul.matches('{"a":"x","b":"y"}','{"b":"y","a":"x"}'))
        self.assertFalse(kabul.matches('{"a":"z"}','{"a":"x"}'))

    def activate(self):
        self.assertTrue(surum.promote(self.data,self.models,self.base,self.new,self.report,self.old,self.good)[0])
        self.assertEqual(surum.current(self.data,self.models),self.new)

    def test_load_failure_returns_to_old(self):
        self.activate()
        engine=motor.ModeEngine()
        self.assertEqual(engine.adapters[1],self.new)
        def start(e):e.ready=e.adapters[1]==self.base
        with patch.object(motor.Engine,"start",start):engine.start()
        self.assertTrue(engine.ready)
        self.assertEqual(surum.current(self.data,self.models),self.base)

    def test_corruption_and_manual_rollback(self):
        self.activate()
        self.assertEqual(surum.rollback(self.data,self.models,self.new),self.base)
        self.activate()
        self.new.write_bytes(b"changed")
        self.assertEqual(surum.current(self.data,self.models),self.base)
