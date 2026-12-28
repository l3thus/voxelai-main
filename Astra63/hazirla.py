"""Resmî tokenizer, çevrimdışı. Negatif değerler maskelenmiş token -id-1, geri kalanlar hedef."""
import sys,json,gzip,random,struct,hashlib,collections,os,re,time,math
from pathlib import Path
from itertools import chain,islice
os.environ['RAYON_NUM_THREADS']='4'
import numpy as np
from transformers import AutoTokenizer
A=Path(__file__).resolve().parent
D=A.parent/'veri/astra63'
O=A/'Paket'
B=json.loads((A.parent/'Egitim9B/tur3/paket.json').read_text('utf8'))
tok=AutoTokenizer.from_pretrained(str(D.parent/'voxel_tokenizer'),local_files_only=True)
backend=tok.backend_tokenizer
special='<|im_start|>assistant\n<think>\n\n</think>\n\n'
stop='<|im_end|>'
assert tok.eos_token_id==248046
def render(r):
    profile=r.get('profile','')
    system=B['system']+(B['rules'] if profile else '')
    ms=r['messages']
    if not profile and len(ms)==2:
        result='<|im_start|>system\n'+system+stop+'\n<|im_start|>user\n'+ms[0]['content'].strip()+stop+'\n'+special+ms[1]['content'].strip()+stop+'\n'
        if len(text_checks)<100:
            assert result==tok.apply_chat_template([dict(role='system',content=system)]+ms,tokenize=False,enable_thinking=False)
            text_checks.append(True)
        return result
    return tok.apply_chat_template([dict(role='system',content=system)]+ms,tools=B['tools'][profile] or None,tokenize=False,enable_thinking=False)
text_checks=[]
def records(p):
    for line in p.open(encoding='utf8'):yield json.loads(line)
def norm(r):
    return ' '.join(' '.join(x['content'] for x in r['messages'] if x['role']=='user').casefold().split())
def check(data):
    i=0; strings=[]; rejected=collections.Counter();cats=collections.Counter()
    with gzip.open(O/'ornekler.jsonl.gz','wt',encoding='utf8',compresslevel=5) as log,gzip.open(O/'token.bin.gz','wb',compresslevel=4) as binary:
        while True:
            group=list(islice(data,192))
            if not group:break
            prompts=[render(r) for r in group]
            tokens=backend.encode_batch(prompts,add_special_tokens=False)
            for r,txt,enc in zip(group,prompts,tokens):
                if len(enc.ids)>2048:
                    rejected[r['cat']]+=1;continue
                assert enc.ids[-2]==tok.eos_token_id
                m=np.asarray(enc.ids,dtype='<i4')
                off=np.asarray(enc.offsets)
                y=-m-1
                prev=0;num=0
                while (start:=txt.find(special,prev))!=-1:
                    b=start+len(special);prev=txt.index(stop,b)+len(stop)
                    take=(off[:,1]>b)&(off[:,0]<prev)
                    y[take]=m[take]
                    assert m[take][-1]==tok.eos_token_id
                    num+=1
                assert num==1+sum('tool_calls' in x for x in r['messages'])
                if r['src']=='Astra63' and r['cat']=='Astra/hesap' and 'Yalnız' in txt:assert 1<=sum(y>=0)
                if r.get('split')=='probe':
                    assert tok.decode(m[y>=0],skip_special_tokens=False).endswith(stop)
                r['length']=len(y)
                binary.write(struct.pack('<H',len(y))+y.tobytes())
                log.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
                strings.append([r['cat'],len(y),int((y>=0).sum()),r.get('split','train'),r['src']])
                i+=1;cats[r['cat']]+=1
                if i%10000==0:print(i,flush=True)
    print('satır',i,'uzun',sum(rejected.values()),'toplam token',sum(x[1] for x in strings))
    return strings
def pipeline():
    used=set()
    for i,r in enumerate(B['test']):
        r.update(split='probe',id=str(i),src='Voxel45')
        used.add(norm(r));yield r
    for r in chain(records(A/'ozgun.jsonl'),records(D/'aday.jsonl')):
        k=norm(r)
        if k in used:continue
        used.add(k)
        if r['src']!='Voxel3000' and int(hashlib.sha256(k.encode()).hexdigest()[:6],16)%100==1:r['split']='valid'
        yield r
index=check(iter(pipeline()))
(O/'index.json').write_text(json.dumps(index,ensure_ascii=False,separators=(',',':')),'utf8')
(O/'sablon.json').write_text(json.dumps({k:B[k] for k in ['tools','system','rules']},ensure_ascii=False,indent=1),'utf8')

