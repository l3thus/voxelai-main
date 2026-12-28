import base64,zlib,hashlib,json,textwrap
from pathlib import Path
d=Path(__file__).resolve().parent
raw=(d/'paket.json').read_bytes()
blob=base64.b64encode(zlib.compress(raw,9)).decode('ascii')
payload='''import base64, zlib, hashlib
raw=zlib.decompress(base64.b64decode("""
'''+ '\n'.join(textwrap.wrap(blob,120))+'''
"""))
assert hashlib.sha256(raw).hexdigest()==''' +repr(hashlib.sha256(raw).hexdigest())+'''
data=json.loads(raw)
assert len(data['train'])==3000 and len(data['test'])==45'''
cells=[]
def cell(kind,text):
    c=dict(cell_type=kind,metadata={},id=f'voxel3-{len(cells)}',source=text.strip().splitlines(True))
    if kind=='code':
        compile(text.strip(),c['id'],'exec')
        c.update(outputs=[],execution_count=None)
    cells.append(c)
cell('markdown',"""# Voxel 9B · Kod, mantık ve araçlar
**3.000 eğitim örneği · 45 ayrı kontrol · tek tur**

A100 GPU ile temiz bir oturumda **Çalışma zamanı → Tümünü çalıştır** seç. Veri ve araç şemaları bu defterde sıkıştırılmış JSON olarak yer alıyor. Drive, Voxel bağlantısı ve hesap anahtarı gerekmez. Paket yükleme yeniden başlatma isterse oturumu yeniden başlatıp ilk hücreden devam et.

Her bölümde 1.000 özgün, programla üretilmiş eğitim kaydı ve 15 ayrı kontrol var. Benzer beceriler farklı görevlerde yeniden kullanılıyor. Araç çağrıları ve sonuçları kurgusal. Bilgisayarında işlem yapılmaz. Yalnız son kullanıcı isteğinden sonraki asistan yanıtları ile araç çağrıları kayıp hesabına girer. Kodlama Python, JavaScript ve SQLite içerir.

Yeni ek resmî Qwen3.5-9B temel modelinden başlar. Önceki ekler kullanılmaz. Başarıyı değerlendirirken yanıtları incele. Araçlı sorularda üretilen ilk adım raporlanır. Tüm etkileşim kontrol kaybına girer. Kayıp tek başına doğruluk ölçüsü değildir.

GPU kotası tüketilir. Ara kayıtlar her 600 örnekte geçici Colab diskine yazılır. Bağlantı silinirse bu kayıtlar kaybolabilir. Tamamlanınca otomatik indirilen ZIP’i doğrula. Tarayıcı indirmeyi engellerse soldaki Dosyalar bölümünden voxel-9b-…zip dosyasını indir. Sonra **Çalışma zamanı → Bağlantıyı kes ve çalışma zamanını sil** seç.""")
for part in (d/'egit.py').read_text('utf8').split('# %% ')[1:]:
    title,src=part.split('\n',1)
    cell('markdown','## '+title)
    cell('code',src.replace('# DATA_HERE',payload).replace('# ENCODE_HERE',(d/'encode.py').read_text('utf8')))
nb=dict(nbformat=4,nbformat_minor=5,metadata={'accelerator':'GPU','colab':{'name':'Voxel_9B_3000.ipynb'},'kernelspec':{'name':'python3','display_name':'Python 3'}},cells=cells)
path=d/'Voxel_9B_3000.ipynb'
path.write_text(json.dumps(nb,ensure_ascii=False,indent=1),encoding='utf8')
ctx={'json':json}
exec(payload,ctx)
assert ctx['raw']==raw
print(path,path.stat().st_size)

