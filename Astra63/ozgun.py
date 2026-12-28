import random,json,math,collections,itertools as it
from pathlib import Path
R=random.Random(907)
def add(cat,q,a):
    assert q not in seen,q
    seen.add(q)
    out.append(dict(cat='Astra/'+cat,src='Astra63',id=str(len(out)),profile='',messages=[{'role':'user','content':q},{'role':'assistant','content':str(a)}]))
seen=set();out=[]
def mix(*args):
    items=list(it.product(*args));R.shuffle(items);return items
def data(s):return [t.split('|') for t in s.strip().splitlines()]
spec=data("""
x > 0|pozitif
x < 0|negatif
x % 2 == 0|çift
x % 2 != 0|tek
x >= 7|en az 7 olan
x > -5 && x < 5|−5 ile 5 arasındaki (sınırlar hariç)
x % 3 == 0|3 ile tam bölünen
x != 0|sıfır dışındaki
x < 10|10'dan küçük
x % 5 != 0|5'in katı olmayan
""")
mapping=data("""
x*x|karesini al
2*x-3|iki katından üç çıkar
x+4|dört ekle
x*3|üçle çarp
-x|işaretini ters çevir
x%3|3 ile bölümden kalanı al
x/2|ikiye böl, kesri sıfıra doğru at
x*x*x|küpünü al
""")
last=data("""
Sum()|sum()|toplamı
Distinct().Count()|distinct().size|farklı sonuç sayısını
Take(3).Sum()|take(3).sum()|ilk üç sonucun toplamını (azsa tümünü)
Skip(2).Sum()|drop(2).sum()|ilk iki sonucu atınca kalanların toplamını
OrderBy(x => x).Take(2).Sum()|sorted().take(2).sum()|en küçük iki sonucun toplamını (azsa tümünü)
Count(x => x >= 2)|count { x -> x >= 2 }|en az 2 olan sonuçların sayısını
DefaultIfEmpty(0).Max()|maxOrNull() ?: 0|en büyük sonucu (boşsa 0)
Reverse().Take(2).Sum()|takeLast(2).sum()|son iki sonucun toplamını (azsa tümünü)
""")
cs=['using System;','using System.Linq;','public static class QA { public static void Main() {']
for i,((cond,filtertr),(expr,action),(tail,kt,op)) in enumerate(mix(spec,mapping,last)):
    x=R.sample(range(-14,21),9)+[0,0]
    m=[z for z in x if eval(cond.replace('&&','and'),{'x':z})]
    def apply(z):
        if expr=='x%3':return z-int(z/3)*3
        return int(eval(expr,{'x':z}))
    z=list(map(apply,m))
    expect=[sum(z),len(set(z)),sum(z[:3]),sum(z[2:]),sum(sorted(z)[:2]),sum(t>=2 for t in z),max(z,default=0),sum(z[-2:])][[t[0] for t in last].index(tail)]
    arg=', '.join(map(str,x))
    kind=i%4
    if kind<2:
        code=f'new[] {{ {arg} }}.Where(x => {cond}).Select(x => {expr}).{tail}'
        cs.append(f'if (({code}) != {expect}) throw new Exception("{i}");')
        lang='C#';cat='CSharp'
    else:
        code=f'listOf({arg}).filter {{ x -> {cond} }}.map {{ x -> {expr} }}.{kt}'
        lang='Kotlin';cat='Kotlin'
    if kind%2:
        q=f'{lang} ile tam sayı koleksiyonunda {filtertr} değerleri seç. Her biri için {action}. Ardından {op} hesaplayan tek ifade yaz. Girdi adı xs.'
        if kind==1:q+=' LINQ kullan. System.Linq içe aktarıldı.'
        else:q+=' xs türü List<Int>.'
        a='xs.'+code.split('.',1)[1]
    else:
        q=f'{lang} ifadesi hangi tam sayıyı verir?\n{code}'
        if i%3==0:q+=' Yalnız sayı.';a=str(expect)
        else:q+=' Dönüşmüş listeyle doğrula.';a=f'Dönüşen değerler {z}. Sonuç {expect}.'
    add(cat,q,a)
