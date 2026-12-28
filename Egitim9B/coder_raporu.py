from pathlib import Path
import json,statistics
d=Path(__file__).parent
def load(path):return json.loads(path.read_text('utf8'))
results={}
for name in ['standart','32','500','3000']:
    for mode in ('acik','kapali'):
        x=load(d/'coder320'/name/(mode+'.json'))
        assert len(x)==18 and all(t['reason']==(mode=='acik') for t in x)
        if name=='standart' and mode=='kapali':
            # "Ödeme iş akışı" ek cümlede geçiyor ama esas sonuç Kayıt 3 demiş.
            x[14]['ok']=False
        results[name,mode]=x
long=load(d/'coder1536/500/acik.json')
lines=['# Voxel · Coder karşılaştırması','',
'**500 örneklik LoRA** bu koşuda 12/18 aldı. Voxel’de Assistant 3.000 ve Coder 500 aynı yerel Qwen3.5-9B Q4_K_M üzerinde çalışıyor. Ölçekler her çağrıda biri 1, diğeri 0 olacak şekilde seçiliyor. Gerçek motor testi Assistant → Coder → Assistant geçişinde tek süreçte doğru eki ve düşünme ayarını doğruladı.','',
'| Sürüm | Düşünme | Kod /6 | Hesap /6 | Talimat ve bağlam /6 | İçerik /18 | Tam biçim /18 | Ortalama sn | Kesilen |','|---|---|---:|---:|---:|---:|---:|---:|---:|']
for (k,m),r in results.items():
    cells=[k,'Açık' if m=='acik' else 'Kapalı']+[sum(a['ok'] for a in r[i:i+6]) for i in range(0,18,6)]
    cells.extend([sum(cells[2:]),sum(a['text'].casefold()==a['ref'].casefold() for a in r),round(statistics.mean(t['sec'] for t in r),1),sum(t['stop']=='length' for t in r)])
    lines+=['| '+' | '.join(str(x).replace('.',',') for x in cells)+' |']
lines+=['','## Daha fazla düşünme süresi neyi değiştirdi?','',
'500 örneklik modelin ilk koşuda kaçırdığı dört soruyu yeniden çalıştırdım. İstem, temel model, ek ve örnekleme ayarları aynı kaldı. Düşünme payını 320’den 1.536’ya, toplam sınırı 480’den 1.696’ya çıkardım. Seçilmiş hataların tekrar denemesi ayrı bir kontrol. Ana tabloya ek puan yazılmadı.','',
'| Soru | Beklenen | 320 | 1.536 | Kullanılan toplam token |','|---|---|---|---|---:|']
for t in long:
    r=results['500','acik'][t['i']-1]
    lines.append(f"| {t['i']} | {t['ref']} | {r['text']} | {t['text']} | {t['tokens']} |")
lines+=['','## Bulgular','',
'1. Eski karşılaştırmada düşünme kapalı ve kısa cevap sınırı 24 tokendı. Bu çalışmada düşünme açıkken 72 isteğin tamamında motorun düşünme alanı doluydu, kapalı 72 istekte boştu. İçerik kaydedilmedi. Coder’da araç gerektirmeyen sorulara düşünmeyi kapatan koşul kaldırıldı.',
'2. 500 örneklik LoRA ile daha yüksek bütçede Python kümesi, JavaScript zinciri ve SQLite NULL hesabı düzeldi. Test sayısı sorusunda model yine 18 dedi. Metin hem “22 test çalıştı” diyor hem de atlananların toplamda sayıldığını belirtiyor. Son açık koşula göre 22 − 4 − 2 = 16. Bu soru dışarıda tutulsa da 500 açık koşuda 12/17 ile önde.',
'3. Bu altı kod sorusu program çıktısını zihinden tahmin ettiriyor. Derleme, bağımlılık çözümü, oyun motoru geliştirme veya gerçek proje düzenleme başarısını ölçmüyor. Araçlar kapalıydı. Eski LoRA eğitimlerinde düşünme kapalı hedefler ve kısa sonuçlar ağırlıktaydı. Tek başına eğitimin, sıkıştırmanın veya dilin etkisini bu ölçümden ayırmak mümkün değil.',
'4. Deneme ayarı uygulamaya taşınmadı. Voxel Coder 24.576 bağlamda 8.192 üretim tokenı kullanabiliyor. Düşünme için üst sınır 7.168, böylece son yanıt için alan var. Araçların sunulması ayrı bir karar. Assistant düşünme kapalı. 500, diske yazma onayı olmayan aktarımda “KAYDETMEDİ” dedi. Doğru durum belirsiz. Gerçek teslim onayı hâlâ önemli.',
'','## Yöntem','',
'Aynı 18 sabit soru ve önceki karşılaştırmadaki sistem iletisiyle toplam 144 yerel üretim. Tohum 42, sıcaklık 0,6, top-p 0,95, top-k 20. Açık durumda 320 düşünme ve 480 toplam, kapalı durumda 160 toplam token. Standart Voxel.gguf farklı bir taban. Diğer üçü aynı Qwen GGUF ile ayrı LoRA kullanıyor. Başka bir tohum veya daha yüksek bütçe sıralamayı değiştirebilir.',
'', 'İçerik puanı istenen değeri dikkate alıyor. Çelişkili ilk yanıtlar ve ek açıklama içinde rastlantısal eşleşmeler kontrol edildi. Tam biçim yalnız büyük küçük harfi göz ardı ediyor. Ayarlar için [Qwen model kartı](https://huggingface.co/Qwen/Qwen3.5-9B#best-practices) ve [llama.cpp sunucusu](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) incelendi.',
'','## Düşünme açıkken verilen yanıtlar','']
for i,t in enumerate(results['500','acik']):
    lines+=['### '+str(i+1)+'. '+t['q'].replace('|',' / '),'','Beklenen **'+t['ref']+'**','']
    for k in ['standart','32','500','3000']:
        z=results[k,'acik'][i]
        lines+=['**'+k+(' ✓' if z['ok'] else ' ✗')+'** '+z['text']+(' [kesildi]' if z['stop']=='length' else ''),'']
(d/'CODER_KARSILASTIRMA.md').write_text('\n'.join(lines),'utf8')
print('\n'.join(lines[6:14]))

