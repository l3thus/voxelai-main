from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from testler import zincir_9b as bench
import dosya, kanit


class Diagnosis(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.enterContext(patch.object(dosya,"DATA",self.root/"data"))

    def hint(self,body,checks,enabled=True):
        path=self.root/"test_math.py"
        path.write_text("from math_local import f\n"+checks,"utf8")
        (self.root/"math_local.py").write_text(body,"utf8")
        stamp=dosya.digest(path.read_bytes())
        info=kanit.assertion_details(self.root,path.name,stamp,2,diagnose=enabled)
        return info[1] if info else ""

    def test_single_operator_and_control(self):
        code="def f(a,b):return a*b"
        checks="assert f(20,6)==2\nassert f(15,7)==1"
        self.assertIn("return a % b",self.hint(code,checks))
        self.assertNotIn("statik öneri",self.hint(code,checks,False))

    def test_ambiguous_or_inconsistent(self):
        for checks in ("assert f(9,3)==3","assert f(9,3)==3\nassert f(9,3)==3",
                       "assert f(3,2)==1\nassert f(3,2)==0",
                       "assert f(3,2)==1\nassert f(4,3)==1",
                       "assert f(1,0)==1\nassert f(2,0)==2"):
            self.assertNotIn("statik öneri",self.hint("def f(a,b):return a*b",checks))

    def test_never_runs_source(self):
        marker=self.root/"marker.txt"
        for body in ("x ** y","x << y","x.attr","x[0]","x - 99999999999999999","x/0",
                     f"open({str(marker)!r},'w')", "x + True"):
            code="def f(x,y):return "+body
            self.assertNotIn("statik öneri",self.hint(code,"assert f(3,2)==5\nassert f(4,3)==7"))
        self.assertFalse(marker.exists())

    def test_helper_without_importing(self):
        path=self.root/"yerel.py"
        path.write_text("def h(a,b):return a*b","utf8")
        code="from yerel import h as ara\ndef f(x,y):\n    t=ara(x,y)\n    return t+x"
        checks="assert f(6,2)==6\nassert f(8,3)==16"
        self.assertIn("return t - x",self.hint(code,checks))
        path.write_text("password='private'\ndef h(a,b):return a*b","utf8")
        self.assertNotIn("statik öneri",self.hint(code,checks))

    def test_benchmark_rejects_unsafe_or_empty_output(self):
        for answer in ("x + y","0","x + 0","x + y; print(3)","x ** y","__import__('os')","x-y*z"):
            with self.assertRaises((SyntaxError,ValueError)):
                bench.replacement("x + y",answer)

    def test_hidden_cases_are_separate(self):
        for case in bench.DEV+bench.HOLDOUT:
            with self.subTest(case=case[0]):
                log=[]
                answers=iter([case[2],case[4]])
                def answer(prompt):
                    log.append(prompt)
                    return next(answers)
                result=bench.solve(self.root/case[0],case,answer)
                self.assertTrue(result["passed"])
                self.assertEqual([a["file"] for a in result["actions"]],list(bench.FILES))
                for prompt in log:
                    for x,y in bench.INPUTS[2:]:
                        self.assertNotIn(f"({x}, {y})",prompt)

    def test_intermediate_success_not_enough(self):
        case=bench.DEV[0]
        answers=iter([case[2],case[3]])
        result=bench.solve(self.root/"demo",case,lambda prompt:next(answers))
        self.assertFalse(result["passed"])
        self.assertTrue(result["actions"][-1]["invalid"])

    def test_session_uses_hints_and_rechecks_both_files(self):
        from unittest.mock import Mock
        from testler.test_gorev import tool, PLAN, END
        import ajan
        case=bench.DEV[0]
        for path,code in zip(bench.FILES,bench.sources(case[1],case[3])):
            (self.root/path).write_text(code,"utf8")
        test="test_akis.py"
        (self.root/test).write_text(bench.checks(case,bench.INPUTS[:2]),"utf8")
        for name,value in (("get_prefs",""),("notes",[]),("near_example",None)):
            self.enterContext(patch.object(ajan,name,return_value=value))
        engine=Mock(ctx=12288,ready=True,vision=False)
        s=ajan.Session(engine,root=self.root,automatic=True)
        run=tool("run_python",test)
        actions=[PLAN,run]
        for offset,name in enumerate(bench.FILES):
            old,new=case[1+2*offset:3+2*offset]
            actions.extend([tool("read_file",name),tool("edit_file",name,old=old,new=new),run])
        engine.chat.side_effect=actions+[END]
        s.work("Önce test_akis.py dosyasını çalıştır. alt.py ve ana.py dosyalarını düzelt.","coder","")
        self.assertEqual(s.messages[-1]["text"],END["content"])
        runs=[m["detail"].splitlines()[0] for m in s.messages if m["text"].startswith("Python çalıştı")]
        self.assertEqual(runs,["Çıkış kodu 1","Çıkış kodu 1","Çıkış kodu 0"])
        self.assertIn("statik öneri",str(engine.chat.call_args))
        self.assertIn("return n * y - x",str(engine.chat.call_args))
