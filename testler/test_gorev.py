"""Yerel proje içinde gerçek Python testi, model yerine kontrollü araç yanıtları."""
import sys, tempfile, unittest
from unittest.mock import Mock,patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan,astra,dosya,gorev,egitim,json,kanit,shutil

def tool(name,path,**args):
    return dict(role="assistant",tool_calls=[dict(id=name,function=dict(name=name,arguments=dict(path=path,**args)))])

PLAN=dict(content="1. hesap.py dosyasını incele\n2. Toplamı düzelt\n3. test_hesap.py çalıştır")
RUN=tool("run_python","test_hesap.py")
READ=tool("read_file","hesap.py")
END=dict(content="Bitti. Test geçti.")
REQUEST="hesap.py dosyasındaki hatayı düzelt ve test_hesap.py dosyasını çalıştır."

class Jobs(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/"demo"
        self.root.mkdir()
        self.source=self.root/"hesap.py"
        self.source.write_text("def toplam(a,b):return a-b\n","utf8")
        (self.root/"test_hesap.py").write_text("from hesap import toplam\nassert toplam(2,3)==5,'ozel-bilgi'\n","utf8")
        self.enterContext(patch.object(dosya,"DATA",self.base/"local"))
        for name,result in [("notes",[]),("get_prefs",""),("near_example",None)]:
            self.enterContext(patch.object(ajan,name,return_value=result))
        self.enterContext(patch.object(astra,"projects",None))
        self.engine=Mock(ctx=24576,ready=True,vision=False)
        self.s=ajan.Session(self.engine,root=self.root,automatic=True)
        self.memo=gorev.Lessons(self.root)

    def ask(self,actions,q=REQUEST):
        self.engine.chat.side_effect=actions
        self.s.work(q,"coder","")
        self.assertEqual(self.s.messages[-1]["kind"],"assistant",self.s.messages[-1])
        return self.s.messages[-1]["text"]

    def test_plan_correct_retest_recall(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        self.ask([PLAN,RUN,END,READ,fix,RUN,END])
        self.assertIn("a+b",self.source.read_text())
        self.assertFalse(self.memo.examples.exists())
        self.assertIn("Görev taslağı",str(self.engine.chat.call_args))
        self.assertFalse(self.engine.chat.call_args_list[0].args[1])
        self.assertEqual([m["detail"].splitlines()[0] for m in self.s.messages if m["text"].startswith("Python çalıştı")],
                         ["Çıkış kodu 1","Çıkış kodu 0"])
        self.assertEqual(self.memo.settings()["count"],1)
        data=self.memo.path.read_text()
        for text in ["hesap","ozel-bilgi","toplam","assert","a+b"]:self.assertNotIn(text,data)
        self.assertEqual(gorev.Lessons(self.base/"other").settings()["count"],0)
        self.s.reset()
        self.source.write_text("def toplam(a,b):return a-b\n","utf8")
        self.ask([PLAN,RUN,END,END])
        self.assertTrue(any("Önceki düzeltmeden ipucu • hesap.py"==m["text"] for m in self.s.messages))
        self.assertIn("doğrulanamadı",self.s.messages[-1]["text"])

    def test_auto_retest_after_early_finish(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,RUN,READ,fix,END,END])
        self.assertEqual(answer,END["content"])
        self.assertEqual(sum(m["text"].startswith("Python çalıştı") for m in self.s.messages),2)
        self.assertTrue(any("yeniden çalıştırılıyor" in m["text"] for m in self.s.messages))

    def test_second_attempt_uses_failure(self):
        wrong=tool("edit_file","hesap.py",old="a-b",new="a*b")
        fix=tool("edit_file","hesap.py",old="a*b",new="a+b")
        answer=self.ask([PLAN,RUN,READ,wrong,END,fix,END,END])
        self.assertIn("Aynı hata tekrarlandı",str(self.engine.chat.call_args))
        self.assertEqual(answer,END["content"])
        self.assertIn("a+b",self.source.read_text())

    def test_no_auto_retest_after_external_edit(self):
        def responses():
            yield from [PLAN,RUN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b")]
            (self.root/"test_hesap.py").write_text("pass","utf8")
            yield END
            yield END
        self.assertIn("doğrulanamadı",self.ask(responses()))
        self.assertEqual(sum(m["text"].startswith("Python çalıştı") for m in self.s.messages),1)

    def test_traceback_points_to_project_source(self):
        self.source.write_text("def toplam(a,b):return missing\n","utf8")
        self.ask([PLAN,RUN,END,END])
        self.assertIn("hesap.py:1",self.s.resume["repair"].hint)

    def test_failed_assertion_locates_imported_function(self):
        test=self.root/"test_hesap.py"
        test.write_text("from hesap import toplam as ekle\nassert ekle(2,3)==5\n","utf8")
        self.ask([PLAN,RUN,END,END])
        repair=self.s.resume["repair"]
        self.assertIn("test_hesap.py:2",repair.hint)
        self.assertIn("hesap.py:1",repair.hint)
        self.assertIn("toplam",repair.hint)
        self.assertIn("return a-b",repair.hint)
        self.assertNotIn("hesap.py",self.s.seen)

    def test_source_excerpt_limits(self):
        data=(self.root/"test_hesap.py").read_bytes()
        for body in ('password="gizli"','x="<|user|>"','x=1\n    '*26,'x="'+('a'*1000)+'"'):
            self.source.write_text("def toplam(a,b):\n    "+body+"\n    return 0","utf8")
            name,hint=kanit.assertion_details(self.root,"test_hesap.py",dosya.digest(data),2)
            self.assertIn("toplam",name)
            self.assertEqual(hint,"")

    def test_long_failure_keeps_evidence_once(self):
        repair=gorev.Repair()
        result="Çıkış kodu 1\n"+"x"*11500+"\nAssertionError: beklenen 123"
        repair.result(self.s,"run_python",{"path":"test_hesap.py"},result)
        context=repair.failure_context()
        self.assertLess(len(context),3000)
        self.assertEqual(context.count("beklenen 123"),1)
        self.assertIn("Çıkış kodu 1",context)
        self.assertEqual(repair.failure,result)

    def test_benchmark_answers_are_unique(self):
        from testler.onarim_9b import CASES
        # Yalnız sabit alıştırma kodları kullanılır. Model yanıtı yürütülmez.
        for name,params,body,check,options,key in CASES:
            matches=[]
            for label,expr in zip("XABCD",[body.rsplit("return ",1)[1]]+options):
                source=f"def {name}({params}):\n    "+body.rsplit("return ",1)[0]+"return "+expr
                env={"__builtins__":{"min":min,"max":max,"abs":abs}}
                exec(source,env)
                if eval(check,env):matches.append(label)
            self.assertEqual(matches,[key],name)

    def test_different_assertions_do_not_share_memory(self):
        test=self.root/"test_hesap.py"
        test.write_text("import hesap as h\nassert h.toplam(1,1)==2\nassert h.toplam(2,3)==5\n","utf8")
        self.ask([PLAN,RUN,END,END])
        first=self.s.resume["repair"].stamp
        self.memo.learn(first,"hesap.py")
        self.s.reset()
        self.source.write_text("def toplam(a,b):return 2\n","utf8")
        self.ask([PLAN,RUN,END,END])
        second=self.s.resume["repair"]
        self.assertIn("hesap.py:1",second.hint)
        self.assertNotEqual(first,second.stamp)
        self.assertNotIn("Önceki düzeltmeden ipucu",str(self.s.messages))

    def test_memory_follows_formatting_but_not_changed_expectations(self):
        test=self.root/"test_hesap.py"
        original=test.read_text("utf8")
        self.ask([PLAN,RUN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b"),RUN,END])
        self.source.write_text("def toplam(a,b):return a-b\n","utf8")
        for text,expected in (("# not\n\n"+original,True),(original.replace("==5","==4"),False)):
            self.s=ajan.Session(self.engine,root=self.root,automatic=True)
            test.write_text(text,"utf8")
            self.ask([PLAN,RUN,END,END])
            self.assertEqual("Önceki düzeltmeden ipucu" in str(self.s.messages),expected)

    def test_failed_group_does_not_teach(self):
        (self.root/"test_diger.py").write_text("assert 3==4","utf8")
        q="hesap.py dosyasını düzelt ve test_hesap.py ve test_diger.py dosyalarını çalıştır."
        self.memo.settings(training=True)
        self.ask([PLAN,tool("read_file","test_hesap.py"),RUN,READ,
                  tool("edit_file","hesap.py",old="a-b",new="a+b"),RUN,END,END,END],q)
        self.assertIn("test_diger.py",self.s.resume["repair"].pending[1]["path"])
        self.assertEqual(self.memo.settings()["count"],0)
        self.assertFalse(self.memo.examples.exists())

    def test_dynamic_plan_finishes_missing_file_and_retests(self):
        (self.root/"ikinci.py").write_text("x=0","utf8")
        q="hesap.py ve ikinci.py dosyalarını düzelt ve test_hesap.py dosyasını çalıştır."
        answer=self.ask([PLAN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b"),RUN,END,
                         tool("read_file","ikinci.py"),tool("edit_file","ikinci.py",old="x=0",new="x=1"),END,RUN,END],q)
        self.assertEqual(answer,END["content"])
        self.assertEqual((self.root/"ikinci.py").read_text(),"x=1")
        self.assertEqual(sum(m["text"].startswith("Python çalıştı") for m in self.s.messages),2)
        self.assertTrue(any(m["text"]=="Plan güncellendi" for m in self.s.messages))

    def test_incomplete_plan_cannot_claim_success(self):
        q="hesap.py ve ikinci.py dosyalarını düzelt ve test_hesap.py dosyasını çalıştır."
        answer=self.ask([PLAN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b"),RUN,END,END],q)
        self.assertIn("Düzenle • ikinci.py",answer)
        self.assertNotIn("Bitti",answer)

    def test_batch_continues_after_first_result(self):
        (self.root/"test_ikinci.py").write_text("assert 2+2==4","utf8")
        q="test_hesap.py ve test_ikinci.py dosyalarını çalıştır."
        answer=self.ask([tool("read_file","test_hesap.py"),tool("read_file","test_ikinci.py"),RUN,END,END],q)
        self.assertIn("Başarısız testler",answer)
        self.assertIn("Geçenler • test_ikinci.py",answer)
        self.assertEqual(sum(m["text"].startswith("Python çalıştı") for m in self.s.messages),2)
        self.assertIn("a-b",self.source.read_text())

    def test_batch_requires_read_and_explicit_group(self):
        p=gorev.Progress("test_a.py ve test_b.py dosyalarini calistir. test_c.py calistir",False,True)
        p.passed_tests.add("test_a.py")
        self.assertIsNone(p.next_test({}))
        self.assertEqual(p.next_test({"test_b.py":"seen"}),"test_b.py")
        p.passed_tests.add("test_b.py")
        self.assertIsNone(p.next_test({"test_c.py":"seen"}))

    def test_auto_reads_two_remaining_tests(self):
        self.source.write_text("def toplam(a,b):return a+b","utf8")
        for n in ("ikinci","son"):
            (self.root/f"test_{n}.py").write_text("assert 3*4==12","utf8")
        q="test_hesap.py, test_ikinci.py ve test_son.py dosyalarını çalıştır."
        answer=self.ask([tool("read_file","test_hesap.py"),RUN,END,END,END],q)
        self.assertIn("Geçenler • test_hesap.py, test_ikinci.py, test_son.py",answer)
        self.assertEqual(sum(m["text"].startswith("Python çalıştı") for m in self.s.messages),3)

    def test_batch_does_not_run_replaced_file(self):
        other=self.root/"test_ikinci.py"
        other.write_text("assert 1==1","utf8")
        def responses():
            yield from [tool("read_file","test_hesap.py"),RUN]
            other.write_text("assert 2==2","utf8")
            yield END
        answer=self.ask(responses(),"test_hesap.py ve test_ikinci.py dosyalarını çalıştır.")
        self.assertIn("Otomatik çalıştırılmadı",answer)
        self.assertEqual(sum(m["text"].startswith("Python çalıştı") for m in self.s.messages),1)

    def test_batch_retests_previous_success_after_second_fix(self):
        self.source.write_text("def toplam(a,b):return a+b\ndef fark(a,b):return a+b","utf8")
        (self.root/"test_fark.py").write_text("from hesap import fark\nassert fark(4,1)==3","utf8")
        q="hesap.py dosyasını düzelt ve test_hesap.py ve test_fark.py dosyalarını çalıştır."
        fix=tool("edit_file","hesap.py",old="def fark(a,b):return a+b",new="def fark(a,b):return a-b")
        answer=self.ask([PLAN,tool("read_file","test_hesap.py"),RUN,END,READ,fix,END,END,END],q)
        self.assertIn("Geçenler • test_fark.py, test_hesap.py",answer)
        logs=[m["detail"].splitlines()[0] for m in self.s.messages if m["text"].startswith("Python çalıştı")]
        self.assertEqual(logs,["Çıkış kodu 0","Çıkış kodu 1","Çıkış kodu 0","Çıkış kodu 0"])

    def test_batch_empty_check_is_not_success(self):
        (self.root/"test_ikinci.py").write_text("pass","utf8")
        answer=self.ask([tool("read_file","test_hesap.py"),RUN,END,END],
                        "test_hesap.py ve test_ikinci.py dosyalarını çalıştır.")
        self.assertIn("Başarısız testler",answer)
        self.assertIn("doğrulanamadı • test_ikinci.py",answer)
        self.assertNotIn("Geçenler",answer)

    def test_batch_invalidates_previously_passed_test(self):
        self.source.write_text("def toplam(a,b):return a+b","utf8")
        (self.root/"test_ikinci.py").write_text("assert 2==2","utf8")
        def responses():
            yield from [tool("read_file","test_hesap.py"),RUN,END]
            (self.root/"test_hesap.py").write_text("assert 1==2","utf8")
            yield END
        answer=self.ask(responses(),"test_hesap.py ve test_ikinci.py dosyalarını çalıştır.")
        self.assertIn("geçersiz",answer)
        self.assertNotIn("Geçenler",answer)
        self.assertIsNone(self.s.resume["execution"])

    def test_recovers_from_duplicate_search(self):
        search=tool("search","",text="toplam")
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,search,search,READ,fix,RUN,END])
        self.assertEqual(answer,END["content"])
        self.assertTrue(any(m["text"]=="Plan yeniden değerlendirildi" for m in self.s.messages))
        self.assertEqual(sum(m["text"].startswith("Arandı") for m in self.s.messages),1)

    def test_repeated_read_changes_strategy(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,READ,READ,READ,fix,RUN,END])
        self.assertEqual(answer,END["content"])
        self.assertIn("iki kez okudun",str(self.engine.chat.call_args))

    def test_failure_limit(self):
        self.memo.settings(training=True)
        a=tool("edit_file","hesap.py",old="a-b",new="a*b")
        b=tool("edit_file","hesap.py",old="a*b",new="a/b")
        answer=self.ask([PLAN,RUN,READ,a,RUN,b,RUN])
        self.assertIn("İki düzeltme",answer)
        self.assertFalse(self.memo.examples.exists())
        self.assertIsNotNone(self.s.resume)
        self.assertEqual(self.memo.settings()["count"],0)
        fix=tool("edit_file","hesap.py",old="a/b",new="a+b")
        answer=self.ask([READ,fix,END,END],"devam et")
        self.assertIn("Bekleyen test",str(self.engine.chat.call_args))
        self.assertEqual(answer,END["content"])
        self.assertIsNone(self.s.resume)

    def test_context_retry_keeps_saved_work(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,READ,fix,ValueError("Bu görev bağlama sığmadı."),RUN,END])
        self.assertEqual(answer,END["content"])
        self.assertEqual(len(self.s.changes),1)
        self.assertIn("Kaydedilenler • hesap.py",str(self.engine.chat.call_args))

    def test_context_retry_bounded(self):
        err=ValueError("Yanıt sınırına gelindi.")
        answer=self.ask([PLAN,READ,err,err])
        self.assertIn("Görev bu sohbette saklandı",answer)
        self.assertIsNotNone(self.s.resume)
        self.assertEqual(self.engine.chat.call_count,4)

    def test_resume_after_timeout_without_duplicate_edit(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,READ,fix,TimeoutError("timeout")])
        self.assertIn("saklandı",answer)
        self.assertEqual(self.s.resume["saved"],["hesap.py"])
        self.assertEqual(self.ask([RUN,END],"devam et"),END["content"])
        self.assertEqual(len(self.s.changes),1)

    def test_resume_detects_outside_change(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        self.ask([PLAN,READ,fix,RUN,RuntimeError("Model hazır değil")])
        self.source.write_text("def toplam(a,b):return 42","utf8")
        answer=self.ask([READ,END,END],"devam et")
        self.assertNotIn("Test geçti",answer)
        self.assertIn("42",self.source.read_text())
        self.assertIsNone(self.s.resume["execution"])
        self.assertTrue(any("Beklerken dosyalar değişti" in m["text"] for m in self.s.messages))

    def test_cancel_does_not_restart_without_explicit_resume(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        def responses():
            yield from [PLAN,READ,fix]
            self.s.cancel()
            yield RUN
        self.engine.chat.side_effect=responses()
        self.s.work(REQUEST,"coder","")
        self.assertEqual(self.s.resume["saved"],["hesap.py"])
        self.assertFalse(any("Python çalıştı" in m["text"] for m in self.s.messages))
        self.s.stop.clear()
        self.assertEqual(self.ask([RUN,END],"devam et"),END["content"])

    def test_bad_edit_gets_matching_source_and_retries(self):
        bad=tool("edit_file","hesap.py",old="return a - b",new="return a + b")
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,READ,bad,fix,RUN,END])
        self.assertEqual(answer,END["content"])
        self.assertIn("1 | def toplam(a,b):return a-b",str(self.engine.chat.call_args))
        self.assertEqual(len(self.s.changes),1)

    def test_early_edit_reads_without_writing(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,fix,fix,RUN,END])
        self.assertEqual(answer,END["content"])
        self.assertEqual(len(self.s.changes),1)
        self.assertIn("Dosyadan olası satırlar",str(self.engine.chat.call_args))

    def test_successful_test_cannot_hide_failed_later_edit(self):
        self.memo.settings(training=True)
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        error=tool("edit_file","hesap.py",old="yok",new="1")
        answer=self.ask([PLAN,READ,fix,RUN,error,END,END])
        self.assertIn("Düzenleme başarısız • hesap.py",answer)
        self.assertNotIn("Bitti.",answer)
        self.assertFalse(self.memo.examples.exists())
        self.assertIsNotNone(self.s.resume)
        second=tool("edit_file","hesap.py",old="a+b",new="a + b")
        self.assertEqual(self.ask([READ,second,RUN,END],"devam et"),END["content"])
        self.assertEqual(len(self.s.changes),2)

    def test_external_change_without_test_blocks_success(self):
        def responses():
            yield from [PLAN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b")]
            self.source.write_text("def toplam(a,b):return 88","utf8")
            yield END
        answer=self.ask(responses(),"hesap.py dosyasını incele ve düzelt, test çalıştırma.")
        self.assertIn("geçersiz",answer)
        self.assertIn("88",self.source.read_text())
        self.assertNotIn("Bitti",answer)

    def test_rejected_approval_never_sets_checkpoint(self):
        def reject(*args,**kwargs):
            self.s.pending={"id":"x"}
            self.s.cancel()
            raise InterruptedError()
        self.engine.chat.side_effect=[PLAN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b")]
        with patch.object(self.s,"confirm",side_effect=reject):
            self.s.work(REQUEST,"coder","")
        self.assertIsNone(self.s.resume)
        self.assertIn("a-b",self.source.read_text())

    def test_public_scenarios(self):
        suite=Path(__file__).with_name("gorevler.json")
        for case in json.loads(suite.read_text("utf8")):
            with self.subTest(question=case["istek"]):
                self.s.reset()
                for path,code in case["dosyalar"].items():
                    self.assertRegex(path,r"^test_\w+\.py$")
                    (self.root/path).write_text(code+"\n","utf8")
                actions=[]
                for path in case["calistir"]:
                    actions.extend([tool("read_file",path),tool("run_python",path)])
                answer=self.ask(actions+[END]*4,case["istek"])
                self.assertIn(case["beklenen"],answer)
                if case["beklenen"]!=END["content"]:self.assertNotIn(END["content"],answer)

    def test_test_only_has_no_edit(self):
        self.assertIn("başarısız",self.ask([RUN,END],"test_hesap.py dosyasını çalıştır."))
        names={t["function"]["name"] for t in self.engine.chat.call_args.args[1]}
        self.assertFalse({"edit_file","write_file"}&names)
        self.assertEqual(self.memo.settings()["count"],0)

    def test_natural_turkish_repair(self):
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,tool("read_file","test_hesap.py"),RUN,READ,fix,END,END],
                        "Önce testlerini yap ve hataları düzelt.")
        self.assertEqual(answer,END["content"])
        self.assertEqual([m["detail"].splitlines()[0] for m in self.s.messages
                          if m["text"].startswith("Python çalıştı")],["Çıkış kodu 1","Çıkış kodu 0"])

    def test_generic_test_request_rejects_empty(self):
        (self.root/"test_hesap.py").write_text("pass","utf8")
        answer=self.ask([tool("read_file","test_hesap.py"),RUN,END],"Testleri yapar mısın?")
        self.assertIn("doğrulanamadı",answer)
        self.assertNotIn("Bitti",answer)

    def test_do_not_run_turkish(self):
        for ending in ("testlerini yapma", "testlerini de yapma", "testleri yapmadan", "test etme", "testleri çalıştırmayın"):
            with self.subTest(ending=ending):
                self.s.reset()
                self.ask([PLAN,END,END],"hesap.py dosyasını incele ve düzelt ama "+ending+".")
                names={t["function"]["name"] for t in self.engine.chat.call_args.args[1]}
                self.assertFalse(names & {"run_python","powershell"})

    def test_unreachable_assertion(self):
        for stop in ("raise SystemExit(0)","import sys; sys.exit(0)","quit()"):
            self.assertFalse(kanit.python_check(stop+"\nassert 1==2","Çıkış kodu 0"))

    def test_ambiguous_assertion_has_no_hint(self):
        code=b"from hesap import toplam\nfrom fiyat import kdv\nassert toplam(2,3)==kdv(5)\n"
        (self.root/"test_hesap.py").write_bytes(code)
        self.assertIsNone(kanit.assertion_target(self.root,"test_hesap.py",dosya.digest(code),3))
        self.assertIsNone(kanit.assertion_target(self.root,"test_hesap.py","stale",3))

    def test_explicit_python_runner_still_tracks_filename(self):
        (self.root/"test_diger.py").write_text("assert 2==2","utf8")
        answer=self.ask([tool("read_file","test_diger.py"),tool("run_python","test_diger.py"),END,END],
                        "test_hesap.py dosyasını run_python ile tekrar çalıştır.")
        self.assertIn("Test et • test_hesap.py",answer)

    def test_first_test_before_writes_and_unchanged_test(self):
        q="Önce test_hesap.py dosyasını run_python ile çalıştır. hesap.py dosyasını düzelt ve aynı testi tekrar çalıştır. Test dosyasını değiştirme."
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        invalid=tool("write_file","test_hesap.py",content="pass")
        self.engine.chat.side_effect=[PLAN,fix,RUN,invalid,READ,fix,RUN,END]
        self.s.work(q,"assistant","")
        self.assertEqual(self.s.messages[-1]["text"],"Bitti. Test geçti.")
        self.assertNotIn("edit_file",[t["function"]["name"] for t in self.engine.chat.call_args_list[1].args[1]])
        self.assertIn("assert", (self.root/"test_hesap.py").read_text())
        self.assertEqual(self.memo.settings()["count"],1)

    def test_early_finish_starts_only_explicit_first_test(self):
        q="Önce test_hesap.py dosyasını çalıştır. hesap.py dosyasını düzelt."
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        answer=self.ask([PLAN,END,READ,fix,END,END],q)
        self.assertEqual(answer,END["content"])
        self.assertEqual([m["detail"].splitlines()[0] for m in self.s.messages
                          if m["text"].startswith("Python çalıştı")],["Çıkış kodu 1","Çıkış kodu 0"])
        self.assertTrue(any("hesap.py:1" in m.get("detail","") for m in self.s.messages
                            if m["text"]=="Plan güncellendi"))

    def test_early_finish_does_not_run_changed_first_test(self):
        def actions():
            yield PLAN
            (self.root/"test_hesap.py").write_text("assert 1==1","utf8")
            yield END
            yield END
        answer=self.ask(actions(),"Önce test_hesap.py dosyasını çalıştır. hesap.py dosyasını düzelt.")
        self.assertNotIn("Python çalıştı",str(self.s.messages))
        self.assertNotIn("Bitti",answer)

    def test_do_not_run_does_not_plan_a_test(self):
        self.ask([PLAN,END,END],"hesap.py dosyasını incele ve düzelt ama test etme.")
        self.assertNotIn("run_python",[t["function"]["name"] for t in self.engine.chat.call_args.args[1]])
        self.assertEqual(self.memo.settings()["count"],0)

    def test_no_execution_and_incomplete_plan(self):
        self.ask([PLAN,END,dict(content="Değişiklik gerekmedi.")],"hesap.py dosyasını incele ve düzelt, test çalıştırma.")
        self.assertEqual(self.engine.chat.call_count,3)
        names={t["function"]["name"] for t in self.engine.chat.call_args.args[1]}
        self.assertFalse({"run_python","powershell"}&names)

    def test_memory_controls(self):
        self.assertTrue(self.memo.learn("hash","dosya.py"))
        self.assertEqual(astra.api(self.s,"lessons",{}),dict(enabled=True,count=1,training=False,examples=0))
        self.assertEqual(astra.api(self.s,"lessons",dict(enabled=False,clear=True)),dict(enabled=False,count=0,training=False,examples=0))
        self.assertFalse(self.memo.learn("hash","y.py"))
        self.s.mobile=True
        self.assertRaises(ValueError,astra.api,self.s,"lessons",{})

    def test_training_pipeline(self):
        self.assertTrue(astra.api(self.s,"lessons",dict(training=True))["training"])
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        self.ask([PLAN,RUN,READ,fix,RUN,END])
        path=self.memo.examples
        row=path.read_text("utf8")
        q,a=json.loads(row)["messages"]
        self.assertIn("a-b",q["content"])
        self.assertEqual(a["content"],self.source.read_text().strip())
        self.assertNotIn("ozel-bilgi",row)
        self.assertEqual(egitim.record(path,REQUEST,"def toplam(a,b):return a-b",a["content"]),"zaten kayıtlı")
        self.assertTrue(egitim.record(path,"api_key='gizli'","a","b"))
        self.assertEqual(self.memo.settings()["examples"],1)
        self.assertEqual(egitim.record(path,"Çarpmayı düzelt","return a+b","return a*b"),"")
        out=self.base/"split"
        self.assertEqual(egitim.export(dosya.DATA/"ornekler.jsonl",out),(1,1))
        self.assertIn({"messages":[q,a]},[json.loads(p.read_text("utf8")) for p in out.glob("*.jsonl")])
        self.assertEqual(astra.api(self.s,"lessons",dict(erase=True))["examples"],0)
        self.assertFalse(path.exists())

    def test_first_pass_training(self):
        self.memo.settings(training=True)
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        self.ask([PLAN,READ,fix,RUN,END])
        self.assertEqual(self.memo.settings()["examples"],1)
        self.s.undo_last()
        page=astra.api(self.s,"training",{})
        self.assertEqual(page["excluded"],1)
        item=page["items"][0]
        self.assertEqual(item["meta"]["excluded"],"undo")
        restored=astra.api(self.s,"training",dict(id=item["id"],action="restore"))
        self.assertEqual(restored["excluded"],0)

    def test_reuses_only_matching_verified_repair(self):
        self.memo.settings(training=True)
        original=self.source.read_text("utf8")
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        self.ask([PLAN,RUN,READ,fix,RUN,END])
        def retry(code,expect):
            self.source.write_text(code,"utf8")
            self.s=ajan.Session(self.engine,root=self.root,automatic=True)
            self.ask([PLAN,RUN,END,END])
            hint=self.s.resume["repair"].hint
            self.assertEqual("return a+b" in hint,expect)
            self.assertEqual(self.source.read_text("utf8"),code)
        retry(original,True)
        retry(original.replace("a-b","a*b"),False)
        self.memo.settings(training=False)
        retry(original,False)
        self.memo.settings(training=True)
        item=egitim.manage(self.memo.examples,{})["items"][0]
        egitim.manage(self.memo.examples,dict(action="exclude",id=item["id"]))
        retry(original,False)

    def test_multi_file(self):
        self.memo.settings(training=True)
        (self.root/"ikinci.py").write_text("def fark(a,b):return a+b","utf8")
        (self.root/"test_hesap.py").write_text("from hesap import toplam\nfrom ikinci import fark\nassert toplam(2,3)==5 and fark(4,1)==3","utf8")
        self.ask([PLAN,RUN,READ,tool("edit_file","hesap.py",old="a-b",new="a+b"),
                  tool("read_file","ikinci.py"),tool("edit_file","ikinci.py",old="a+b",new="a-b"),RUN,END])
        row=json.loads(self.memo.examples.read_text("utf8"))
        self.assertEqual(row["meta"]["files"],2)
        self.assertIn("a-b",json.loads(row["messages"][1]["content"])["ikinci.py"])
        item=astra.api(self.s,"training",{})["items"][0]
        self.assertRaises(ValueError,astra.api,self.s,"training",dict(id=item["id"],action="correct",answer="{}"))

    def test_retry_and_review(self):
        self.memo.settings(training=True)
        self.ask([PLAN,READ,tool("edit_file","hesap.py",old="a-b",new="a*b"),RUN,
                  tool("edit_file","hesap.py",old="a*b",new="a+b"),RUN,END])
        def api(**kw):return astra.api(self.s,"training",kw)
        item=api()["items"][0]
        self.assertIn("a*b",item["messages"][0]["content"])
        self.assertNotIn("a*b",item["messages"][1]["content"])
        self.assertEqual(item["meta"]["score"],90)
        self.assertRaises(ValueError,api,action="correct",id=item["id"],answer="token=secret")
        edit=api(action="correct",id=item["id"],answer="def toplam(a,b):return b+a")["items"][0]
        self.assertEqual(edit["meta"]["score"],100)
        self.assertRaises(ValueError,api,action="delete",id=item["id"])
        self.assertEqual(api(action="delete",id=edit["id"])["total"],0)
        self.s.mobile=True
        self.assertRaises(ValueError,api)

    @unittest.skipUnless(shutil.which("node"),"Node gerekli")
    def test_node_real(self):
        self.memo.settings(training=True)
        (self.root/"add.js").write_text("module.exports=(a,b)=>a-b","utf8")
        (self.root/"add.test.js").write_text("const assert=require('node:assert');require('node:test')('add',()=>assert.equal(require('./add.js')(1,2),3))","utf8")
        run=dict(role="assistant",tool_calls=[dict(id="node",function=dict(name="powershell",arguments=dict(command="node --test add.test.js")))])
        self.ask([PLAN,run,tool("read_file","add.js"),tool("edit_file","add.js",old="a-b",new="a+b"),run,END],
                 "add.js dosyasını düzelt ve test et. node --test add.test.js çalıştır.")
        self.assertEqual(self.memo.settings()["examples"],1,str([m["text"] for m in self.s.messages]))
        self.assertIsNone(kanit.runner("node --test add.test.js; echo ok"))

    def test_dotnet_unity_evidence(self):
        (self.root/"MathTests.cs").write_text("[Test] public void Add(){Assert.AreEqual(3,Maths.Add(1,2));}","utf8")
        def check(cmd,output):
            proof=kanit.snapshot(self.s,"powershell",dict(command=cmd))
            return kanit.validate(self.root,proof,["Maths.cs"],"Çıkış kodu 0\n"+output,False)
        self.assertTrue(check("dotnet test --no-restore","Passed! - Failed: 0, Passed: 1, Skipped: 0"))
        self.assertFalse(check("dotnet test","Passed: 0, Failed: 0"))
        cmd="Unity.exe -batchmode -runTests -projectPath . -testPlatform EditMode -testResults run.xml"
        self.assertFalse(check(cmd,""))
        (self.root/"run.xml").write_text('<test-run result="Passed" passed="1" failed="0"><test-case result="Passed"/></test-run>',"utf8")
        self.assertTrue(check(cmd,""))

    def check_csharp_session(self,cmd,output,expected):
        self.memo.settings(training=True)
        (self.root/"Maths.cs").write_text("public class Maths{public static int Add(int a,int b)=>a-b;}","utf8")
        (self.root/"MathTests.cs").write_text("[Test] public void Add(){Assert.AreEqual(3,Maths.Add(1,2));}","utf8")
        run=dict(role="assistant",tool_calls=[dict(id="check",function=dict(name="powershell",arguments=dict(command=cmd)))])
        with patch.object(ajan.komut,"run",side_effect=output) as ps:
            self.ask([PLAN,tool("read_file","Maths.cs"),tool("edit_file","Maths.cs",old="a-b",new="a+b"),run,END],
                     "Maths.cs dosyasını düzelt ve test et.")
            ps.assert_called_once()
        self.assertEqual(self.memo.settings()["examples"],expected)

    def test_dotnet_capture(self):
        self.check_csharp_session("dotnet test",["Çıkış kodu 0\nPassed! - Failed: 0, Passed: 1, Skipped: 0"],1)

    def test_unity_capture(self):
        def fake_editor(*args):
            (self.root/"run.xml").write_text('<test-run result="Passed" passed="1" failed="0"><test-case result="Passed"/></test-run>',"utf8")
            return "Çıkış kodu 0"
        self.check_csharp_session("Unity.exe -batchmode -runTests -projectPath . -testPlatform EditMode -testResults run.xml",fake_editor,1)

    def test_unity_stale_report(self):
        (self.root/"run.xml").write_text('<test-run result="Passed" passed="1" failed="0"><test-case result="Passed"/></test-run>',"utf8")
        self.check_csharp_session("Unity.exe -batchmode -runTests -projectPath . -testPlatform PlayMode -testResults run.xml",["Çıkış kodu 0"],0)
        self.assertIn("doğrulanamadı",self.s.messages[-1]["text"])

    def test_empty_test_is_not_evidence(self):
        self.memo.settings(training=True)
        (self.root/"test_hesap.py").write_text("pass","utf8")
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        self.assertIn("doğrulanamadı",self.ask([PLAN,READ,fix,RUN,END]))
        self.assertFalse(self.memo.examples.exists())

    def test_training_rejects_stale_result(self):
        self.memo.settings(training=True)
        fix=tool("edit_file","hesap.py",old="a-b",new="a+b")
        def responses():
            yield from [PLAN,RUN,READ,fix,RUN]
            self.source.write_text("pass","utf8")
            yield END
        answer=self.ask(responses())
        self.assertIn("geçersiz",answer)
        self.assertNotIn("Test geçti",answer)
        self.assertFalse(self.memo.examples.exists())

    def test_timeout_is_not_a_code_failure(self):
        repair=gorev.Repair()
        notice=repair.result(self.s,"run_python",dict(path="test_hesap.py"),"Süre veya çıktı sınırına ulaşıldı.")
        self.assertIn("tamamlanmadı",notice)
        self.assertIsNone(repair.pending)
        self.assertEqual(self.memo.settings()["count"],0)

    def test_modified_test_cannot_teach(self):
        repair=gorev.Repair()
        args=dict(path="test_hesap.py")
        self.s.seen["test_hesap.py"]="before"
        repair.result(self.s,"run_python",args,"Çıkış kodu 1\nAssertionError")
        repair.edit("edit_file","hesap.py")
        self.s.seen["test_hesap.py"]="after"
        self.assertIn("değiştiği",repair.result(self.s,"run_python",args,"Çıkış kodu 0"))
        self.assertEqual(self.memo.settings()["count"],0)

    def test_cannot_swap_or_rewrite_failed_test(self):
        repair=gorev.Repair()
        repair.pending=("run_python",dict(path="test_hesap.py"))
        repair.changed.add("hesap.py")
        self.assertRaises(ValueError,repair.check,"edit_file",dict(path="test_hesap.py"))
        self.assertRaises(ValueError,repair.check,"run_python",dict(path="test_baska.py"))
        self.assertRaises(ValueError,repair.check,"powershell",dict(command="python test_hesap.py"))
        repair.check(*repair.pending)
        self.assertFalse(gorev.passed("Çıkış kodu 01"))

if __name__=="__main__":unittest.main()

