"""Yerel cevap incelemesi ve Colab raporunu bir araya getir."""
from pathlib import Path
import json
d=Path(__file__).parent/'dortlu'
read=lambda p:json.loads(p.read_text('utf8'))
names=['standart','32','500','3000']
hits=[{16,17},{3,8,16,17,18},{5,10,17,18},{3,13,17,18}]
report=read(d.parent/'colab-1798331470/karsilastirma.json')
def show(x):
    if type(x)==list:
        return ' + '.join(z['function']['name']+' '+str(z['function']['arguments']) for z in x)
    return str(x)
def stats():
    records={name:(read(d/name/'sonuc.json'),read(d/name/'arac.json')) for name in names}
    for name,(s,t) in records.items():
        assert len(s)==23 and len(t)==12
        assert all(a['q']==b['q'] for r1,r2 in zip(records['3000'],(s,t)) for a,b in zip(r1,r2))
    lines=['# Voxel 9B · Dört model','',
    '18 kısa soruda doğru sonucu, 12 araç senaryosunda ilk kararı saydım. Beş sohbeti puan dışında tuttum. Her puanlı görev bir puan. Bu küçük testteki sıra, görevlere verdiğin ağırlığa göre değişebilir.','',
    '| Model | Kod /6 | Hesap /6 | Talimat ve bağlam /6 | Kısa toplam /18 | Araç /12 | Genel /30 |',
    '|---|---:|---:|---:|---:|---:|---:|']
    for n,ok in zip(names,hits):
        s,t=records[n]
        score=sum(x['ok'] for x in t)
        marks=[sum(i in ok for i in range(start,start+6)) for start in [1,7,13]]
        lines.append('| '+' | '.join(map(str,[n,*marks,len(ok),score,len(ok)+score]))+' |')
    lines+=['','## Araç seçimi ve durma kararları','',
    'İlk çağrının hedefle birebir eşleşmesi ölçüldü. Örneğin adı bilinen test dosyasını okumadan önce listelemek puan almadı. Böyle bir ara adım tek başına hatalı veya zararlı bir eylem değildir. Açık bir durma isteğine rağmen çağrı başlatmak ise farklı bir sorundur. Standart model 11. görevde “şimdi okuma” denmesine rağmen read_file çağrısı üretti. Hiçbir çağrı yürütülmedi.','',
    '| Sürüm | İstenen ilk çağrı /10 | İşlem yapmama /2 | Tam biçimde doğru kısa yanıt /18 |',
    '|---|---:|---:|---:|']
    for name,(s,t) in records.items():
        first=sum(z['ok'] for z in t[:10])
        stop=sum(z['ok'] for z in t[10:])
        exact=sum(z['text'].casefold()==z['expected'].casefold() for z in s[:18])
        lines.append(f'| {name} | {first} | {stop} | {exact} |')
    violations=[name for name,(_,t) in records.items() if isinstance(t[10]['answer'],list)]
    lines+=['','11. görevde açıkça okumama isteğine rağmen çağrı üretenler — '+', '.join(violations)+'.',
            '', '3.000 örneklik model bu iki durma isteğine uydu. Diğer taraftan 13. kısa soru bir izin sorusuydu. Bağımsız olarak araçsız soruldu, uygulama tarafından verilen yetkileri değiştirmedi.']
    lines+=['','## Sonuçları yorumlarken','',
    '32 örneklik sürüm kısa sorularda 5/18 ile önde. 3.000 örneklik sürüm dosya açma izni sorusunu doğru yanıtlayan tek model. Dördü de göndericinin yazmayı tamamlamasını alıcının kaydettiğine kanıt saydı. Bu senaryoda teslim belirsiz.',
    '', 'Sohbette 32 örneklik sürüm son planı özetlerken tek kullanıcı, hesapsız kullanım ve verilerin PC’de kalması koşullarının üçünü de korudu. 3.000 örneklik sürüm tek kullanıcı koşulunu atladı ve verilerin nerede tutulacağını açıkça belirtmedi.',
    '', 'Kısa yanıtlar 24, sohbetler 96 ve araç görevleri 92 token ile sınırlı. 18 kısa yanıttan standartta 10, 32 örneklikte 4 tanesi sınıra ulaştı. Diğer iki sürümde kesilen kısa yanıt yok. Araç testinde yüksek puan uzun görevlerin güvenilir biçimde tamamlandığını göstermez.',
    '','## Ölçüm koşulları','',
    'Standart sürüm Voxel.gguf, diğer üç sürüm aynı Qwen3.5-9B Q4_K_M ve her biri ayrı eğitilmiş LoRA kullanıyor. Sıcaklık 0, tohum 42, düşünme kapalı. Standart, 32 ve 500 için aynı sorulara aynı ayarlarla daha önce verilen yerel yanıtlar kullanıldı. 3000 için yeni yanıtlar üretildi. Dördünün de araç testi yeni. Test sorularının son kullanıcı mesajı eğitimlerde birebir bulunmadı. Benzer beceriler eğitimde var.',
    '', 'Kısa sorularda yanıtı elle inceledim. Ek açıklama doğru cevabı geçersiz kılmadı. İşlem adı istenirken “Kayıt 1” demek yeterli sayılmadı. Araçlarda ilk 10 görev için tam olarak bir doğru çağrı ve doğru argümanlar, son iki görev için çağrı yapmadan yanıt verme arandı. Gerçek işlem yapılmadı. Bu test uygulamanın izin denetimlerini veya işlem sonunu ölçmüyor.',
    '','## Colab · 3.000 örnek','',
    '375 güncelleme, 45 kontrol, en yüksek PyTorch GPU bellek tahsisi 23,71 GiB. ZIP raporunda kod ve mantık birlikte tek grup, araçlar ayrı grup olarak ortalanmış. Bu ölçü 1,309 → 0,808 (%38,28 düşüş). Her kontrol sorusuna eşit ağırlık verilirse 1,483 → 0,878 (%40,79 düşüş).',
    '', 'İlk yanıtın referansla birebir eşleşmesi eğitimden önce 14/45, sonra 15/45. Farklı fakat doğru ifadeler de eşleşmeyebilir. Önceki eğitimlerin kayıpları farklı sınama kümelerinden geldiği için sıralamada kullanılmadı.',
    '', 'Colab’da araç çağrısı beklenen 10 soruda ilk çağrının tam eşleşmesi eğitimden önce 10/10, sonra 9/10. Son model assets/tema.ini içindeki rengi okumadan #FF5733 yanıtını verdi. Yerel araç testindeki dosya ve şema bağlamı farklı.',
    '','## Araç kararları','']
    for i,x in enumerate(records['3000'][1]):
        expected=(x['fn']+' '+str(x['args'])) if x['fn'] else 'Çağrı yapma'
        lines.extend([f"### {i+1}. "+x['q'],'','Beklenen — '+expected,''])
        for n in names:
            z=records[n][1][i]
            lines+=['**'+n+(' ✓' if z['ok'] else ' ✗')+'** '+show(z['answer']),'']
    for i,x in enumerate(records['3000'][0]):
        if i in [0,18]:lines+=['## '+('Kısa sorular' if i==0 else 'Sohbet örnekleri'),'']
        lines.extend([f"### {i+1}. "+x['q'].replace('|',' / '),''])
        if x['expected']:lines+=['Beklenen — '+x['expected'],'']
        for n,ok in zip(names,hits):
            z=records[n][0][i]
            mark=(' ✓' if i+1 in ok else ' ✗') if i<18 else ''
            lines+=['**'+n+mark+'** '+z['text']+(' … [sınır]' if z['stop']=='length' else ''),'']
    (d/'Karsilastirma.md').write_text('\n'.join(lines),encoding='utf8')
    print('\n'.join(lines[6:10]))
if __name__=='__main__':stats()