cs.append('Console.WriteLine("OK"); } }')
p=Path(__file__).resolve().parent
(p/'kontrol.cs').write_text('\n'.join(cs),'utf8')
# Türkçe uygulamalı sayı problemleri. Her senaryoda iki işlem ve ölçü birimi denetlenir.
cases=data("""
görüntü arşivi|görsel|klasör
çizim projesi|katman|sahne
test altyapısı|test|paket
mobil derleme|kaynak dosyası|modül
oyun dünyası|nesne|bölge
Unity projesi|bileşen|oyun nesnesi
Unreal projesi|aktör|seviye
video düzenleyici|kare|klip
eğitim seti|örnek|bölüm
ses arşivi|kayıt|albüm
dosya eşitleme|blok|dosya
görev kuyruğu|iş|parti
grafik arayüz|öğe|sayfa
hata günlüğü|satır|oturum
""")
def clock(m):return f'{m//60%24:02}:{m%60:02}'
for i,((context,unit,container),src,op) in enumerate(mix(cases,range(6),range(9))):
    x,y,z=R.randint(6,37),R.randint(5,19),R.randint(2,7)
    n=x*y
    if src==0:b=f'{x} ayrı {container} var. Her birinde {y} {unit} bulunuyor.';v=f'{x} × {y}'
    elif src==1:b=f'İki grupta sırasıyla {n-x} ve {x} {unit} var.';v=f'{n-x} + {x}'
    elif src==2:b=f'{n+z} {unit} içinden {z} tanesi elendi.';v=f'{n+z} − {z}'
    elif src==3:b=f'{n*z} {unit} eşit olarak {z} gruba ayrıldı. Tek grup üzerinde çalışıyoruz.';v=f'{n*z} / {z}'
    elif src==4:b=f'{n//2} {unit} vardı. Bir o kadar daha eklendi.';n=n//2*2;v=f'{n//2} × 2'
    else:b=f'Her {container} için {y+2} {unit} ayrıldı. Her birinde 2 tanesi kullanılmıyor. Toplam {x} {container} için yalnız kullanılanları say.';v=f'{x} × ({y+2} − 2)'
    prefix=f'{context.capitalize()} hesabı. {b} '
    due=R.randint(6*60,23*60+59)
    per=R.choice([3,6,9,13,16,24])
    chunks=math.ceil(n/per)
    question,result,calc=[
        (f'Bir seferde en çok {per} {unit} işleniyor. En az kaç tur gerekir?',chunks,f'{n} / {per} yukarı yuvarlanır.'),
        (f'Tam {per} öğelik gruplar oluşturunca dışarıda kaç {unit} kalır?',n%per,f'{n} mod {per} = {n%per}.'),
        (f'Her {unit} için {per} KiB alan gerekirse kaç bayt tutulur?',n*per*1024,f'{n} × {per} × 1024 bayt.'),
        (f'Dakikada {per} {unit} işleyen sistem {clock(due)} itibarıyla başlıyor. Tam dakikaya yukarı yuvarlayarak bitişi SS:DD biçiminde ver.',clock(due+chunks),f'Gerekli süre {chunks} dakika.'),
        (f'Sıfır tabanlı numaralandırmada son {unit} hangi indiste?',n-1,f'İlk indis 0 olduğu için {n} − 1.'),
        (f'{z} tanesi bozuk. Kalan {unit} sayısı kaç?',n-z,f'{n} − {z}.'),
        (f'Her birini {per} saniyede sırayla işlemek kaç tam dakika ve artan saniye sürer? dakika:saniye biçiminde ver.',f'{n*per//60}:{n*per%60:02}',f'{n} × {per} = {n*per} saniye.'),
        (f'{per} tanesi baştan ayrılacak. Sonra kalanlar iki katına çıkacak. Son sayı?',(n-per)*2,f'({n} − {per}) × 2.'),
        (f'{per} tanesi işlendi. Kaç {unit} daha işlenirse tamamı biter?',n-per,f'{n} − {per}.')][op]
    if i%3==0:question+=' Yalnız sonucu ver.';answer=str(result)
    else:answer=f'{v} = {n}. {calc} Sonuç {result}.'
    add('hesap',prefix+question,answer)
