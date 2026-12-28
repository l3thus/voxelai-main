from pathlib import Path
import json,zipfile,hashlib,gzip,collections,re,struct,shutil
A=Path(__file__).resolve().parent
d=A/'Astra_6_3'
idx=(d/'index.json').read_bytes()
digest=hashlib.sha256((d/'token.bin.gz').read_bytes()+idx).hexdigest()
index=json.loads(idx)
tot=collections.Counter(r[3] for r in index)
assert tot=={'train':100000,'probe':45,'valid':470,'ground':200}
counts=collections.Counter(r[4] for r in index if r[3]=='train')
cats=collections.Counter(r[0] for r in index if r[3]=='train')
def group(x):
    if x.startswith(('TR/','EN/','Kanıt/')):return 'Kaynağa dayalı yanıt ve eksik bilgi'
    if x.startswith(('mantık/','matematik','gsm8k','ileri-matematik','Astra/hesap')):return 'Matematik ve mantık'
    if x.startswith('araç/'):return 'Voxel araçları'
    if x in ('talimat','Türkçe','genel-bilgi'):return 'Türkçe, talimat ve genel bilgi'
    return 'Yazılım ve oyun geliştirme'
g=collections.Counter(group(r[0]) for r in index if r[3]=='train')
print(g)
readme="""# Astra 6.3 · 100K
## Başlangıç
1. Astra_6_3.ipynb dosyasını Colab’a yükle. ZIP içinden de çıkarabilirsin. Veri için özgün Astra_6_3.zip paketini koru.
2. Temiz A100 40 GB çalışma zamanı seç. GPU en az 32 GiB boş bellek, disk en az 28 GiB boş alan gerektirir.
3. İlk hücrede KAYNAK ayarını seç. TARAYICI seçeneğinde hücreyi çalıştırınca bilgisayarındaki Astra_6_3.zip dosyasını göster. DRIVE seçeneğinde önce ZIP’i Google Drive ana dizinine bu adla kendin yükle. YEREL seçeneği /content/Astra_6_3.zip yolunu kullanır.
4. Uzun koşuda DRIVE_KAYDI seçeneğini etkinleştirmeni öneririm. Colab isterse kendi Drive erişimini onayla. Kapalı durumda ara kayıtlar geçici diskte kalır. Makine silinir veya zaman aşımına uğrarsa bunlar kaybolabilir.
5. DENEME seçeneği ayrı bir klasörde 128 örnekle bağlantı ve bellek kontrolü yapar. Tam eğitim için DENEME kapalı olmalı. İlk defa başlarken DEVAM kapalı kalsın.
6. Tümünü çalıştır. Paket kurulumu yeniden başlatma isterse çalışma zamanını yeniden başlatıp ilk hücreden ilerle. Eğitim ilk 10 güncellemeden sonra tahmini kalan süreyi verir. Tam koşu birden fazla oturum sürebilir. 6.250 güncelleme, tek tur ve 58.504.299 giriş ve hedef tokenı içerir. Araç çıktıları, kullanıcı iletileri ve istemler kayıp dışında. Hedef sayısı 17.706.511 token.
7. Durdurmak için hücreyi kes. Son tamamlanan son.safetensors kaydından devam edebilirsin. İlk kayıt 10. adımda, devamında 64. adımda, her 100 adımda ve ara değerlendirmelerde alınır. DEVAM için aynı dosyaları, aynı DENEME seçimini ve kayıt konumunu kullan. Drive kaydını seçtiysen yeni oturumda yine seç ve DEVAM kutusunu işaretle. Eğitim kayıtları model ve optimizer durumunu içerir. En iyi ek ayrıca saklanır. Kalıcı kayıt yoksa oturumu silmeden önce ilgili klasörün tamamını indir. Kesintiye uğramış bir adım son kayıttan tekrar edilir.
8. Son hücre, en düşük ara doğrulama kaybını veren eğitilmiş LoRA ekini ve karşılaştırma raporunu ZIP olarak indirir. Bu ZIP yaklaşık 9 milyar parametreli ana modeli içermez. GPU kotası tüketilir. Çıktıyı ve gerekli ara kayıtları sakladıktan sonra çalışma zamanı bağlantısını kesip çalışma zamanını sil.

## Kapsam
Astra 6.3 bu deney paketinin adıdır. Başlangıç noktası resmî Qwen3.5-9B. Önceki eklerin ağırlıkları kullanılmaz. Daha önceki 3.000 Türkçe örnek karışımda yer alır. Yeni LoRA r=8, alpha=16, 160 tensör ve yaklaşık 5,90 milyon eğitilebilir parametre kullanır. Tam modelin kapasitesinde veya güvenilirliğinde artış garanti edilmez. Colab’da 9B eğitimi burada çalıştırılmadı.
 
Küçük örneklemden en iyi ara kaydı seçmek için 470 doğrulamadan sabit 96 tanesi kullanılır. Tamamlanınca 470 örnekle kayıp hesaplanır. 45 bağımsız kontrol ilk yanıtları ve kaybı karşılaştırır. Araç çağrıları temsilidir. İlgili aracın doğru seçilmesi gerçek bir dosyanın değiştirildiğini kanıtlamaz. 200 ek soru Türkçe ve İngilizcede kaynakta yanıtın olduğu ve olmadığı durumlara eşit bölünür. ground_before ve ground_after alanlarında her grup için n, exact ve abstained değerleri var. Cevapsızlarda doğru çekimserlik artmalı, cevaplılarda tam eşleşme düşmemeli. Bu ölçüm serbest sohbetlerde tüm uydurmaları yakalayamaz. Otomatik puanlama eş anlamlı karşılıkları kaçırabilir. Nihai karar için yerel GGUF ve Voxel araç testlerini de kullan.

## Veriler
ornekler.jsonl.gz okunabilir sıkıştırılmış JSONL. Her satırdaki cat, src, id ve split alanları konu, kaynak, yerel kayıt numarası ve kullanım amacını belirtir. Bazı kimlikler kaynak satır numarası yerine dönüştürme kimliğidir. token.bin.gz aynı sırada önceden ayrıştırılmış girişler içerir. Her satır little-endian uint16 uzunluk, ardından int32 dizisidir. Negatifler -token_id-1 biçiminde maskeli. index.json satır sırası, uzunluklar ve bölümleri belirtir. sablon.json Voxel'in araç şemalarını ve sistem metinlerini içerir. Dış veri kümelerinden gelen kodlar yalnız metindir ve çalıştırılmaz.

Veri kümesi kartları ve lisanslar Kaynaklar klasöründe. Kayıtlar seçildi, biçimlendirildi ve kullanıcı istemi bazında tekilleştirildi. Benzer konular ve çözüm kalıpları tekrar edebilir. SQuAD v2 Türkçe kaynağı makine çevirisi ve bazı karışık dilli parçalar içerir. SQuAD yanıtlı satırlarda yanıtın metinde geçtiği kontrol edildi. HotpotQA bağlamları destekleyici cümleler ve bir ek parçayla oluşturuldu. Filtreler veri kalitesi garantisi vermez. Kaynak kitlesel olarak elle incelenmedi. Kendi özel dosyaların ve gerçek sohbetlerin eğitim verisine alınmadı.

NVIDIA OpenCodeInstruct içinden yayımlanan test durumları başarılı olan Python örnekleri seçildi ve Python sözdizimi kontrol edildi. Dış C#, Kotlin, Unity veya Unreal örneklerinin tümünü yerelde derlemedik. Unreal bölümü ağırlıklı olarak başlık ve modül bilgisi ile seçili Türkçe örnekleri içerir. UE editörü, Android Studio veya Unity projesi içinde uygulamalı eğitim yapılmaz. Uzun bağlamın tamamı bu çalışmada eğitilmez. Eğitim kaydı başına üst sınır 2.048 tokendır.
"""
(d/'BASLA.md').write_text(readme,'utf8')
src=json.loads((d/'Kaynaklar/kaynaklar.json').read_text('utf8'))
text=['# Eğitim karışımı','', '| Alan | Eğitim |','|---|---:|']+[f'| {n} | {v:,} |'.replace(',','.') for n,v in g.most_common()]
text+=['','## Kaynaklar ve atıflar','', 'İndirme sayıları seçim sırasında Hugging Face API verisidir. Kaynaklar konu, kullanılabilirlik, lisans etiketi ve kalite sinyallerine göre seçildi. Sıralama tüm Hub için mutlak bir liste değildir. Kaynak metinler özgün lisansları altında kalır. Özellikle CC BY-SA içeriklerinin yeniden paylaşım koşullarını koru. Unity açıklamaları CC BY 4.0, kod bölümü MIT. SmolTalk için smol-constraints bölümü kullanıldı.','', '| Kaynak ve sabit sürüm | Eğitim | Hub indirme | Lisans |','|---|---:|---:|---|']
for k,n in counts.most_common():
    if k in src:
        m=src[k];lic=m['license'];lic=', '.join(lic) if isinstance(lic,list) else lic
        text.append(f"| [{m['id']}]({m['url']}) | {n} | {m['downloads']} | {lic} |")
    else:text.append(f'| {k} · yerel üretim | {n} | — | — |')
