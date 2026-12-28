"""Sabit istemler, kapalı araçlar. Yalnız nihai yanıt ve sayısal ölçümler tutulur."""
from uclu import questions,here,motor,report,json
import re,time,sys,statistics
folder=here/'coder1536'
models=[('standart',None),('3000',1798331470),('32',1798326291),('500',1798328960)]
def mark(i,text,ref):
    t=text.casefold().replace('i̇','i').replace('*','').replace(chr(96),'').strip()
    if i<=12:
        v=re.findall(r'(?<!\w)-?\d+(?::\d+)?(?:[.,]\d+)?',t.split('\n')[0])
        return v==[ref]
    return bool(re.search(r'(?<!\w)'+re.escape(ref.casefold().replace('i̇','i'))+r'(?!\w)',t))
def run(name,adapter):
    motor.DATA=folder/name
    motor.DATA.mkdir(parents=True,exist_ok=True)
    if adapter:motor.LORA=motor.MODEL.with_name(f'Voxel-{adapter}.gguf')
    e=motor.Engine(trained=bool(adapter),reasoning_budget=1536)
    try:
        e.start()
        assert e.ready and e.ctx==24576,e.status
        if adapter:
            a=e.request('/lora-adapters')
            assert len(a)==1 and a[0]['scale']==1 and str(adapter) in a[0]['path']
        for thinking in (True,):
            p=motor.DATA/('acik.json' if thinking else 'kapali.json')
            res=json.loads(p.read_text('utf8')) if p.exists() else []
            for i,(q,ref) in enumerate(questions[:18],1):
                if i not in (1,3,4,11) or any(x["i"]==i for x in res):continue
                ms=[dict(role='system',content=report['system'])]+[dict(role=('user','assistant')[j%2],content=x) for j,x in enumerate(q.split('|'))]
                start=time.monotonic()
                b=e.request('/v1/chat/completions',dict(model='Voxel',messages=ms,temperature=.6,top_p=.95,top_k=20,min_p=0,seed=42,max_tokens=1696 if thinking else 160,chat_template_kwargs=dict(enable_thinking=thinking)),timeout=900)
                c=b['choices'][0]
                m=c['message']
                t=(m.get('content') or '').strip()
                if '<think>' in t:t=t.split('</think>',1)[1].strip() if '</think>' in t else ''
                res.append(dict(i=i,q=q,ref=ref,text=t,ok=mark(i,t,ref),stop=c['finish_reason'],reason=bool(m.get('reasoning_content')),tokens=b['timings']['predicted_n'],sec=round(time.monotonic()-start,2)))
                p.write_text(json.dumps(res,ensure_ascii=False,indent=1),'utf8')
                if i==1:print(name,thinking,res[-1],flush=True)
            print(name,thinking,sum(x['ok'] for x in res),sum(x['reason'] for x in res),flush=True)
    finally:e.close()
if __name__=='__main__':
    motor.child_guard()
    for name,r in models:
        if len(sys.argv)==1 or name in sys.argv[1:]:run(name,r)

