import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch,Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import astra, ajan, dosya, telefon, egitim, lora_dene


class AstraTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"test"
        self.root.mkdir()
        self.patch=patch.object(dosya,"DATA",Path(self.tmp.name)/"veri")
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.s=ajan.Session(astra.engine,root=self.root)

    def test_rejected_paths(self):
        for name in ("../test.txt","/hi.txt","C:\\test.txt","con.txt","a.txt:hidden","file.exe",".env",
                    ".git/config","secrets.json","credentials.txt","a./hi.txt",".. /z.txt","e\u202e.txt",
                    "EXAMPL~1/demo.py","a\\..\\f.txt","node_modules/a.js"):
            with self.subTest(name=name),self.assertRaises(ValueError):
                dosya.safe_path(self.root,name)

    def test_roots(self):
        for folder in (dosya.BASE, dosya.BASE/"app",dosya.BASE/"motor",Path.home()):
            with self.assertRaises(ValueError):
                dosya.safe_root(folder)
        self.assertEqual(dosya.safe_root(dosya.ATOLYE),dosya.ATOLYE)

    def test_preview_race(self):
        file=self.root/"k.txt"
        doc=dosya.proposal(self.root,"k.txt","a")
        self.assertFalse(file.exists())
        file.write_bytes(b"b")
        with self.assertRaises(ValueError):
            doc.save(self.root)
        self.assertEqual(file.read_bytes(),b"b")

    def test_hardlink(self):
        file=self.root/"k.txt"
        file.write_text("secret")
        os.link(file,self.root/"alt.txt")
        self.assertRaises(ValueError,dosya.safe_path,self.root,"alt.txt")

    def test_new_undo(self):
        record=dosya.proposal(self.root,"src/example.py","print(1)").save(self.root)
        dosya.undo(self.root,record)
        self.assertFalse((self.root/"src/example.py").exists())

    def test_existing_file(self):
        path=self.root/"örnek.txt"
        orig=b"\xef\xbb\xbfHello\r\nWorld\r\n"
        path.write_bytes(orig)
        self.assertRaises(ValueError,dosya.proposal,self.root,path.name,"no")
        self.s.read_tool(path.name)
        doc=dosya.proposal(self.root,path.name,"Dünya","World",self.s.seen)
        record=doc.save(self.root)
        self.assertIn(b"\r\n",path.read_bytes())
        self.assertEqual(dosya.read(self.root,path.name),"Hello\nDünya\n")
        dosya.undo(self.root,record)
        self.assertEqual(path.read_bytes(),orig)

    def test_undo_race(self):
        f=dosya.proposal(self.root,"test.py","print(2)").save(self.root)
        (self.root/"test.py").write_bytes(b"changed")
        self.assertRaises(ValueError,dosya.undo,self.root,f)

    def test_sort(self):
        self.assertEqual(ajan.sorted_lines("elma\nsüt\nekşİ\nekmek\n"),"ekmek\nekşİ\nelma\nsüt\n")
        self.assertEqual(ajan.sorted_lines("İzmir\nışık\nIsparta"),"Isparta\nışık\nİzmir")

    def test_phone_restrictions(self):
        s=ajan.Session(astra.engine,mobile=True,root=self.root)
        for op in ("quit","folder","prefs","open","connect","disconnect","example"):
            self.assertRaises(ValueError,astra.api,s,op,{})
        self.assertRaises(ValueError,s.use,"run_python",{"path":"test.py"})
        result=astra.api(s,"upload",dict(name="a.txt",text="abc"))
        result2=astra.api(s,"upload",dict(name="a.txt",text="def"))
        self.assertNotEqual(result["name"],result2["name"])
        self.assertEqual(astra.api(s,"read",result)["text"],"abc")

    def test_pair_limits(self):
        l=telefon.Link()
        l.channel="test"
        l.expires=time.monotonic()+60
        l.pin="01234567"
        for _ in range(5):
            self.assertRaises(ValueError,l.pair,"00000000")
        self.assertRaises(ValueError,l.pair,l.pin)
        l.attempts=0
        self.assertTrue(l.pair(l.pin))
        self.assertRaises(ValueError,l.pair,"01234567")
        l.expires=0
        self.assertFalse(l.running())

    def test_web(self):
        h=astra.server(0)
        try:
            def post(key,**headers):
                conn=http.client.HTTPConnection("127.0.0.1",h.server_port,timeout=3)
                conn.request("POST","/api/state","{}",{"Authorization":"Bearer "+key,"Content-Type":"application/json",**headers})
                response=conn.getresponse()
                response.read()
                conn.close()
                return response.status
            self.assertEqual(post("wrong"),401)
            self.assertEqual(post(astra.pc_token),200)
            self.assertEqual(post(astra.pc_token,Origin="https://invalid.test"),403)
            self.assertEqual(post(astra.pc_token,Host="invalid.test"),403)
        finally:
            h.shutdown()
            h.server_close()

    def test_export_examples(self):
        with patch.object(ajan,"EXAMPLES",self.root/"examples.jsonl"):
            ajan.save_example("2+2","4")
            self.assertRaises(ValueError,ajan.save_example,"2+2","4")
            self.assertEqual(json.loads(ajan.EXAMPLES.read_text())["messages"][1]["content"],"4")

    def test_single_word_example_requires_exact_match(self):
        with patch.object(ajan,"EXAMPLES",self.root/"examples.jsonl"):
            ajan.save_example("naber","İyiyim, sen?")
            self.assertIn("İyiyim, sen?",ajan.near_example("Naber?"))
            self.assertIsNone(ajan.near_example("naber kelimesini çevir"))

    def test_training_data(self):
        source=self.root/"ornekler.jsonl"
        with patch.object(ajan,"EXAMPLES",source),patch.object(lora_dene,"DATA",self.root):
            for i in range(10):
                ajan.save_example(f"Python sayı{i} değerini yaz",f"print({i})")
            self.assertIn("print(4)",ajan.near_example("Python sayı4 değerini yaz"))
            self.assertEqual(egitim.export(source,self.root/"egitim-01"),(8,2))
            path,train,test=lora_dene.dataset()
            self.assertFalse({q[0]["content"] for q in train} & {q[0]["content"] for q in test})
            tok=Mock(eos_token_id=123)
            tok.encode.side_effect=lambda text,**kwargs:[1,2,3]
            tokens,labels=lora_dene.encode(tok,test)[0]
            self.assertEqual(labels,[-100,-100,-100,1,2,3,123])
            self.assertEqual(len(tokens),len(labels))

    def test_knowledge(self):
        with patch.object(ajan,"NOTES",self.root):
            (self.root/"ornek.md").write_text("Türkçe test konum\\n\\nBaşka içerik",encoding="utf8")
            self.assertIn("Türkçe test",ajan.notes("türkçe test")[0][2])
            self.assertFalse(ajan.notes("yazılım"))

    def test_phone_web(self):
        link=telefon.Link()
        setup=link.enable()
        self.assertEqual(setup["url"],"https://burak-yucel.com.tr/ai/")
        s=ajan.Session(astra.engine,True,self.root)
        def post(action,data,key=""):
            answer=link.handle(dict(route=action,payload=data,auth=key,channel=setup["channel"]),
                               lambda path,body:astra.api(s,path,body))
            return answer["status"],answer.get("result")
        self.assertEqual(post("state",{},astra.pc_token)[0],401)
        _,out=post("pair",{"pin":setup["pin"]})
        key=out["key"]
        self.assertTrue(post("state",{},key)[1]["mobile"])
        self.assertEqual(post("pair",{"pin":setup["pin"]})[0],401)
        for path in ["folder","relay","quit","windows","open","mini","access","prefs","connect"]:
            self.assertEqual(post(path,{},key)[0],403)
        self.assertEqual(post("upload",{"name":"test.txt","text":"İyi günler"},key)[0],200)
        self.assertEqual(post("read",{"name":"test.txt"},key)[1]["text"],"İyi günler")
        link.expires=0
        self.assertEqual(post("state",{},key)[0],401)

    def test_refusal(self):
        engine=Mock(ready=True,ctx=12288)
        engine.chat.return_value={"role":"assistant","tool_calls":[{"id":"t","function":{"name":"write_file","arguments":{"path":"no.txt","content":"test"}}}]}
        s=ajan.Session(engine,root=self.root)
        s.ask("dosya oluştur")
        for _ in range(100):
            if s.pending:break
            time.sleep(.02)
        self.assertIsNotNone(s.pending)
        self.assertRaises(ValueError,s.decide,"old",True)
        s.decide(s.pending["id"],False)
        for _ in range(100):
            if not s.active:break
            time.sleep(.02)
        self.assertFalse(s.active)
        self.assertFalse((self.root/"no.txt").exists())

if __name__=="__main__":
    unittest.main(verbosity=2)