text+=['','## Ayrıntı','', '| Bölüm | Eğitim |','|---|---:|']+[f'| {k} | {n} |' for k,n in cats.most_common()]
(d/'VERI.md').write_text('\n'.join(text),'utf8')
nb=dict(nbformat=4,nbformat_minor=5,metadata={'accelerator':'GPU','colab':{'name':'Astra_6_3.ipynb'},'kernelspec':{'name':'python3','display_name':'Python 3'}},cells=[])
def cell(kind,s):
    c=dict(id=f"astra63-{len(nb['cells'])}",cell_type=kind,metadata={},source=s.strip().splitlines(True))
    if kind=='code':
        compile(s.strip(),c['id'],'exec')
        c.update(execution_count=None,outputs=[])
    nb['cells'].append(c)
cell('markdown',readme.split('## Kapsam')[0]+'\n'+ '\n'.join(text[:10]))
for part in (A/'egitim.py').read_text('utf8').replace('BUNDLE_DIGEST',digest).split('# %% ')[1:]:
    title,s=part.split('\n',1);cell('markdown','## '+title);cell('code',s)
cell('markdown',readme.split('## Kapsam')[-1])
(d/'Astra_6_3.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1),'utf8')
dest=A/'Astra_6_3.zip'
with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for p in sorted(d.rglob('*')):
        if p.is_file():z.write(p,p.relative_to(d).as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix=='.gz' else zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(dest) as z:
    assert z.testzip() is None
    assert hashlib.sha256(z.read('token.bin.gz')+z.read('index.json')).hexdigest()==digest
    print(dest,dest.stat().st_size,len(z.namelist()))

