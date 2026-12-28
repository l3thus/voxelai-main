"""Kullanıcının Masaüstü ve Gemini akışları. Gerçek cihaza ve API'ye dokunmaz."""
from pathlib import Path
import os, sys, tempfile, time, unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import ajan, esitle, gemini_ayar, masaustu_dosya, medya, motor


def lookup(term):
    return {"role":"assistant","tool_calls":[{"id":"q","function":{
        "name":"list_files","arguments":{"filter":term}}}]}


class ConversationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.desktop=root/"Desktop"
        self.desktop.mkdir()
        self.project=root/"Proje"
        self.project.mkdir()
        self.shot="Ekran görüntüsü 2026-11-29 025211.png"
        for name in [self.shot,"Screenshot 2026-12-01 134512.png","Yıllık Rapor.pdf","desktop.ini",".gizli"]:
            (self.desktop/name).write_bytes(b"sample")
        (self.desktop/"Dersler").mkdir()
        (self.project/"hesap.py").write_bytes(b"")
        self.enterContext(patch.object(masaustu_dosya,"folder",return_value=self.desktop))
        self.enterContext(patch.object(esitle,"ROOT",root/"sync"))
        self.enterContext(patch.object(motor,"DATA",root))
        self.enterContext(patch.object(ajan,"notes",return_value=[]))
        self.enterContext(patch.object(ajan,"near_example",return_value=None))
        self.enterContext(patch.object(ajan,"get_prefs",return_value=""))
        self.engine=Mock(ctx=12288,ready=True,vision=False)
        self.engine.chat.return_value={"content":"Anlaşıldı."}
        self.s=ajan.Session(self.engine,root=self.project,automatic=True)
        self.s.device=lambda:"a"*40
        self.shared=esitle.folder(self.s.device())
        (self.shared/"Voxel.apk").write_bytes(b"")

    def test_selamlasmayi_model_uretir(self):
        ajan.near_example.return_value="naber\nkayıtlı yanıt"
        self.engine.chat.return_value={"content":"Selam, nasıl gidiyor?"}
        self.assertEqual(self.ask("Naber?"),"Selam, nasıl gidiyor?")
        self.engine.chat.assert_called_once()
        ajan.near_example.assert_not_called()
        self.assertNotIn("kayıtlı yanıt",str(self.engine.chat.call_args))

    def test_sohbet_baglam_ve_konu_degistirme(self):
        self.ask("İlk oyunumu bitirdim.")
        self.ask("Ama beklediğim kadar sevinemedim.")
        self.assertIn("İlk oyunumu bitirdim.",str(self.engine.chat.call_args))
        self.ask("Yeni konu, hava neden mavi?")
        self.assertNotIn("İlk oyunumu bitirdim.",str(self.engine.chat.call_args))

    def test_soruya_sadece_onay_verilirse_bir_kez_dene(self):
        self.engine.chat.side_effect=[{"content":"Tamam."},{"content":"İyiyim, sen nasılsın?"}]
        self.assertEqual(self.ask("naber"),"İyiyim, sen nasılsın?")
        self.assertEqual(self.engine.chat.call_count,2)
        self.assertEqual(self.engine.chat.call_args.args[1],[])

    def test_onay_istendiginde_koru(self):
        self.engine.chat.return_value={"content":"Tamam."}
        self.assertEqual(self.ask("Sadece tamam yaz"),"Tamam.")
        self.engine.chat.assert_called_once()

    def test_gereksiz_onay_girisleri(self):
        for prefix in ("Tamam, ","Tamamdır. ","Anladım, ","Tabii! "):
            self.engine.chat.return_value={"content":prefix+"iyiyim, sen?"}
            self.assertEqual(self.ask("Naber?"),"İyiyim, sen?")
        self.assertEqual(ajan.conversational_text("Aynen tekrarla","Tamam, geldim."),"Tamam, geldim.")

    def ask(self,q):
        self.s.work(q,"assistant","")
        message=self.s.messages[-1]
        self.assertEqual(message["kind"],"assistant",message)
        return message["text"]

    def decide(self,q,kind,allow):
        self.s.ask(q,"assistant")
        try:
            for _ in range(200):
                if self.s.pending or not self.s.active:break
                time.sleep(.01)
            self.assertIsNotNone(self.s.pending,self.s.messages)
            self.assertEqual(self.s.pending["kind"],kind)
            self.s.decide(self.s.pending["id"],allow)
            for _ in range(200):
                if not self.s.active:break
                time.sleep(.01)
            self.assertFalse(self.s.active)
        finally:
            if self.s.active:self.s.cancel()

    def test_user_transcript(self):
        self.ask("senden bi dosyayı telefonuma atmanı istesem halledebilirmisin?")
        self.engine.chat.reset_mock()
        first=self.ask("ilk olarak masaüstümdeki ekran görüntüsünü at")
        self.assertIn(self.shot,first)
        self.assertIn("Hangisini",first)
        for q in ("benim bilgisayarımdaki masaüstü klasörümden bahsediyorum",
                  "lan dedim ya masaüstü diye",
                  "proje klasöründen bahsetmiyorum onun 2 üst klasörü olan masaüstü klasörü",
                  f"/pd cd {self.desktop} = masaüstü dediğim yer",
                  "masaüstü klasöründeki dosyaları listele",
                  f"tamam o zaman {self.desktop} klasörüne eriş ve içindeki dosyaları listele"):
            listing=self.ask(q)
            self.assertIn(self.shot,listing,q)
            self.assertIn("Dersler/",listing)
            for wrong in ("hesap.py","Voxel.apk","desktop.ini",".gizli"):
                self.assertNotIn(wrong,listing)
        result=self.ask("bak isteyince ne güzel buluyosun şimdi ekran görüntüsü 2026-11-29 ... isimli resimi bul ordan")
        self.assertIn(self.shot,result)
        self.assertNotIn("2026-12-01",result)
        self.assertFalse((self.shared/self.shot).exists())
        self.decide("Onu telefonuma gönder","desktop",True)
        self.assertEqual((self.shared/self.shot).read_bytes(),b"sample")
        self.assertIn("Teslim henüz doğrulanmadı",self.s.messages[-1]["text"])
        self.assertEqual(self.s.root,self.project)
        self.engine.chat.assert_not_called()

    def test_choices_and_cancellation(self):
        self.ask("Masaüstündeki ekran görüntüsünü telefonuma gönder")
        self.decide("1","desktop",False)
        self.assertFalse((self.shared/self.shot).exists())
        self.assertIn("bulamadım",self.ask("Masaüstünde eksik.png isimli dosyayı bul"))
        self.assertIn("Yıllık Rapor.pdf",self.ask('Masaüstündeki "yillik rapor" dosyasını bul'))
        self.assertIn("Voxel.apk",self.ask("Telefondaki dosyaları listele"))
        self.assertFalse(self.s.desktop.active)
        self.s.reset()
        self.assertFalse(self.s.desktop.names)

    def test_scope_and_recheck(self):
        s=ajan.Session(self.engine,True,root=self.project)
        s.work("Masaüstündeki dosyaları listele","assistant","")
        self.assertIn("PC erişimi",s.messages[-1]["text"])
        self.engine.chat.assert_not_called()
        def change(*args,**kwargs):
            if kwargs.get("force"):(self.desktop/self.shot).write_bytes(b"different")
        with patch.object(self.s,"confirm",side_effect=change):
            self.s.work("Masaüstündeki ekran görüntüsü 2026-11-29 telefonuma gönder","assistant","")
        self.assertIn("Dosya değişti",self.s.messages[-1]["text"])
        self.assertFalse((self.shared/self.shot).exists())

    def test_repeated_query_and_resume(self):
        self.engine.chat.side_effect=[lookup("yok"),lookup("YOK"),{"content":"Devam edildi."}]
        self.assertIn("tekrarlandı",self.ask("Projede yok dosyasını bul"))
        self.assertEqual(sum(m["kind"]=="step" for m in self.s.messages),1)
        self.assertEqual(self.ask("devam et"),"Devam edildi.")
        turn,tools=self.engine.chat.call_args.args
        self.assertIn("Projede yok",turn[-1]["content"])
        self.assertIn("list_files yok",turn[-1]["content"])
        self.assertIn("list_files",[t["function"]["name"] for t in tools])
        self.assertIsNone(self.s.resume)

    def test_old_limit_and_pause(self):
        self.engine.chat.side_effect=[lookup(str(i)) for i in range(13)]+[{"content":"Bitti."}]
        self.assertEqual(self.ask("Proje dosyalarını ara"),"Bitti.")
        self.engine.chat.side_effect=[lookup(str(i)) for i in range(ajan.STEP_LIMIT)]
        self.assertIn("devam et",self.ask("Proje dosyalarını ara"))
        self.assertIsNotNone(self.s.resume)
        self.s.reset()
        self.assertIsNone(self.s.resume)

    def test_key_and_errors(self):
        p=motor.DATA/"gemini.dpapi"
        with patch.dict(os.environ,GEMINI_API_KEY=""),patch("http.client.HTTPSConnection") as conn:
            gemini_ayar.save_key("x"*39)
            saved=p.read_bytes()
            self.assertNotIn(b"x"*39,saved)
            self.assertRaisesRegex(ValueError,"Ctrl\\+V",gemini_ayar.save_key,"\x16")
            self.assertEqual(p.read_bytes(),saved)
            self.assertEqual(medya.gemini_key(),"x"*39)
            with patch.dict(os.environ,GEMINI_API_KEY="\x16"):
                self.assertRaisesRegex(ValueError,"Ctrl\\+V",medya.youtube,"youtu.be/12345678900")
            conn.assert_not_called()
        for code,body,hint in [(400,b"API_KEY_INVALID","Anahtar"),(400,b"video","herkese"),
                               (403,b"","izin"),(429,b"","sınır")]:
            error=str(medya.gemini_error(code,body+b" SECRET"))
            self.assertIn(hint,error)
            self.assertNotIn("SECRET",error)

    def test_video_quota(self):
        with patch.object(medya,"youtube",return_value="Video özeti") as request:
            self.decide("youtu.be/12345678900 izle","gemini",False)
            request.assert_not_called()
            self.ask("https://youtu.be/12345678900?si=abcd")
            self.decide("izle ve özetle","gemini",True)
            self.assertEqual(self.ask("youtube.com/shorts/12345678900 izle"),"Video özeti")
            self.ask("Kaçıncı saniyede?")
            self.assertIn("Video özeti",str(self.engine.chat.call_args.args[0]))
            self.assertEqual(request.call_count,1)
            self.s.reset()
            self.assertFalse(self.s.video_cache)

    def test_conversation_never_executes(self):
        self.s.names=Mock(side_effect=AssertionError("proje tarandı"))
        self.s.use=Mock(side_effect=AssertionError("araç çağrıldı"))
        for mode in ("coder","assistant"):
            for q in ("kodlama bilgin nasıl","Python yazabiliyor musun?","Programlamada ne kadar iyisin?"):
                self.engine.chat.side_effect=[lookup("hesap"),{"content":"Python'da yardımcı olabilirim."}]
                self.s.work(q,mode,"")
                self.assertEqual(self.s.messages[-1]["kind"],"assistant")
                self.assertIn("Kod yazabilir" if mode=="coder" else "Python'da yardımcı",self.s.messages[-1]["text"])
                self.assertFalse(self.engine.chat.call_args.args[1])
        self.s.names.assert_not_called()
        self.s.use.assert_not_called()

    def test_empty_after_test(self):
        def call(fn):
            return {"tool_calls":[{"id":fn,"function":{"name":fn,"arguments":{"path":"test_ornek.py"}}}]}
        for code,expected in (("print(5)","doğrulanamadı"),("assert 2+3==5","Test geçti")):
            self.s.reset()
            (self.project/"test_ornek.py").write_text(code,"utf8")
            self.engine.chat.side_effect=[call("read_file"),call("run_python"),{"content":""}]
            self.assertIn(expected,self.ask("test_ornek.py çalıştır"))

    def test_real_receipt(self):
        self.decide("Masaüstündeki ekran görüntüsü 2026-11-29 telefonuma gönder","desktop",True)
        uid=self.s.device()
        self.assertTrue(esitle.pending(uid))
        self.assertIn("bekleniyor",self.ask("Ulaştı mı?"))
        entry=next(i for i in esitle.handle(uid,"manifest",{})["items"] if i.get("ticket"))
        for wrong in (dict(hash="0"*64),dict(size=100),dict(name="a.png"),dict(ticket="b")):
            with self.assertRaises(ValueError):esitle.handle(uid,"receipt",{**entry,**wrong})
        with self.assertRaises(ValueError):esitle.handle("b"*40,"receipt",entry)
        self.assertTrue(esitle.pending(uid))
        for _ in range(2):self.assertTrue(esitle.handle(uid,"receipt",entry)["ok"])
        self.assertFalse(esitle.pending(uid))
        self.assertTrue(all("Teslim edildi" in m["text"] for m in self.s.summary()["messages"] if m.get("delivery")))
        self.assertIn("Teslim edildi",self.ask("Telefonuma ulaştı mı?"))
