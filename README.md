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

## 9B düzeltme ölçümü

- `python -X utf8 -B testler/onarim_9b.py` mevcut Coder adaptörünü CPU üzerinde çalıştırır. Aynı 12 soruda önce yalnızca tanımın konumunu, ardından kısa işlev gövdesini de verir. Model dört aday arasından bir ifade seçer.
- `python -X utf8 -B testler/onarim_9b.py --free` normal bellek profilinde üç yeni soru sorar. Şık vermez. Üretilen satırı çalıştırmadan beklenen Python sözdizimi ağacıyla karşılaştırır. Farklı yazılmış eşdeğer çözümler bu ölçümde puan alamayabilir.

Qwen3.5-9B Q4_K_M ve LoRA 500 ile tek turda konum bilgisiyle 7/12, işlev gövdesi eklendiğinde 9/12, şıksız sorularda 3/3 sonuç alındı. Bunlar düşünme kapalıyken tek adımlı sentetik sorulardır. Uçtan uca proje başarısını ölçmez. Ölçüm model ağırlıklarını değiştirmez.

Coder, testteki doğrudan çağrının kısa işlev gövdesini hata bağlamına ekleyebilir. Yorum veya boş satır değişikliği aynı testin ipucunu geçersiz kılmaz. Hem proje hafızası hem eğitim kaydı açıkken, aynı hata ve kaynak için doğrulanmış tek satırlık bir düzeltme önerilebilir. Hariç tutulan kayıtlar kullanılmaz. Voxel öneriyi doğrulamak için testi yeniden çalıştırır.

Başlangıçta NVIDIA kartlarının her birinde 1024 MiB'den az boş bellek varsa Voxel önce 12.288 token bağlam ve görsel destekle CPU profilini dener. Bellek bilgisi alınamazsa önceki otomatik seçim korunur. CPU modunda yanıtlar daha uzun sürebilir.

### İki modüllü onarım deneyi

`python -X utf8 -B testler/zincir_9b.py all --baseline` önceki hata bağlamıyla, `python -X utf8 -B testler/zincir_9b.py all` aritmetik önerileriyle çalışır. `all` yerine `dev` veya `holdout` seçilebilir.

Her projede iki dosyada birer yanlış aritmetik işleç vardır. Deney betiği araç sırasını yönetir. Gerçek 9B her adımda bir dönüş ifadesi üretir. Betik yalnızca tek işleç değişikliğini kabul eder. Voxel değişikliği geçici projeye uygular ve aynı Python testini tekrar çalıştırır. İki düzenleme sonunda görünen iki girdiye ek olarak modelden saklanan üç girdi de geçmelidir.

Tanı modülü en az iki ayrı girdiyi karşılaştırır. Sınırlı tamsayı ifadelerinde tek bir uygun düzeltme bulursa modele ipucu verir. Öneri oluştururken proje kodu çalıştırılmaz. Son doğrulama gerçek testle yapılır.

[Kayıtlı ölçümde](testler/zincir_sonuclari.json) aynı 9B ve LoRA 500 ile geliştirme grubunda 0/4 → 4/4, ayrılmış grupta 0/4 → 4/4 görev tamamlandı. Bu deney, aritmetik onarımda model ve tanı aracının birlikte başarısını ölçer. Araç seçimini, serbest proje geliştirmeyi veya modelin genel zekâsını ölçmez.
