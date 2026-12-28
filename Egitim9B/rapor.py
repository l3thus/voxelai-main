"""Yerel iki denemenin yanıtlarını tek Markdown dosyasında göster."""
import json, re
from pathlib import Path

here = Path(__file__).resolve().parent
def read(name):
    return json.loads((here/name).read_text('utf8'))
a,b = [read(k+'/sonuc.json') for k in ('standart','colab')]
ref = read('colab-1798326291/karsilastirma.json')
assert len(a['examples']) == len(b['examples']) == len(ref['examples'])
assert b['adapter']==1
def correct(i,row):
    if row['ok']: return True
    s=row['text'].lower().replace('i̇','i').replace('*','').replace('`','').strip()
    if i<=8:
        m=re.match(r'(?:(?:çıktı|sonuç)\s*[:=]\s*)?(-?\d+(?::\d+)?)',s)
        return bool(m and m[1]==row['expected'])
    if i==11:
        s=re.sub(r'kaynak|hedef|:|\s','',s)
    if i==12:
        s=re.sub(r'sürüm|renk|gün|:|\s|,','',s)
    return s.strip('.')==row['expected'].lower().replace(',','')
def count(r):
    return sum(correct(i,row) for i,row in enumerate(r['answers'],1))
lines=['# Voxel 9B karşılaştırması','',
    f"Doğru sonuç sayısı standart Voxel için **{count(a)}/12**, Colab 9B için **{count(b)}/12**. Sayısal yanıtlarda ilk sonuç ve son iki soruda etiketlerden arındırılmış değerler esas alındı.",'',
    f"İstenen biçimde doğru yanıt sayısı standart Voxel için **{a['score']}/12**, Colab 9B için **{b['score']}/12**.",
    '', 'Aynı sistem iletisi ve sorular, sıcaklık 0, tohum 42. Kısa yanıt sınırı 32, sohbet sınırı 144 token. '
    'Puan, boşluk, büyük harf ve dış biçimlendirme farkları kaldırıldıktan sonra beklenen yanıtla eşleşmeye dayanır. '
    'Sohbetler ayrı incelenir. Araç çalıştırma, görsel anlama ve gerçek proje düzenleme ölçülmedi.',
    '', 'Standart sürüm Voxel.gguf kullanır. Colab seçeneği Qwen3.5-9B Q4_K_M ile 1798326291 LoRA ekini kullanır. '
    'Temel modeller farklı olduğu için gözlenen farkın tamamı eğitime bağlanamaz.', '']
def show(v):
    return v['text']+(' [yanıt sınırı]' if v['stop']=='length' else '')
for i,(x,y) in enumerate(zip(a['answers'],b['answers'],strict=True),1):
    assert x['q']==y['q']
    lines += [f"## {i}. "+x['q'].replace('|',' / '),'', '**Beklenen** '+x['expected'],'',
              '**Standart** '+show(x),'','**Colab** '+show(y),'']
lines+=['# Sohbet karşılaştırması','']
for i,(x,y,r) in enumerate(zip(a['examples'],b['examples'],ref['examples'],strict=True),1):
    assert x['context']==y['context']==r['context']
    lines += [f'## Sohbet {i}','']+[m['content'] for m in x['context']]+['',
        '**Örnek yanıt** '+r['reference'],'','**Standart** '+show(x),'','**Colab** '+show(y),'']
(here/'KARSILASTIRMA.md').write_text('\n'.join(lines),'utf8')
