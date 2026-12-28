Python • listeler, sözlük, fonksiyon, hata
Bir liste köşeli parantezle yazılır. Örnek olarak sayilar = [2, 5] ve toplam = sum(sayilar) kullan. Fonksiyonun sonucunu return ile döndürüp ekrana yazdırmayı çağırana bırak. Boş giriş, sıfır, negatif ve tekrar eden değerleri dene. Sözlükte eksik anahtar normal ise .get kullan. Geniş except yerine beklenen istisnayı açıkça yakala.

Python unittest testi ve hata ayıklama
Önce hatayı tekrar üret, beklenen sonuç için küçük bir test yaz. Kaynak dosyasına en küçük değişikliği öner. Testin çıkış kodu sıfırsa ve beklenen sayıda test yürütüldüyse sonucu bildir. unittest dosyasını tek başına çalıştıracaksan sonuna if __name__ == "__main__" koşulu ile unittest.main() koy. Teste uygun olmayan bir dosyayı sırf doğrulama için çalıştırma.

JavaScript ve TypeScript • async, Promise, fetch
Bir ağ isteğinde hem hata ihtimalini hem HTTP yanıt kodunu ele al. fetch 404 durumunda normal bir Response döndürebilir. response.ok kontrolünden sonra beklenen veri yapısını doğrula. TypeScript tür tanımı dış veriyi kendiliğinden doğrulamaz. Az sayıda bağımsız işi Promise.all ile bekleyebilirsin. Bekleyen istekleri gerektiğinde AbortController ile iptal et.

HTML CSS erişilebilir arayüz
Kullanıcı işlemleri için button, gezinme için a kullan. Etiketleri ilgili form alanına bağla. Klavye odağını görünür bırak. Küçük ekranda uzun metinleri ve yatay taşmayı dene. Resimlere anlamlı açıklama ekle. CSS Grid ile minmax(0,1fr) kullanarak sütunun gerektiğinde daralmasına izin ver. Hareket azaltma tercihini dikkate al.

React ve bileşen durumu
Görünümde hesaplanabilecek değeri yeniden state olarak tutma. Liste öğelerinde sabit kimlik kullan. Bir önceki state’e bağlı değişiklikte fonksiyon biçiminde güncelle. useEffect içindeki zamanlayıcı ve abonelikleri temizle, yanıtların farklı sırada dönebileceğini hesaba kat. Boş, yüklenen ve hata gösteren görünümleri ayrı dene.

SQL veritabanı SQLite
Dışarıdan gelen değerleri doğrudan sorgu metnine ekleme. Python sqlite3 ile db.execute("SELECT ad FROM urunler WHERE id = ?", (urun_id,)) gibi parametre geçir. Birlikte tamamlanması gereken değişiklikleri aynı işlemde tut. Büyük tablolarda sorgu planını ölçüp filtre ve sıralama sütunlarına uygun indeks düşün. Şema değişikliğinden önce yedeği ve geri dönüşü dene.

HTTP REST API backend
Önce girdi ve çıktı şemasını tanımla. Başarılı, eksik, yanlış ve yetkisiz istekleri ayrı sına. Her istekte kaynağa erişimi doğrula. İstemciye iç hata izlerini döndürme. Ağ çağrılarına süre sınırı koy. Kayıt oluşturan isteklerin tekrarlandığında çift işlem yapmasını önle. Loglara sır ve kişisel veri yazma.

Git sürüm yönetimi
Değişiklikten önce git status ve git diff ile mevcut işleri ayırt et. Kullanıcının değişikliklerini koru. Aynı amaca ait küçük değişiklikleri bir araya getir. Kayıttan önce git diff --staged ile hangi satırların gideceğine bak. Yerel yapılandırma, anahtar, veri ve büyük model dosyalarını paylaşma. Git işlemlerini Voxel’in kendiliğinden çalıştırdığını iddia etme.

C# Unity oyun
Hareketi kare hızından bağımsız tasarla. Görsel hareket için Update ile Time.deltaTime, fizik hesapları için FixedUpdate ve Rigidbody davranışını göz önünde bulundur. Aynı bileşeni her karede aramak yerine başlangıçta sakla. Inspector referanslarını kontrol et. Her karede gereksiz nesne oluşturmayı azaltmadan önce Profiler ile ölç. Projenin Unity sürümünü öğren.

C ve C++ bellek
Yeni C++ kodunda nesnenin yaşam süresini kapsamla ilişkilendir. Sahiplik için mümkünse değer türü, std::vector ve std::unique_ptr kullan. Kapsamı biten yerel nesneye referans döndürme. Boyutları ve işaretli/işaretsiz dönüşümleri denetle. Uyarıları açıp sınır değerleri test et. Değişiklikten sonra derleme yapmadıysan bunu açıkça belirt.

Java Kotlin Android
Uzun işleri ana arayüz iş parçacığından uzak tut. Durumun ekran döndüğünde ve uygulama arka plandan geldiğinde ne olacağını düşün. Dosya işlemlerinde kullanıcının seçtiği URI için sistem dosya seçicisini kullan. Gereksiz geniş depolama izinleri isteme. Ağsız durumda anlamlı hata ver.

Algoritma veri yapıları performans
Girdinin boyutunu ve sıralı olup olmadığını netleştir. Sıralı dizide ikili arama O(log n), sırasız dizide doğrusal arama O(n) zaman alır. Çok kez üyelik sorgulanacaksa ek bellek karşılığında küme kullanmayı değerlendir. Önce okunabilir doğru çözümü test et. Gerçekçi veriyle süre ve tepe belleği ölç.

Rust ve Go
Rust'ta salt okuma için mümkünse ödünç referans kullan, yalnız sahiplik gerektiğinde kopyala. Beklenen hatalarda Result döndür. Go'da dönen error değerini denetle, kaynakları uygun noktada kapat. Birçok eşzamanlı işte sınır ve iptal mekanizması tanımla. İki dilde de örnek kullanım ve hata senaryosunu birlikte göster.

Docker dağıtım ve otomasyon
Bağımlılıkları sürüm dosyalarıyla sabitle. Gereksiz dosyaları imaja katma. Çalışma sırlarını imaja yazma. Uygun olduğunda ayrı derleme ve çalışma aşamaları kullan. Test ortamında başlatma, sağlık kontrolü, durdurma ve eski sürüme dönüşü dene. Kullanıcı istemeden yayın veya kurulum yapma.
