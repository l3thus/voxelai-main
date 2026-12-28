# Voxel

Windows için yerel yapay zekâ asistanı. Masaüstü uygulaması ve tarayıcı arayüzü `app/` altında bulunur. [Android istemcisi ve APK sürümleri](https://github.com/l3thus/voxelai) ayrı depodadır.

## Windows üzerinde çalıştırma

1. Python ortamında `python -m pip install -r requirements.txt` komutunu çalıştırın.
2. llama.cpp sunucusunu ve ilgili DLL dosyalarını `motor/` içine yerleştirin. Beklenen dosya `motor/llama-server.exe`.
3. GGUF modellerini `model/` içine koyun. Model seçimi için [app/surum.py](app/surum.py) ve [app/motor.py](app/motor.py) dosyalarına bakın.
4. `VOXEL.cmd` ile başlatın. Yerel araçların izinleri ve telefon eşleştirmesi için [ilk adımları](KURULUM.txt) okuyun.

## Kaynaklar

- `testler/` Python ve JavaScript testlerini içerir.
- `Atolye/` kod düzenleme denemeleri için örnek projedir.
- `Egitim9B/` ve `Astra63/` eğitim ve değerlendirme betiklerini içerir. Eğitim verileri, model ağırlıkları ve yerel çıktılar ayrı tutulur.

## Coder ile hata düzeltme

Örnek istek — “Önce test_sepet.py dosyasını çalıştır. sepet.py içindeki hatayı düzelt. test_sepet.py ve test_stok.py dosyalarını tekrar çalıştır. Testleri değiştirme.”

Voxel, Python hata izindeki test satırını bulur. Başarısız `assert` tek bir yerel tanıma bağlanabiliyorsa ilgili dosyayı ve satırı incelemeyi önerir. Bu ipucu dosyaya yazma izni vermez. Proje hafızası açıksa düzeltme ipucunu görev doğrulandıktan sonra saklar. Aynı test dosyasının farklı satırlarındaki hatalar ayrı değerlendirilir.

Görev döngüsünü sınamak için Windows üzerinde `python -X utf8 -B -m unittest testler.test_gorev` çalıştırın. [Altı örnek senaryo](testler/gorevler.json) boş test, çağrılmayan fonksiyon, yanlış dosya ve çoklu test sonuçlarını kapsar. Bu testlerde model yanıtları sabittir ve Python dosyaları geçici projelerde çalışır. Gerçek model için ayrı bir [9B denemesi](testler/ajan_gercek.py) bulunur.
