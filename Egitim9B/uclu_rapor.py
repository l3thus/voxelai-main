from pathlib import Path
import json
here=Path(__file__).parent/'uclu'
names=['standart','32','500']
rs=[json.loads((here/k/'sonuc.json').read_text('utf8')) for k in names]
assert all(len(r)==23 for r in rs)
def exact(a):
    return a['text'].casefold()==a['expected'].casefold()
def render(scores):
    lines=['# Voxel 9B · Üç sürümün yerel karşılaştırması','',
    'Her modele aynı 18 kısa soru ve 5 açık uçlu sohbet verildi. Soruların hiçbiri iki eğitim ve sınama kümesinde birebir yer almıyor. Bazı beceriler ve soru türleri benzer. Aynı sistem mesajı, sıcaklık 0, tohum 42, düşünme kapalı, sırasıyla 24 ve 96 token sınırı kullanıldı. Araç çağrısı yapılmadı.',
    '', 'Standart sürüm Voxel.gguf kullanıyor. 32 ve 500 örneklik ekler aynı Qwen3.5-9B Q4_K_M üzerine ayrı ayrı yüklendi. İkinci eğitim ilk ekten devam etmedi.',
    '', '| Sürüm | Kod /6 | Hesap /6 | Talimat ve bağlam /6 | İçerik /18 | Tam eşleşme /18 |','|---|---:|---:|---:|---:|---:|']
    for name,r,hits in zip(names,rs,scores):
        a=[sum(j in hits for j in range(i,i+6)) for i in [1,7,13]]
        lines.append('| '+' | '.join(map(str,[name,*a,len(hits),sum(map(exact,r[:18]))]))+' |')
    lines+=['','İçerik puanı ilk verilen sonucu esas alır. Örneğin “Kayıt 1” doğru kayda işaret etse de istenen işlem adı “ödeme” olmadığı için puan almaz. Tam eşleşmede büyük ve küçük harf farkı göz ardı edilir. Sohbetler bu puanlara eklenmedi.',
    '', '## Colab eğitimi','', '500 örnekle yapılan çalışmada 20 ayrı sınama konuşmasının ortalama kaybı 1,6297’den 0,9493’e düştü (%41,75). Önceki eğitim 8 farklı soruyla ölçüldü. İki kayıp puanı doğrudan karşılaştırılamaz.','','## Yanıtlar','']
    for i,triple in enumerate(zip(*rs),1):
        q=triple[0]['q']
        assert all(a['q']==q for a in triple)
        lines.extend([f'### {i}. '+q.replace('|',' / '),''])
        if i<=18: lines.extend(['**Beklenen** '+triple[0]['expected'],''])
        for name,a,hits in zip(names,triple,scores):
            mark=(' ✓' if i in hits else ' ✗') if i<=18 else ''
            lines.extend([f'**{name}{mark}** '+a['text']+(' … [sınır]' if a['stop']=='length' else ''),''])
    (here/'Karsilastirma.md').write_text('\n'.join(lines),encoding='utf8')
if __name__=='__main__':
    render([{16,17},{3,8,16,17,18},{5,10,17,18}])
