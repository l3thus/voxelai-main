from pathlib import Path
exec((Path(__file__).parent/'derle.py').read_text('utf8').split("for i,r in enumerate(old['train']):")[0])
base=A/'Paket'
srcmap=json.loads((D/'kaynak.json').read_text('utf8'))
repo.update(srcmap)
for r in jsonl(base/'ornekler.jsonl.gz'):
    k=norm(query(r))
    seen.add(k);answers.add(norm(r['messages'][-1]['content']))
    seenpair.add(h(re.sub(r'\b\d+([,.]\d+)?\b','#',k)))
seenq=set();seenctx=set();sqids=set()
def put(cat,p,key,q,a,split='train'):
    n=len(rows)
    add(cat,p,key,q,a)
    if len(rows)>n:
        rows[-1]['split']=split
        return True
    return False
def accept(s):return 85<=len(s)<=2000 and not bad.search(s) and not re.search(r'(?i)\b(lyrics|music video|song|poem|şarkı|poetry|porn|weapon|medicine|prescription|drug|tedavi|medication)\b',s)
def reportn():print(len(rows),collections.Counter(x['cat'] for x in rows).most_common(6),flush=True)
def bucket(v):return int(h(v)[:8],16)
for prefix,tr,pos,neg in [('hayriyigit',True,9000,4300),('rajpurkar',False,3300,1500)]:
    p=source(prefix);counts=[0,0]
    group=[[],[]]
    for r in parquet(next(p.glob('*train*.parquet'))):
        question=r['question'].strip();ctx=r['context'].strip()
        if r['id'] in sqids or not 14<=len(question)<=240 or not 100<=len(ctx)<=1800:continue
        good=bool(r['answers']['text'])
        if good:
            ans=r['answers']['text'][0].strip()
            if not ans or len(ans)>150 or ans not in ctx or ctx.count(ans)>2:continue
            if tr and re.search(r'\b(the|and|since|during|in the|which|of|has|for|a|to|from|by|was|an)\b',ans):continue
        else:ans=''
        if tr and not re.search('[ığüşöçİĞÜŞÖÇ]',question):continue
        group[int(good)].append((r['id'],question,ctx,ans))
    used=collections.Counter()
    for flag,cap in [(0,neg),(1,pos)]:
        R.shuffle(group[flag])
        for uid,question,ctx,ans in group[flag]:
            if counts[flag]>=cap+50:break
            if norm(question) in seenq or used[ctx]>=1 or not accept(ctx):continue
            if tr:
                fallback=R.choice(['Metinde belirtilmiyor.','Bilgi yetersiz.','Kaynakta yok.','BELİRSİZ'])
                intro=R.choice(['Yanıtı yalnızca parçadan al.','Verilen metne dayanarak kısa yanıtla.','Metindeki ifadeyi aynen kullan.'])
                q=f'{intro} Cevap yoksa “{fallback}” yaz.\n\n{ctx}\n\nSoru — {question}'
            else:
                fallback=R.choice(['Not stated.','Unknown','Insufficient information.'])
                q=f'Use only the passage. Copy the shortest answer or reply "{fallback}" when unsupported.\n\n{ctx}\n\nQuestion — {question}'
            tag=('TR' if tr else 'EN')+('/metinde-var' if ans else '/metinde-yok')
            if put(tag,p,uid,q,ans or fallback,'ground' if counts[flag]<50 else 'train'):
                counts[flag]+=1;used[ctx]+=1;seenq.add(norm(question));sqids.add(uid)
reportn()
p=source('google__boolq')
count=0
for r in parquet(next(p.glob('*train*.parquet'))):
    if count>=2400:break
    ctx=r['passage'];key=r['question']
    if not accept(ctx) or ctx in seenctx or norm(key) in seenq:continue
    good=put('EN/evet-hayır',p,h(key)[:16],'Based only on this passage, answer yes or no.\n'+ctx+'\n\n'+key.rstrip('?')+'?', 'Yes' if r['answer'] else 'No')
    if good:seenctx.add(ctx);seenq.add(norm(key));count+=1
