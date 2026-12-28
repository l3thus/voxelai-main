import base64, hashlib, sys, unittest, tempfile, threading
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, astra, esitle, telefon

class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/"cihazlar.dat"
        self.enterContext(patch.object(esitle,"ROOT",self.root/"transfer"))
        self.enterContext(patch.object(astra,"link",telefon.Devices(self.path)))
        self.enterContext(patch.object(astra,"projects",None))
        self.s=ajan.Session(Mock(ctx=12288,ready=True,vision=False),root=self.root,automatic=True)
        self.enterContext(patch.object(ajan,"notes",return_value=[]))
        self.enterContext(patch.object(ajan,"near_example",return_value=None))

    def pair(self):
        qr=astra.link.enable()
        packet=dict(channel=qr["channel"],route="pair",payload=dict(pin=qr["pin"],remember=True))
        res=astra.link.handle(packet,astra.mobile_api)
        self.assertNotEqual(res["result"]["secret"],qr["pin"])
        self.assertEqual(astra.link.handle(packet,astra.mobile_api)["status"],401)
        return qr["channel"],res["result"]["key"]

    def test_resume_isolation(self):
        a,b=self.pair(),self.pair()
        self.assertNotIn(a[1].encode(),self.path.read_bytes())
        astra.link.prefer(b[0])
        astra.link=telefon.Devices(self.path)
        self.assertEqual(astra.link.hosts()[0]["channel"],b[0])
        def relay(auth,route="state"):
            return astra.link.handle(dict(route=route,channel=auth[0],auth=auth[1],payload={}),astra.mobile_api)
        self.assertEqual(relay(a)["status"],200)
        self.assertEqual(relay(b)["status"],200)
        self.assertIsNot(astra.link.sessions[a[0]],astra.link.sessions[b[0]])
        self.assertEqual(relay((a[0],b[1]))["status"],401)
        self.assertEqual(relay(a,"installMenu")["status"],403)
        astra.link.remove(a[0])
        astra.link=telefon.Devices(self.path)
        self.assertEqual(relay(a)["status"],401)
        self.assertEqual(relay(b)["status"],200)

    def test_binary(self):
        a,b=self.pair(),self.pair()
        def request(route,**payload):
            return astra.link.handle(dict(route=route,payload=payload,channel=a[0],auth=a[1]),astra.mobile_api)
        data=bytes(range(256))*3120
        digest=hashlib.sha256(data).hexdigest()
        name="foto/yaz tatili.jpg"
        upload=request("uploadStart",name=name,size=len(data),hash=digest)["result"]
        uid=upload["id"]
        self.assertEqual(request("uploadEnd",id=uid)["status"],400)
        for i in range(0,len(data),esitle.CHUNK):
            self.assertEqual(request("uploadPart",id=uid,offset=i,data=base64.b64encode(data[i:i+esitle.CHUNK]).decode())["status"],200)
        self.assertEqual(request("uploadEnd",id=uid)["result"]["hash"],digest)
        self.assertEqual(request("manifest")["result"]["items"][0]["name"],name)
        self.assertEqual(esitle.manifest(esitle.folder(b[0])),[])
        self.assertEqual(request("uploadStart",name=name,size=1)["status"],400)
        restored=b"".join(base64.b64decode(request("download",name=name,hash=digest,offset=i)["result"]["data"]) for i in range(0,len(data),esitle.CHUNK))
        self.assertEqual(restored,data)
        for bad in ["../bad","C:/system","x\\no","file:ads","a/./b","CON"]:
            self.assertEqual(request("uploadStart",name=bad,size=2)["status"],400)

    def test_delta_state(self):
        uid,auth=self.pair()
        def state(**payload):
            return astra.link.handle(dict(route="state",channel=uid,auth=auth,payload=payload),astra.mobile_api)["result"]
        version=state()["messageVersion"]
        self.assertNotIn("messages",state(messageVersion=version))
        s=astra.link.sessions[uid]
        s.event("assistant","Merhaba")
        full=state(messageVersion=version)
        self.assertEqual(full["messages"][0]["text"],"Merhaba")
        self.assertNotEqual(full["messageVersion"],version)
        s.reset()
        self.assertEqual(state(messageVersion=full["messageVersion"])["messages"],[])

    def test_qr_during_transfer(self):
        uid,auth=self.pair()
        started,finish,created=threading.Event(),threading.Event(),threading.Event()
        def busy(*args):
            started.set()
            finish.wait(4)
            return {}
        def new_code():
            self.assertTrue(astra.link.enable()["image"].startswith("data:image/png"))
            created.set()
        job=threading.Thread(target=astra.link.handle,
            args=(dict(channel=uid,route="manifest",auth=auth),busy))
        job.start()
        self.assertTrue(started.wait(1))
        qr=threading.Thread(target=new_code)
        qr.start()
        try:self.assertTrue(created.wait(1))
        finally:
            finish.set()
            job.join()
            qr.join()

    def test_android_pc_access(self):
        import time
        uid,key=self.pair()
        other,_=self.pair()
        devices=astra.link
        self.assertRaises(ValueError,devices.access,other,True)
        devices.links[uid].label="Voxel Android · test"
        devices.access(uid,True)
        astra.link=telefon.Devices(self.path)
        def relay(route,**payload):
            return astra.link.handle(dict(channel=uid,auth=key,route=route,payload=payload),astra.mobile_api)
        self.assertTrue(relay("state")["result"]["pcAccess"])
        self.assertFalse(astra.link.links[other].pc_access)
        self.assertEqual(relay("deviceAccess",channel=other,allow=True)["status"],403)
        session=astra.link.sessions[uid]
        session.root=self.root
        session.engine=Mock(ready=True,vision=False)
        for command in ["/ps Write-Output (6 * 7)","/masaustu"]:
            session.ask(command,"assistant")
            for _ in range(100):
                if session.pending:break
                time.sleep(.02)
            self.assertEqual(session.pending["kind"],"terminal" if command.startswith("/ps") else "desktop")
            session.decide(session.pending["id"],command.startswith("/ps"))
            for _ in range(150):
                if not session.active:break
                time.sleep(.02)
            self.assertFalse(session.active)
        self.assertTrue(any("42" in m.get("detail","") for m in session.messages))
        astra.link.access(uid,False)
        self.assertFalse(relay("state")["result"]["pcAccess"])
        self.assertRaises(ValueError,session.use,"powershell",{"command":"Write-Output 42"})

    def test_transfer_resume_and_integrity(self):
        uid,_=self.pair()
        data=b"abcde"
        request=dict(name="test.bin",size=len(data),hash=hashlib.sha256(data).hexdigest(),resume=True)
        start=lambda:esitle.handle(uid,"uploadStart",request)
        def part(job,data):
            esitle.handle(uid,"uploadPart",dict(id=job["id"],offset=job["offset"],data=base64.b64encode(data)))
        path=esitle.folder(uid)/"test.bin"
        first=start()
        part(first,b"ab")
        self.assertFalse(path.exists())
        again=start()
        self.assertEqual(again["offset"],2)
        self.assertEqual(first["id"],again["id"])
        part(again,b"xxx")
        self.assertRaises(ValueError,esitle.handle,uid,"uploadEnd",again)
        self.assertFalse(path.exists())
        first=start()
        self.assertEqual(first["offset"],0)
        part(first,b"ab")
        again=start()
        part(again,b"cde")
        esitle.handle(uid,"uploadEnd",again)
        self.assertEqual(path.read_bytes(),data)

    def test_context_and_modes(self):
        s=self.s
        s.engine.chat.return_value={"content":"Kısa yanıt."}
        s.names=Mock(return_value=["project.py"])
        def ask(q,mode="assistant"):
            s.work(q,mode,"")
            return s.engine.chat.call_args.args[0]
        self.assertEqual(len(ask("Dünya kaç yaşında?")),2)
        self.assertEqual(len(ask("Biraz daha anlat")),4)
        self.assertEqual(len(ask("Galatasaray hangi şehirde kuruldu?")),2)
        s.names.assert_not_called()
        self.assertNotIn("project.py",str(ask("Merhaba")))
        self.assertIn("project.py",str(ask("Projeyi incele","coder")))
        self.assertTrue(s.engine.chat.call_args.kwargs["coder"])
        self.assertNotIn("project.py",str(ask("Nasılsın?")))

    def test_readonly_and_project_focus(self):
        s=self.s
        s.engine.chat.return_value={"content":"İnceledim."}
        s.names=Mock(return_value=[f"src/other{i}.py" for i in range(500)]+["z/hesap.py","z/test_hesap.py"])
        for mode in ("assistant","coder"):
            s.work("hesap.py dosyasını sadece incele, kodu değiştirme.",mode,"")
            turn,tools=s.engine.chat.call_args.args
            names={t["function"]["name"] for t in tools}
            self.assertEqual(names,{"read_file","read_lines","list_files","search"})
            if mode=="coder":
                self.assertIn("z/hesap.py",turn[-1]["content"])
                self.assertIn("z/test_hesap.py",turn[-1]["content"])
        s.work("Yeni konu, başka proje","coder","")
        self.assertEqual(len(s.engine.chat.call_args.args[0]),2)

    def test_assistant_device_list(self):
        s=self.s
        s.work("Telefondaki dosyaları listele","assistant","")
        self.assertIn("eşleşmiş cihaz yok",s.messages[-1]["text"])
        uid,_=self.pair()
        s.device=lambda:uid
        (esitle.folder(uid)/"liste.txt").write_text("içerik",encoding="utf8")
        s.work("Eşitlenen dosyaları göster.","assistant","")
        self.assertIn("liste.txt",s.messages[-1]["text"])
        self.assertNotIn("içerik",s.messages[-1]["text"])
        s.engine.chat.assert_not_called()

    def test_coder_evidence(self):
        s=self.s
        s.names=Mock(return_value=["test_hesap.py"])
        question="test_hesap.py dosyasını çalıştır."
        final={"role":"assistant","content":"Test geçti."}
        def call(name):
            return {"role":"assistant","tool_calls":[{"id":name,"function":{"name":name,"arguments":{"path":"test_hesap.py"}}}]}
        s.engine.chat.side_effect=[final,final]
        s.work(question,"coder","")
        self.assertIn("doğrulanamadı",s.messages[-1]["text"])
        for source,code,expected in (("raise SystemExit(1)",1,"başarısız"),
                                     ("raise SystemExit(0)",0,"doğrulanamadı"),
                                     ("assert 3+2==5",0,"Test geçti.")):
            (self.root/"test_hesap.py").write_text(source)
            s.engine.chat.side_effect=[call("read_file"),call("run_python"),final]
            s.work(question,"coder","")
            run=next(m for m in reversed(s.messages) if m["text"].startswith("Python çalıştı"))
            self.assertIn(f"Çıkış kodu {code}",run["detail"])
            self.assertIn(expected,s.messages[-1]["text"])
        self.assertFalse(ajan.test_run("powershell",{"command":"Get-Content test_hesap.py"}))
        self.assertTrue(ajan.test_run("powershell",{"command":"python -m unittest discover"}))
        s.engine.chat.side_effect=[{"content":"Çalıştırmadım."}]
        s.work("Test ekle, testleri çalıştırma.","coder","")
        names={t["function"]["name"] for t in s.engine.chat.call_args.args[1]}
        self.assertNotIn("powershell",names)
        self.assertNotIn("run_python",names)
        self.assertIn("edit_file",names)
        self.assertEqual(s.messages[-1]["text"],"Çalıştırmadım.")

    def test_local_actions(self):
        s=self.s
        with patch.object(ajan.webbrowser,"open_new_tab",return_value=True) as web:
            s.use("open_page",dict(url="https://example.org/"))
            web.assert_called_once_with("https://example.org/")
            self.assertRaises(ValueError,s.use,"open_page",dict(url="file:///x"))
        (self.root/"a.txt").write_bytes(b"42")
        s.use("rename_file",dict(path="a.txt",new="b.txt"))
        self.assertEqual((self.root/"b.txt").read_bytes(),b"42")
        self.assertRaises(ValueError,s.use,"rename_file",dict(path="b.txt",new="../c.txt"))
        self.assertIsNone(s.pending)
        self.assertFalse(ajan.Session(s.engine,True,automatic=True).automatic)

    def test_synced_edit_rename_and_send(self):
        s=self.s
        uid,_=self.pair()
        s.device=lambda:uid
        (self.root/"note.txt").write_text("Ders 1")
        s.use("device_files",dict(path="note.txt",action="send"))
        self.assertEqual(s.use("device_files",dict(path="note.txt",action="read")),"Ders 1")
        s.use("device_edit",dict(path="note.txt",action="edit",old="1",new="2"))
        s.use("device_edit",dict(path="note.txt",action="rename",new="lesson.txt"))
        self.assertEqual((esitle.folder(uid)/"lesson.txt").read_text(),"Ders 2")
        self.assertEqual((self.root/"note.txt").read_text(),"Ders 1")
        s.use("device_files",dict(path="lesson.txt",action="receive"))
        self.assertEqual((self.root/"lesson.txt").read_text(),"Ders 2")

    def test_link_guard_simulated(self):
        p=self.root/"k.txt"
        p.write_text("test")
        with patch.object(Path,"lstat",return_value=Mock(st_file_attributes=0,st_nlink=2)):
            self.assertRaises(ValueError,ajan.dosya.check_link,p)

    def test_normal_desktop_no_repeat(self):
        with patch.object(ajan.komut,"run",return_value="OK") as command:
            self.s.use("powershell",dict(command="Write-Output 42"))
            command.assert_called_once()
            self.assertIsNone(self.s.pending)
        with patch.object(ajan.komut,"run") as command:
            s=ajan.Session(self.s.engine,mobile=True,root=self.root,automatic=True)
            self.assertRaises(ValueError,s.use,"powershell",dict(command="Write-Output 42"))
            command.assert_not_called()