# Elle yazılmış, sürüm duyarlı kısa senaryolar
for row in data("""
Unity|Unity'de sahneyi birkaç kez açınca aynı buton dinleyicisi iki kere tetikleniyor. Nereden başlarım?|Inspector bağlantılarını ve kodla eklenen dinleyicileri karşılaştır. OnEnable içinde AddListener kullanıyorsan OnDisable içinde aynı yöntemle RemoveListener çağır. Bir lambda kullanıyorsan sonradan kaldırabilmek için aynı temsilci örneğini sakla.
Unity|Unity 6'da fizik kullanan karakterin yatay hızını değiştirirken düşey hızını koru. Rigidbody adı rb.|var v = rb.linearVelocity;\\nrb.linearVelocity = new Vector3(inputX * speed, v.y, inputZ * speed);
Unity|Unity'de hem Update hem FixedUpdate kullanıyorum. Tek karelik zıplama komutu bazen kayboluyor.|Tuşun basıldığı olayı Update içinde yakalayıp bekleyen istek olarak sakla. FixedUpdate uygun fizik adımında isteği bir kez tüketip temizlesin. Basılı tutma ve tek basış davranışlarını ayrı test et.
Unity|Bir düşman havuzdan geri gelince eski hedefiyle hareket ediyor. Neyi sıfırlamalıyım?|Havuza dönüşte hedefi, bekleyen görevleri ve olay aboneliklerini temizle. Yeniden kullanımda konum, hız, can, animasyon ve bekleme sayaçlarını başlangıç değerlerine getir. Aynı nesneyi art arda iki kez etkinleştirerek doğrula.
Unity|Transform ile saniyede 4 birim dünya X yönünde hareket ettiren Update satırını yaz.|transform.position += Vector3.right * (4f * Time.deltaTime);
Unity|Unity Editor'de açılan sahne oyuncu derlemesinde yüklenmiyor. Hangi kontroller gerekir?|Derleme profilindeki sahne listesini, dosya adının büyük küçük harflerini ve yükleme yolunu kontrol et. Editöre özel API kullanan kodu oyuncu kodundan ayır. Hedef cihazın günlüğündeki ilk yükleme hatasını incele.
Unreal|UE5 karakterinde tekrarlayan zamanlayıcıyı EndPlay sırasında nasıl durdururum?|FTimerHandle değerini aktör üyesi olarak sakla. EndPlay içinde GetWorldTimerManager().ClearTimer(Handle) çağır ve Super::EndPlay(EndPlayReason) çağrısını koru. TimerManager.h başlığını ekle.
Unreal|UE5 C++ için saniyede iki kez çalışan tekrarlı zamanlayıcının kurulum satırı nedir? Sınıf AProbe, metot Sample, üye SampleTimer.|GetWorldTimerManager().SetTimer(SampleTimer, this, &AProbe::Sample, 0.5f, true);
Unreal|Unreal'da tek oyuncuda çalışan hasar çok oyuncuda tutarsız. Canı nerede değiştirmeliyim?|Hasarı sunucuda doğrula ve can değerini yetkili tarafta değiştir. Canı istemcilere çoğalt. Arayüz yenilemesini çoğaltma bildirimiyle yap. Biri uzak istemci olacak şekilde iki oyuncuyla test et.
Unreal|Bir aktörün her kare çalışmasına gerek kalmadı. C++ kurucusunda Tick'i kapat.|PrimaryActorTick.bCanEverTick = false;
Unreal|UE5 modülünde bir bağımlılığı Public mi Private mı eklemeliyim?|Modülün dışarı açtığı başlıklarda bağımlı türleri kullanıyorsan public bağımlılık gerekebilir. Kullanım yalnızca uygulama dosyalarındaysa PrivateDependencyModuleNames tercih et. Başka modülden başlıkları dahil edip derleyerek kontrol et.
Unreal|UObject referansını sakladığım aktör yok edildiğinde eski işaretçiye erişmemek için ne yaparım?|Nesneye sahip olmuyorsan TWeakObjectPtr kullan ve erişmeden hemen önce Get() sonucunu doğrula. Aktör yok edilirken bağlı zamanlayıcıları ve abonelikleri de temizle.
Android|Android Studio'da Gradle derlemesi hata veriyor. Logun sonundaki BUILD FAILED yeterli mi?|Hayır. Başarısız Gradle görevini ve ilgili ilk neden satırını bul. Derleme türünü, Gradle Wrapper sürümünü ve Gradle JDK seçimini kaydet. Sorunun bağımlılık çözümü mü yoksa derleyici hatası mı olduğunu ayır.
Android|Compose içinde durum döndürüldüğünde siliniyor. Basit bir metni nasıl tutarım?|var metin by rememberSaveable { mutableStateOf("") }\\n\\nBu yöntem kaydedilebilir küçük arayüz durumu içindir. Kalıcı kayıt için ayrıca depolama gerekir.
Android|Compose ekranında StateFlow değerini yaşam döngüsüne duyarlı izle. StateFlow adı uiState.|val state by viewModel.uiState.collectAsStateWithLifecycle()\\n\\nandroidx.lifecycle.compose.collectAsStateWithLifecycle içe aktarımını ve lifecycle-runtime-compose bağımlılığını kontrol et.
Android|Kotlin coroutine içinde CancellationException yakaladım. Genel hata olarak yutabilir miyim?|İptalin üst kapsama ulaşması için CancellationException yeniden fırlatılmalı. Kaynak temizliğini finally içinde yap, beklenen veri veya ağ hatalarını ayrıca ele al.
Android|Telefon ekranı döndüğünde aynı API çağrısı tekrar başlıyor. Compose ekranında nerede hata aramalıyım?|Çağrının doğrudan composable gövdesinde olup olmadığını incele. Ekran verisini ViewModel içinde tut, aynı isteği tekilleştir ve yeniden oluşturma sırasında aynı ViewModel kapsamının kullanıldığını doğrula.
CSharp|Bir C# async metotta UI neden donar? .Result satırım var.|UI iş parçacığı sonucu beklerken devam kodu da aynı iş parçacığına dönmeyi bekliyor olabilir. Çağrı zincirini async yapıp sonucu await ile bekle. Uzun CPU işini arayüz iş parçacığından ayır.
CSharp|C# sözlükte anahtar yoksa 0 döndür. Sözlük sayilar ve anahtar ad.|return sayilar.TryGetValue(ad, out var deger) ? deger : 0;
CSharp|LINQ sorgum kaynağı değiştirdikten sonra farklı sonuç veriyor. Aynı anlık sonucu nasıl saklarım?|Sorguyu istediğin anda ToList() veya ToArray() ile değerlendir. Bu, koleksiyonun anlık kopyasını alır. İçerideki değişebilir nesneler aynı referanslar olabilir.
CSharp|C# ile iki dosya adını kültürden bağımsız ve harf büyüklüğünü önemsemeden karşılaştıran ifade.|string.Equals(a, b, StringComparison.OrdinalIgnoreCase)
"""):
    add(row[0],row[1],row[2].replace('\\n','\n'))
(p/'ozgun.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in out),'utf8')
print(len(out))