p=source('hotpotqa')
count=0
for r in parquet(next(p.glob('*train*.parquet'))):
    if count>=4500:break
    a=r['answer'];q=r['question'];doc=r['context'];support=r['supporting_facts']
    if norm(q) in seenq or len(a)>100:continue
    facts=dict(zip(doc['title'],doc['sentences']))
    try:excerpts=[f'{t} — {facts[t][j].strip()}' for t,j in zip(support['title'],support['sent_id']) if j>=0]
    except (KeyError,IndexError):continue
    if not 2<=len(excerpts)<=5 or len(set(support['title']))<2 or len(facts)<4:continue
    if norm(a) not in norm(' '.join(excerpts)) and a not in ['yes','no']:continue
    extra=next((t for t in facts if t not in support['title'] and facts[t]),None)
    if not extra:continue
    extra=extra+' — '+facts[extra][0].strip()
    ix=list(range(len(excerpts)+1));R.shuffle(ix)
    ctx='\n'.join(f'[{n+1}] '+(excerpts+[extra])[j] for n,j in enumerate(ix))
    if not accept(ctx):continue
    cite=', '.join(str(n+1) for n,j in enumerate(ix) if j<len(excerpts))
    if put('EN/çok-kaynak',p,r['id'],'Use these snippets only. Answer and cite the supporting snippet numbers.\n'+ctx+'\n\n'+q,a+'\nSources ['+cite+']'):
        seenq.add(norm(q));count+=1
reportn()
p=source('nvidia__OpenCodeInstruct')
need=10200
for r in parquet(next(p.glob('*parquet'))):
    if not need:break
    try:
        if float(r['average_test_score'])!=1 or len(json.loads(r['unit_tests']))<4:continue
        if not all(s=='pass' for s in json.loads(r['tests_execution_status'])):continue
        if not r['input'] or not r['output'] or len(r['output'])>3250 or len(r['input'])>2000:continue
        code=re.search(chr(96)*3+r'python\n(.*?)'+chr(96)*3,r['output'],re.S)
        if not code:continue
        ast.parse(code[1])
        if put('Python-testli',p,r['id'],r['input'],r['output']):need-=1
    except (SyntaxError,TypeError,ValueError):continue
reportn()
p=source('HuggingFaceTB__smoltalk');repo[p.name]['license']='apache-2.0 (smol-constraints)'
grab('talimat',p,((r['messages'][0]['content'],r['messages'][1]['content']) for r in parquet(next(p.glob('*constraints*train*'))) if len(r['messages'])==2 and r['messages'][0]['role']=='user'),2400)
p=source('ise-uiuc')
need={'cpp':1200,'csharp':1000,'typescript':800,'java':1500,'javascript':850}
for r in jsonl(next(p.glob('*jsonl'))):
    m=re.search(chr(96)*3+r'([a-z+#]+)\s*\n',r['solution'],re.I)
    if not m or len(r['solution'])>3500 or '...' in r['solution']:continue
    lang=m[1].lower()
    if need.get(lang,0) and put(lang,p,r['index'],r['problem'],r['solution']):need[lang]-=1
p=source('giggiovpg__ornith')
grab('Android-Studio',p,((r['instruction']+'\n'+(r['input'] or ''),r['output']) for r in jsonl(next(p.glob('*.jsonl'))) if not re.search('(?i)deprecated|root device|android.permission.(READ_SMS|CALL_PHONE)',r['output'])),1000)
p=source('microsoft__orca')
grab('matematik',p,((r['question'],r['answer']) for r in __import__('itertools').islice(parquet(next(p.glob('*train*.parquet'))),50000,120000) if 120<len(r['answer'])<1450 and len(r['question'])<500),8000)
(D/'ek.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows),'utf8')
(D/'kaynak.json').write_text(json.dumps(repo,ensure_ascii=False,indent=2),'utf8')
reportn()

