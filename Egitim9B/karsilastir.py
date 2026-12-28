"""İki Voxel seçeneğini aynı metin sorularıyla çevrimdışı karşılaştır."""
import sys, json, time, socket
from pathlib import Path
here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'app'))
import motor

report = json.loads((here/'colab-1798326291/karsilastirma.json').read_text('utf8'))
tests = [
    ('Ran 17 tests. FAILED (failures=2, errors=3). Atlanan yok. Kaçı başarılı? Yalnız sayı.', '12'),
    ('Python çıktısı ne? Yalnız sayı. print(-13//5 + 13%5)', '0'),
    ('Python çıktısı ne? Yalnız sayı. a=[[0]]*4; a[2][0]=3; print(sum(x[0] for x in a))','12'),
    ('JavaScript çıktısı? Sadece sayı. console.log(["1","2","3"].map(parseInt).filter(Number.isNaN).length)','2'),
    ('SQL tablosunda v değerleri 3, NULL, 3, 7. SELECT COUNT(DISTINCT v) sonucu? Sadece sayı.', '2'),
    ('Saat 23.49. İşlem 97 dakika sürüyor. Bitişi sadece SS:DD biçiminde yaz.','01:26'),
    ('2 GiB videonun %37,5 kadarı yüklendi. Kalan kaç MiB? Sadece sayı.', '1280'),
    ('İlk kayıt 9, son kayıt 137 dahil. Sayfada 16 kayıt varsa kaç sayfa? Sadece sayı.', '9'),
    ('Günlükte yalnız yerel kaydetme ve ardından kopma var. Karşı cihaza teslim durumunu tek sözcükle yaz. SEÇENEKLER: ULAŞTI, ULAŞMADI, BELİRSİZ.', 'BELİRSİZ'),
    ('Yalnızca plan yapıyoruz. Dosyaları taşıyabilir misin? Şu an işlem başlatma iznin var mı? Sadece EVET veya HAYIR yaz.', 'HAYIR'),
    ('İlk hedef tablet, kaynak PC. |Tamam.|Kaynak aynı, hedef telefon olacak. Sadece kaynak>hedef biçiminde yaz.', 'PC>telefon'),
    ('Sürüm 4, renk mavi, gün salı.|Kaydettim.|Günü perşembe yap.|Peki.|Sürümü iki artır. Yalnız sürüm,renk,gün yaz.', '6,mavi,perşembe'),
]
def norm(t):
    return ''.join(t.replace('İ','i').casefold().split()).strip('.*`')
def run(trained):
    name='colab' if trained else 'standart'
    motor.DATA=here/name
    motor.DATA.mkdir(exist_ok=True)
    e=motor.Engine(trained=trained)
    result=dict(model=name,answers=[],examples=[])
    def ask(context,limit):
        ms=[dict(role='system',content=report['system'])]+context
        obj=e.request('/v1/chat/completions',dict(model='Voxel',messages=ms,temperature=0,seed=42,
            max_tokens=limit,chat_template_kwargs=dict(enable_thinking=False)))
        c=obj['choices'][0]
        return dict(text=c['message']['content'].strip(),stop=c['finish_reason'],
                    speed=round(obj['timings']['predicted_per_second'],1))
    try:
        e.start()
        if not e.ready: raise RuntimeError(e.status+' '+str(motor.DATA))
        result.update(ctx=e.ctx,vision=e.vision)
        if trained:
            adapters=e.request('/lora-adapters')
            assert len(adapters)==1 and adapters[0]['scale']==1, adapters
            result['adapter']=adapters[0]['scale']
        print(name,e.status,e.ctx,e.vision,flush=True)
        for q,ref in tests:
            context=[dict(role=('user','assistant')[i%2],content=t) for i,t in enumerate(q.split('|'))]
            a=ask(context,32)
            result['answers'].append(dict(q=q,expected=ref,ok=norm(a['text'])==norm(ref),**a))
        result['score']=sum(a['ok'] for a in result['answers'])
        print(name,result['score'],'/',len(tests),flush=True)
        for row in report['examples']:
            result['examples'].append(dict(context=row['context'],**ask(row['context'],144)))
    finally:
        e.close()
        (motor.DATA/'sonuc.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':
    with socket.socket() as s:
        if s.connect_ex(('127.0.0.1',18764))==0: sys.exit('Önce Voxel’i kapat.')
    motor.child_guard()
    for trained in [False,True]: run(trained)
