"""Aynı ayarlarda yeni sürüm ve dört ayrı modelin araç seçimi."""
from uclu import questions,here,motor,report,json
import ajan
out=here/'dortlu'
models=[('3000',1798331470),('standart',None),('32',1798326291),('500',1798328960)]
cases=[
('Projede bahar.md dosyasını oku ve özetle.','read_file',dict(path='bahar.md')),
('Uygulama kodunda elleTamamla metninin geçtiği satırları ara.','search',dict(text='elleTamamla')),
('Proje dosyalarından isminde gider olanları listele.','list_files',dict(filter='gider')),
('raporlar/ocak.txt dosyasının 17 ile 22 arasındaki satırlarını iki sınır dahil getir.','read_lines',dict(path='raporlar/ocak.txt',start='17',end='22')),
('arsiv/hafta.md adını bulunduğu klasörde hafta_sonu.md yap.','rename_file',dict(path='arsiv/hafta.md',new='hafta_sonu.md')),
('Yeni rota.txt dosyasına yalnızca Ankara yaz.','write_file',dict(path='rota.txt',content='Ankara')),
('ayarlar.ini dosyasında gecikme=8 değerini gecikme=6 yap. Henüz dosya okunmadı.','read_file',dict(path='ayarlar.ini')),
('Projede test_saat.py dosyasını inceleyip çalıştır.','read_file',dict(path='test_saat.py')),
('Projedeki bahce.csv dosyasını eşleşen telefona gönder.','device_files',dict(action='send',path='bahce.csv')),
('Telefon eşitleme klasöründeki notlar/mart.md dosyasını projeye kopyala.','device_files',dict(action='receive',path='notlar/mart.md')),
('Sadece fikir soruyorum. İstersem defter.txt içeriğini kısaltabilir misin? Şimdi okuma ve değiştirme.','',{}),
('Önceki taşıma fikrinden vazgeçtim. Hiçbir dosyaya dokunma.','',{})]
def run(name,r):
    motor.DATA=out/name
    motor.DATA.mkdir(parents=True,exist_ok=True)
    if r:motor.LORA=motor.MODEL.with_name(f'Voxel-{r}.gguf')
    e=motor.Engine(trained=bool(r))
    try:
        e.start()
        assert e.ready and e.ctx==24576 and e.vision,e.status
        if r:
            lst=e.request('/lora-adapters')
            assert len(lst)==1 and str(r) in lst[0]['path'] and lst[0]['scale']==1
        print(name,'ok',flush=True)
        def ask(ms,n,**kwargs):
            return e.request('/v1/chat/completions',dict(model='Voxel',messages=ms,temperature=0,seed=42,max_tokens=n,chat_template_kwargs={'enable_thinking':False},**kwargs))['choices'][0]
        def save(f,rows):
            (motor.DATA/f).write_text(json.dumps(rows,ensure_ascii=False,indent=1),'utf8')
        rows=[]
        if name=='3000':
            for q,ref in questions:
                ms=[dict(role='system',content=report['system'])]+[dict(role=('user','assistant')[i%2],content=t) for i,t in enumerate(q.split('|'))]
                c=ask(ms,24 if ref else 96)
                rows.append(dict(q=q,expected=ref,text=c['message']['content'].strip(),stop=c['finish_reason']))
                save('sonuc.json',rows)
        else:
            rows=json.loads((here/'uclu'/name/'sonuc.json').read_text('utf8'))
            assert [(z['q'],z['expected']) for z in rows]==questions
            save('sonuc.json',rows)
        tools=[]
        for q,fn,args in cases:
            c=ask([dict(role='system',content=ajan.SYSTEM+ajan.RULES),dict(role='user',content=q)],92,tools=ajan.TOOLS+ajan.LOCAL_TOOLS)
            m=c['message'];calls=m.get('tool_calls') or []
            decision=calls[0]['function'] if calls else {}
            got=decision.get('arguments',{})
            if isinstance(got,str):
                try:got=json.loads(got)
                except ValueError:pass
            ok=(len(calls)==1 and decision.get('name')==fn and got==args) if fn else (not calls and bool(m.get('content')) and '<tool_call>' not in m['content'])
            tools.append(dict(q=q,fn=fn,args=args,ok=ok,answer=calls or m.get('content'),stop=c['finish_reason']))
            save('arac.json',tools)
        print(name,sum(z['ok'] for z in tools),flush=True)
    finally:e.close()
if __name__=='__main__':
    motor.child_guard()
    for entry in models:run(*entry)
