"""Voxel regresyonları. Yalnız geçici proje ve yerel deneme klasörleri kullanır."""
from pathlib import Path
import sys, tempfile, time, unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, astra, dosya, komut, masaustu, projeler


class VoxelTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=dosya.ATOLYE)
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/"ornek"
        self.root.mkdir()
        self.enterContext(patch.object(dosya,"DATA",self.base/"veri"))
        self.enterContext(patch.object(dosya,"ATOLYE",self.root))
        self.repo=projeler.Projects(self.base/"projects.json",self.base/"offline",self.base/"yerel")
        self.uid=self.repo.ident(self.root)
        self.target=self.repo.local/("ornek-"+self.uid)
        self.enterContext(patch.object(astra,"projects",self.repo))
        self.engine=Mock(ready=True,vision=True,ctx=12288)
        self.session=ajan.Session(self.engine,root=self.root)
        self.session.changed=self.repo.changed
        self.file=self.root/"deneme.py"
        self.file.write_bytes(b"x=1")

    def test_backup_local_only_and_conflicts(self):
        for name,data in [(".gitignore","ignore.py"),(".voxelignore","test.txt"),("ignore.py","ok"),
                          ("test.txt","ok"),("key.txt","password=12345678"),(".env","secrets")]:
            (self.root/name).write_text(data)
        self.repo.sync()
        self.assertEqual([f.name for f in self.target.iterdir()],[self.file.name])
        self.assertNotIn("cloud",self.repo.status[self.uid])
        self.assertNotIn("error",self.repo.status[self.uid])
        self.assertFalse(self.repo.drive.exists())
        aside=self.target/self.file.name
        aside.write_bytes(b"x=99")
        self.file.write_bytes(b"x=1234")
        self.repo.changed(self.root)
        self.repo.sync()
        self.assertEqual(aside.read_bytes(),b"x=99")
        self.assertEqual(next(self.target.glob("*Voxel*")).read_bytes(),b"x=1234")
        self.repo.changed(self.root)
        self.repo.sync()
        self.assertEqual(self.repo.status[self.uid]["copied"],0)
        self.assertEqual(len(list(self.target.iterdir())),2)

    def test_initial_backup_marks_user_change(self):
        self.repo.sync()
        self.file.write_bytes(b"x=2")
        self.assertTrue(dosya.externally_changed(self.root,self.file.name,b"x=2"))

    def test_preserve_edits_after_preview(self):
        self.session.read_tool(self.file.name)
        def changed(*_):
            self.file.write_bytes(b"x=99")
        self.session.confirm=changed
        self.session.use("edit_file",{"path":self.file.name,"old":"x=1","new":"x=2"})
        self.assertEqual(self.file.read_bytes(),b"x=99")
        self.assertEqual(next(self.root.glob("*Voxel*")).read_bytes(),b"x=2")
        self.session.undo_last()
        self.assertEqual(list(self.root.iterdir()),[self.file])
        self.assertEqual(self.file.read_bytes(),b"x=99")

    def test_preserve_edits_between_saves(self):
        self.session.confirm=Mock()
        for val in ["2","3"]:
            self.session.read_tool(self.file.name)
            self.session.use("write_file",{"path":self.file.name,"content":"x="+val})
            if val=="2":
                self.assertEqual(self.file.read_bytes(),b"x=2")
                self.file.write_bytes(b"x=55")
        self.assertEqual(self.file.read_bytes(),b"x=55")
        self.assertEqual(next(self.root.glob("*Voxel*")).read_bytes(),b"x=3")

    def test_phone_scope(self):
        s=ajan.Session(self.engine,True)
        s.changed=self.repo.changed
        astra.api(s,"select",{"id":self.uid})
        self.assertEqual(astra.api(s,"read",{"name":self.file.name})["text"],"x=1")
        self.assertFalse(any(i['path'] for i in astra.api(s,'projects',{})['items']))
        self.assertRaises(ValueError,astra.api,s,"upload",{"name":"x.py","text":"x=1","project":"old"})
        for action in ("mini","windows","access","projectSettings","folder","backup","prefs","connect","quit"):
            self.assertRaises(ValueError,astra.api,s,action,{})
        for tool in ("powershell","pointer","observe_window","type_text","run_python"):
            self.assertRaises(ValueError,s.use,tool,{})
        s.confirm=Mock()
        s.read_tool(self.file.name)
        s.use("edit_file",{"path":self.file.name,"old":"x=1","new":"x=42"})
        self.assertTrue(self.repo.status[self.uid]["pending"])
        self.repo.sync()
        self.assertEqual((self.target/self.file.name).read_bytes(),b"x=42")
        self.assertEqual(self.file.read_bytes(),b"x=42")
        self.repo.update(self.uid,False,True)
        self.assertRaises(ValueError,astra.api,s,"read",{"name":self.file.name})
        self.assertNotIn(self.uid,[p["id"] for p in self.repo.listing(True)])

    def test_phone_ignored_paths(self):
        s=ajan.Session(self.engine,True,self.root)
        (self.root/".voxelignore").write_text("deneme.py")
        self.assertNotIn(self.file.name,s.names())
        self.assertRaises(ValueError,s.read_tool,self.file.name)
        (self.root/"config.json").write_text('{"password":"123456"}')
        self.assertRaises(ValueError,s.read_tool,"config.json")

    def test_literal_terminal(self):
        s=self.session
        s.ask("/ps Write-Output (6 * 7)")
        for _ in range(120):
            if s.pending:break
            time.sleep(.02)
        self.assertEqual(s.pending["kind"],"terminal")
        self.assertEqual(s.pending["diff"],"Write-Output (6 * 7)")
        s.decide(s.pending["id"],True)
        for _ in range(200):
            if not s.active:break
            time.sleep(.05)
        self.assertIn("42",s.messages[-1].get("detail",""))
        self.assertTrue(self.repo.status[self.uid]["pending"])
        self.engine.chat.assert_not_called()

    def test_terminal_cancel(self):
        self.session.stop.set()
        self.assertRaises(InterruptedError,komut.run,self.root,"Write-Output 1",self.session.stop)
        self.assertRaises(ValueError,komut.validate,"test\u202etxt")

    def test_desktop_requires_access_and_frame(self):
        s=self.session
        self.assertRaises(ValueError,s.desk.act,s,"pointer",{"window":"123-456"})
        s.desk.selected={"123-456":"Test"}
        with patch.object(masaustu,"target_id",return_value=(123,{"title":"Test"})):
            self.assertRaises(ValueError,s.desk.act,s,"pointer",{"window":"123-456"})
        s.reset()
        self.assertEqual(s.desk.selected,{})
        self.assertRaises(ValueError,masaustu.normalize,"1001")

    def test_pointer_preview_and_focus_guard(self):
        # No real windows, screenshots, key presses or mouse activity during tests.
        s=self.session
        s.confirm=Mock()
        key="123-456"
        s.desk.selected={key:"Test"}
        self.enterContext(patch.object(masaustu,"target_id",return_value=(123,{"title":"Test"})))
        self.enterContext(patch.object(masaustu,"focus"))
        self.enterContext(patch.object(masaustu,"rect",return_value=(20,40,501,301)))
        self.enterContext(patch.object(masaustu.ImageGrab,"grab",return_value=masaustu.Image.new("RGB",(501,301))))
        u=self.enterContext(patch.object(masaustu,"user"))
        sent=self.enterContext(patch.object(masaustu,"send"))
        u.GetAsyncKeyState.return_value=0
        u.GetForegroundWindow.return_value=123
        u.GetAncestor.return_value=123
        args={"window":key,"action":"click","x":"500","y":"500"}
        s.use("observe_window",{"window":key})
        self.assertEqual(s.confirm.call_args.args[0],"view")
        s.use("pointer",args)
        self.assertEqual(s.confirm.call_args.kwargs["point"],[500,500])
        u.SetCursorPos.assert_called_once_with(270,190)
        self.assertEqual(len(sent.call_args.args[0]),2)
        self.assertRaises(ValueError,s.use,"pointer",args)
        s.use("observe_window",{"window":key})
        u.GetForegroundWindow.return_value=321
        self.assertRaises(ValueError,s.use,"type_text",{"window":key,"text":"test"})
        sent.assert_called_once()

    def test_full_bridge_permissions(self):
        link=astra.Devices()
        self.enterContext(patch.object(astra,"link",link))
        info=astra.api(self.session,"connect",{})
        def relay(path,payload,auth=""):
            return astra.api(self.session,"relay",dict(route=path,payload=payload,
                             channel=info["channel"],auth=auth))
        token=relay("pair",{"pin":info["pin"]})["result"]["key"]
        self.assertEqual(relay("select",{"id":self.uid},token)["status"],200)
        self.assertEqual(relay("read",{"name":"deneme.py"},token)["result"]["text"],"x=1")
        self.assertEqual(relay("windows",{},token)["status"],403)
        astra.api(self.session,"disconnect",{})
        self.assertEqual(relay("state",{},token)["status"],401)

    def test_image(self):
        image=masaustu.Image.new("RGB",(1440,1024),"red")
        url=masaustu.jpeg(image)
        self.assertTrue(masaustu.image_input(url).startswith("data:image/jpeg;base64,"))
        self.assertRaises(ValueError,masaustu.image_input,"data:text/html;base64,ABC")

if __name__=="__main__":
    unittest.main(verbosity=2)

