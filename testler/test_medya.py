from pathlib import Path
from unittest.mock import Mock,patch
import base64, json, os, sys, tempfile, unittest, zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, astra, medya, motor, esitle

class MediaTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch.object(motor,"DATA",self.root))
        self.enterContext(patch.object(esitle,"ROOT",self.root/"sync"))
        self.enterContext(patch.object(ajan,"notes",return_value=[]))
        self.enterContext(patch.object(ajan,"near_example",return_value=None))
        self.enterContext(patch.object(ajan,"get_prefs",return_value=""))
        self.s=ajan.Session(Mock(ctx=24576,ready=True,vision=True),root=self.root,automatic=True)

    def test_pdf_and_attachment(self):
        def api(op,**d):return astra.api(self.s,"media",dict(op=op,**d))
        root=medya.folder(self.s)
        doc=medya.create(self.root,"pdf",title="Çalışma",text="İstanbul'da öğle\n"*110)
        data=(self.root/doc).read_bytes()
        job=api("uploadStart",name=doc,size=len(data))
        api("uploadPart",id=job["id"],offset=0,data=base64.b64encode(data).decode())
        api("uploadEnd",id=job["id"])
        self.assertEqual(api("manifest")["items"][0]["name"],doc)
        self.assertIn("öğle",medya.read(root,doc,page=2)[0])
        self.s.engine.chat.return_value={"content":"Özet"}
        self.s.work("Özetle","assistant","",media=doc)
        self.assertIn("İstanbul",str(self.s.engine.chat.call_args))
        other=api("create",options=dict(op="pdf",title="Çalışma",text="Yeni"))["name"]
        self.assertNotEqual(other,doc)
        self.assertEqual(data,(root/doc).read_bytes())
        self.assertRaises(ValueError,medya.read,root,"../"+doc)
        self.assertRaises(ValueError,api,"uploadStart",name="a.exe",size=10)
        mobile=ajan.Session(self.s.engine,mobile=True,root=self.root)
        mobile.device=lambda:"d"*40
        self.assertRaises(ValueError,astra.api,mobile,"media",{"op":"open"})
        self.assertRaises(ValueError,medya.read,medya.folder(mobile),doc)

    def test_pdf_pages_and_search(self):
        root=medya.folder(self.s)
        name=medya.create(root,"pdf",title="Kayıtlar",text="Örnek satır\n"*315+"İŞLEM 5729")
        result=medya.pdf_inspect(root,name,query="işlem")
        self.assertIn("5729",result)
        page=int(result.split("[Sayfa ")[1].split("]")[0])
        self.assertGreater(page,8)
        self.assertIn("5729",medya.pdf_inspect(root,name,str(page)))
        self.assertIn("kelime",medya.pdf_inspect(root,name,query=""))
        self.assertRaises(ValueError,medya.pdf_inspect,root,name,"0")
        self.assertRaises(ValueError,medya.pdf_inspect,root,"../"+name)

    def test_pdf_agent_report(self):
        root=medya.folder(self.s)
        name=medya.create(root,"pdf",title="Kayıt",text="Tutar 5729 TL")
        def call(name,**args):
            return dict(role="assistant",tool_calls=[dict(id=name,function=dict(name=name,arguments=args))])
        self.s.engine.chat.side_effect=[call("analyze_pdf",page="1",query="Tutar"),
            call("read_pdf",page="1",offset="0"),
            call("create_pdf",title="Özet",text="## Bulgular\n- 5729 TL [s. 1]"),dict(content="Hazır.")]
        self.s.work("Belgeyi analiz et ve PDF oluştur.","assistant","",media=name)
        self.assertIn(".pdf",self.s.messages[-1]["text"])
        out=next(p for p in root.glob("*.pdf") if p.name!=name)
        data=medya.pdf_inspect(root,out.name)
        self.assertIn("5729 TL",data)
        self.assertNotIn("##",data)
        self.assertEqual({t["function"]["name"] for t in self.s.engine.chat.call_args.args[1]},
                         {"read_pdf","analyze_pdf","create_pdf"})

    def test_pdf_read_only(self):
        doc=medya.create(medya.folder(self.s),"pdf",title="Veri",text="İçerik")
        self.s.engine.chat.return_value=dict(content="Kısa özet")
        self.s.work("Sadece incele ve özetle.","assistant","",media=doc)
        self.assertEqual({t["function"]["name"] for t in self.s.engine.chat.call_args.args[1]},
                         {"read_pdf","analyze_pdf"})

    def test_pdf_needs_real_file(self):
        self.s.engine.chat.side_effect=[dict(content="Hazır.")]*2
        self.s.work("Bir PDF oluştur.","assistant","")
        self.assertIn("oluşturulamadı",self.s.messages[-1]["text"])

    def test_pdf_create_from_chat(self):
        self.s.engine.chat.side_effect=[dict(role="assistant",tool_calls=[dict(id="pdf",
            function=dict(name="create_pdf",arguments=dict(title="Plan",text="## Hafta\n- Çalışma")))]),
            dict(content="Hazır.")]
        self.s.work("Haftalık çalışma planını PDF olarak hazırla.","assistant","")
        self.assertIn("Plan.pdf",self.s.messages[-1]["text"])
        self.assertIn("Çalışma",medya.pdf_inspect(medya.folder(self.s),"Plan.pdf"))

    def test_duplicate_and_share(self):
        root=medya.folder(self.s)
        def upload(name,b):
            def send(op,**d):return astra.api(self.s,"attachment",dict(op=op,**d))
            uid=send("uploadStart",name=name,size=len(b))["id"]
            send("uploadPart",id=uid,offset=0,data=base64.b64encode(b).decode())
            return send("uploadEnd",id=uid)
        upload("a.txt",b"original")
        for name in ("a.txt","other.txt"):
            dup=upload(name,b"original")
            self.assertEqual(dup["existing"],"a.txt")
            self.assertEqual(len(list(root.iterdir())),1)
        def media(op,**d):return astra.api(self.s,"media",dict(op=op,name="a.txt",**d))
        self.assertEqual(media("reuse",hash=dup["hash"])["name"],"a.txt")
        self.assertRaises(ValueError,media,"reuse",hash="wrong")
        self.assertEqual(upload("a.txt",b"different")["name"],"a (2).txt")
        uid="d"*40
        with patch.object(astra.link,"links",{uid:Mock()}):
            self.assertRaises(ValueError,media,"send",channel="b"*40)
            media("send",channel=uid)
            self.assertTrue(media("send",channel=uid)["existing"])
            self.assertEqual((esitle.folder(uid)/"a.txt").read_bytes(),b"original")
        self.s.android=lambda:uid
        self.assertEqual(upload("new.txt",b"from pc")["name"],"Telefon:new.txt")
        self.assertEqual(upload("new.txt",b"from pc")["existing"],"new.txt")
        (esitle.folder(uid)/"new.txt").write_bytes(b"from phone")
        self.assertIn("from phone",medya.read(*medya.locate(self.s,"Telefon:new.txt"))[0])
        self.assertTrue(media("manifest")["sync"])
        self.assertEqual(media("attach")["name"],"Telefon:a.txt")

    def test_shared_pdf_through_agent(self):
        uid="e"*40
        self.s.android=lambda:uid
        phone=ajan.Session(self.s.engine,mobile=True,root=self.root)
        phone.device=lambda:uid
        name=medya.create(medya.folder(phone),"pdf",title="Belge",text="Sipariş 5729")
        selected=astra.api(self.s,"media",dict(op="attach",name="Telefon:"+name))
        self.s.engine.chat.return_value=dict(content="5729 [s. 1]")
        self.s.work("Belgedeki siparişi bul","assistant","",media=selected["name"])
        self.assertIn("Sipariş 5729",str(self.s.engine.chat.call_args))
        self.assertFalse((medya.folder(self.s)/name).exists())
        self.s.android=lambda:None
        self.assertRaises(ValueError,medya.locate,self.s,selected["name"])

    def test_switch_phone_while_uploading(self):
        first="a"*40
        second="b"*40
        self.s.android=lambda:first
        job=medya.attachment(self.s,dict(op="uploadStart",name="ek.txt",size=2))
        self.s.android=lambda:second
        try:
            self.assertRaises(ValueError,medya.attachment,self.s,dict(op="uploadPart",
                              id=job["id"],offset=0,data="QUI="))
            for uid in (first,second):
                self.assertFalse((esitle.folder(uid)/"ek.txt").exists())
        finally:
            esitle.discard("attach-pc")

    def test_repeated_scan_stops_and_creates(self):
        doc=medya.create(medya.folder(self.s),"pdf",title="Ders",text="KNN\n"*315)
        def call(name,**kwargs):
            return dict(role="assistant",tool_calls=[dict(id=name,function=dict(name=name,arguments=kwargs))])
        scan=call("analyze_pdf",page="1",query="")
        self.s.engine.chat.side_effect=[scan,scan,call("create_pdf",title="Not",text="KNN özeti")]
        self.s.work("Notları PDF haline getir","assistant","",media=doc)
        self.assertEqual(sum(m["text"].startswith("PDF incelendi") for m in self.s.messages),1)
        self.assertIn("Not.pdf",self.s.messages[-1]["text"])
        self.assertEqual([x["function"]["name"] for x in self.s.engine.chat.call_args.args[1]],["create_pdf"])
        self.assertIsNone(self.s.resume)
        self.assertTrue(ajan.RESUME.fullmatch(ajan.normal("işin bitene kadar devam et daha izin almana gerek yok")))

    def test_clock_math_midnight(self):
        self.s.work("Saat 23.55'ten 15 dakika sonra saat kaç olur?","assistant","")
        self.assertEqual(self.s.messages[-1]["text"],"00:10")
        self.s.engine.chat.assert_not_called()

    def test_media(self):
        make=lambda op,**kw:medya.create(self.root,op,**kw)
        p=make("card",title="Örnek",text="İstanbul")
        pic=make("image",name=p,crop="10,10,600,400",width="300")
        self.assertEqual(medya.picture(self.root/pic).size,(300,200))
        v=make("video",name=pic,duration="1")
        cut=make("video",name=v,start=".1",duration=".4",crop="0,0,200,150")
        self.assertTrue(medya.read(self.root,cut)[1].startswith("data:image/jpeg"))
        frame=make("frame",name=cut)
        self.assertEqual(medya.picture(self.root/frame).size,(200,150))
        self.assertRaises(ValueError,make,"image",name=p,crop="0,0,2000,2000")

    def test_office(self):
        for ext,part,xml in [("docx","word/document.xml","<p><t>Örnek</t></p>"),
                             ("pptx","ppt/slides/slide1.xml","<p><t>Örnek</t></p>"),
                             ("xlsx","xl/worksheets/sheet1.xml","<row><c r='A1'><v>Örnek</v></c></row>")]:
            name="test."+ext
            with zipfile.ZipFile(self.root/name,"w") as z:z.writestr(part,"<root xmlns='urn:test'>"+xml+"</root>")
            self.assertIn("Örnek",medya.read(self.root,name)[0])

    def test_clock(self):
        self.assertIn("Yerel zaman",ajan.clock_context("Merhaba",True))
        self.assertNotIn("Yerel zaman",ajan.clock_context("Kahve öner",False))
        self.assertIn("Yerel zaman",ajan.clock_context("Bugün günlerden ne?",False))
        self.assertIn("Yerel zaman",ajan.clock_context("Saat kaç?",False))

    def test_youtube_mock(self):
        with patch.dict(os.environ,GEMINI_API_KEY="x"*39),patch("http.client.HTTPSConnection") as client:
            response=client.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps({"usage":{"total_tokens":75},"steps":[{"type":"model_output","content":[{"type":"text","text":"özet"}]}]})
            self.assertRaises(ValueError,medya.youtube,"https://example.org/watch?v=12345678900")
            usage={}
            self.assertEqual(medya.youtube("https://youtu.be/12345678900?si=remove",usage=usage),"özet")
            self.assertEqual(usage["total_tokens"],75)
            body=client.return_value.request.call_args.args[2]
            self.assertNotIn("remove",body)
            self.assertNotIn("x"*39,body)
            self.assertEqual(json.loads(body)["generation_config"]["max_output_tokens"],2048)

    def test_chat_upload(self):
        for mobile in [False,True]:
            s=ajan.Session(self.s.engine,mobile=mobile,root=self.root)
            s.device=lambda:"a"*40
            def call(op,**data):
                return astra.api(s,"attachment",dict(op=op,**data))
            def attach(name,raw):
                start=call("uploadStart",name=name,size=len(raw))
                for off in range(0,len(raw),start["chunk"]):
                    call("uploadPart",id=start["id"],offset=off,data=base64.b64encode(raw[off:off+start["chunk"]]).decode())
                return call("uploadEnd",id=start["id"])["name"]
            root=medya.folder(s)
            raw="print('Merhaba')\n".encode()*29000
            name=attach("test.py",raw)
            self.assertEqual(attach("test.py",b"yeni"),"test (2).py")
            self.assertEqual((root/name).read_bytes(),raw)
            self.assertIn("Merhaba",medya.read(root,name,page=2)[0])
            self.assertIn("Merhaba",medya.read(root,attach("README",b"Merhaba"))[0])
            self.assertIn("bayt",medya.read(root,attach("veri.dat",b"\x00\xff"))[0])
            self.assertRaises(ValueError,call,"uploadStart",name="../a.txt",size=10)
            self.assertRaises(ValueError,call,"uploadStart",name="a.pdf",size=51*1024**2)
            self.assertRaises(ValueError,call,"create",name="a.pdf")
            self.assertRaises(ValueError,call,"manifest")
            doc=medya.create(self.root,"pdf",title="Rapor",text="Toplam 372")
            self.assertIn("372",medya.read(root,attach(doc,(self.root/doc).read_bytes()))[0])

    def test_video_chat(self):
        for url in ("https://www.youtube.com/watch?v=12345678900&si=test","youtu.be/12345678900","https://m.youtube.com/shorts/12345678900"):
            self.s.reset()
            q=f"Şu videoyu izle ve özetle ({url})."
            with patch.object(self.s,"confirm") as confirm,patch.object(medya,"youtube",return_value="Video yanıtı") as request:
                self.s.work(q,"assistant","")
                self.assertTrue(confirm.call_args.kwargs["force"])
                self.assertEqual(confirm.call_args.args[0],"gemini")
                request.assert_called_once_with("https://www.youtube.com/watch?v=12345678900","",usage={})
                self.assertEqual(self.s.messages[-1]["text"],"Video yanıtı")
                self.assertEqual(self.s.history[-1]["content"],"Video yanıtı")
        self.s.engine.chat.assert_not_called()
        for q in ("https://youtu.be/12345678900","https://youtu.be/12345678900 özetleme","https://evil.test/youtu.be/12345678900 izle"):
            self.assertFalse(medya.chat_video(q,ajan.normal(q)))

    def test_opendocument_and_zip(self):
        for ext in ("odt","ods","odp","zip"):
            name="ornek."+ext
            with zipfile.ZipFile(self.root/name,"w") as z:
                z.writestr("content.xml","<root><p>Örnek <span>dosya</span></p></root>")
            self.assertIn("Örnek dosya" if ext!="zip" else "content.xml",medya.read(self.root,name)[0])
