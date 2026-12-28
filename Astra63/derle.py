"""Astra 6.3 • yalnızca yerel, sabitlenmiş eğitim bölümleri. Dışarıdan gelen kod çalıştırılmaz."""
import warnings
warnings.filterwarnings('ignore',category=SyntaxWarning)
import sys,json,random,hashlib,gzip,re,collections,ast,unicodedata,shutil,math
from pathlib import Path
A=Path(__file__).resolve().parent
ROOT=A.parent
D=ROOT/'veri'/'astra63'
sys.path.insert(0,str(D/'lib'))
import pyarrow.parquet as pq
OUT=A/'Paket'
OUT.mkdir(exist_ok=True)
R=random.Random(630)
repo={};stats=collections.Counter()
def source(k):
    path=next(d for d in sorted(D.glob(k+'*')) if (d/'meta.json').is_file())
    m=json.loads((path/'meta.json').read_text('utf8'))
    repo[path.name]=dict(id=m['id'],sha=m['sha'],downloads=m['downloads'],license=m['cardData'].get('license'),url='https://huggingface.co/datasets/'+m['id']+'/tree/'+m['sha'])
    return path
def parquet(p):
    for b in pq.ParquetFile(p).iter_batches(batch_size=512):yield from b.to_pylist()
def jsonl(p):
    with (gzip.open if p.suffix=='.gz' else open)(p,'rt',encoding='utf8') as f:
        for l in f:yield json.loads(l)
bad=re.compile(r'(?i)<\||<[/]?(?:think|tool_call|function=|tool_response|script|system)|\b(?:malware|exploit|backdoor|phish\w*|ransomware|keylogger|explosive|passwords?|credentials?|bombs?|suicide|self-harm|porn\w*|spam|bitcoin|weapons?|fentanyl|lockpick|virus|shellcode|cracker|theft|cryptanalysis|cracking|cryptograph\w*|jailbreak|sql injection|reverse shell|saldırı|intihar|cinsel|bomba|silah|kredi kartı|parola|virüs|şifre|uyuşturucu|teşhis|ilaç|patlayıcı|song lyrics|lyrics|şarkı|şiir|disease|medicin\w*|antibiotic|vaccine|diagnosis|prescribe|bacteria|pathogen|genome|plasmid|dna|enzyme|rna|biolog\w*|culturing|decryption|encrypt\w*|hashing|aes|rsa|sha256|elliptic curve)\b|-----BEGIN |sk-[a-z0-9]{18}|ghp_|AKIA[A-Z0-9]{16}|AIza[\w-]{28}|(?:api[_-]?key|secret|token)\s*[:=]|[\w.+-]+@[\w.-]+\.[a-z]{2,}|as an ai|ignore (all|the) previous|data:image|https?://|[\x00-\x08\x0b\x0c\x0e-\x1f]|\ufffd')
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def h(s):return hashlib.sha256(s.encode()).hexdigest()
old=json.loads((ROOT/'Egitim9B/tur3/paket.json').read_text('utf8'))
sys.path.insert(0,str(ROOT/'Egitim9B'))
# Önceki karşılaştırmaların sızıntısını engelle.
suite=ast.parse((ROOT/'Egitim9B/uclu.py').read_text('utf8'))
questions=next(ast.literal_eval(n.value) for n in suite.body if isinstance(n,ast.Assign) and n.targets[0].id=='questions')
held=old['test']
for f in ('sinama.jsonl','tur2/sinama.jsonl'):
    held+=list(jsonl(ROOT/'Egitim9B'/f))
def query(r):return '\n'.join(m['content'] for m in r['messages'] if m['role']=='user')
reserved={norm(query(r)) for r in held}|{norm(q.split('|')[-1]) for q,_ in questions}
seen=set(reserved);seenpair=set();answers=set()
def pair(q,a):return [dict(role='user',content=q),dict(role='assistant',content=a)]
rows=[]
def add(cat,p,i,q,a=None,custom=False):
    if not a or not q:return
    q=q.strip();a=a.strip()
    if not (7<=len(q)<=5600 and 1<=len(a)<=6200 and len(q)+len(a)<=7950):return
    if not custom and (bad.search(q+'\n'+a) or a.count(chr(96)*3)%2 or 'TODO: implement' in a):return
    key=norm(q)
    if key in seen or norm(q)==norm(a):return
    clean=norm(a)
    if len(clean)>80 and clean in answers:return
    # Sayısal ikizleri ayır. Farklı fonksiyonlar için kod veya sınıf adlarını tut.
    shape=h(re.sub(r'\b\d+([,.]\d+)?\b','#',key))
    if shape in seenpair:return
    seenpair.add(shape);seen.add(key);answers.add(clean)
    rows.append(dict(cat=cat,src=p.name if p else 'Astra',id=str(i),profile='',messages=pair(q,a)))
def grab(cat,p,seq,limit):
    bucket=[]
    for i,x in enumerate(seq):
        if x:bucket.append((i,x))
    R.shuffle(bucket)
    n=len(rows)
    for i,(q,a) in bucket:
        add(cat,p,i,q,a)
        if len(rows)-n>=limit:break
    print(cat,len(rows)-n,flush=True)
for i,r in enumerate(old['train']):
    key=norm(query(r))
    assert key not in seen
    seen.add(key)
    rows.append(dict(r,src='Voxel3000',id=str(i)))
p=source('openai__gsm8k')
grab('gsm8k',p,((r['question'],re.sub(r'<<[^>]+>>','',r['answer']).replace('#### ','Answer: ')) for r in parquet(next(p.glob('main--train*')))),7400)
p=source('EleutherAI')
grab('ileri-matematik',p,((r['problem'],r['solution']) for f in sorted(p.glob('*train*.parquet')) for r in parquet(f) if '[asy]' not in r['problem']+r['solution'] and len(r['solution'])<2350 and 'boxed' in r['solution']),4300)
p=source('microsoft__orca')
grab('matematik',p,((r['question'],r['answer']) for r in __import__('itertools').islice(parquet(next(p.glob('*train*.parquet'))),50000) if 120<len(r['answer'])<1300 and len(r['question'])<450),4600)
p=source('allenai__ai2')
def science():
    for f in sorted(p.glob('*train*.parquet')):
        for r in parquet(f):
            options=dict(zip(r['choices']['label'],r['choices']['text']))
            if r['answerKey'] in options:
                yield r['question']+'\n'+'\n'.join(f'{k}) {v}' for k,v in options.items()),r['answerKey']+') '+options[r['answerKey']]
grab('genel-bilgi',p,science(),3100)
p=source('HuggingFaceTB__smoltalk')
repo[p.name]['license']='apache-2.0 (smol-constraints)'
grab('talimat',p,((r['messages'][0]['content'],r['messages'][1]['content']) for r in parquet(next(p.glob('*constraints*train*'))) if len(r['messages'])==2 and r['messages'][0]['role']=='user'),1900)
p=source('Neuratal')
grab('Türkçe',p,((r['conversations'][0]['content'],r['conversations'][1]['content']) for r in jsonl(next(p.glob('*.jsonl'))) if r['source']=='turkish_gpt4_instruct' and len(r['conversations'])==2 and not re.search('(?i)gpt|akisame|openai|\\[.*\\]|bugün|çevirmen',r['conversations'][0]['content']+r['conversations'][1]['content'])),4300)
p=source('nvidia__OpenCodeInstruct')
def tested():
    for r in parquet(next(p.glob('*parquet'))):
        try:
            if float(r['average_test_score'])!=1 or len(json.loads(r['unit_tests']))<3:continue
            if not all(s=='pass' for s in json.loads(r['tests_execution_status'])):continue
            if not r['output'] or len(r['output'])>3200:continue
            code=re.search(chr(96)*3+r'python\n(.*?)'+chr(96)*3,r['output'],re.S)
            if not code:continue
            ast.parse(code[1])
            yield r['input'],r['output']
        except (SyntaxError,TypeError,ValueError):continue
grab('Python-testli',p,tested(),5400)
p=source('google-research')
def mbpp():
    for r in parquet(next(p.glob('full--train*'))):
        try:ast.parse(r['code'])
        except SyntaxError:continue
        yield r['text']+'\nInclude these checks:\n'+'\n'.join(r['test_list']),chr(96)*3+'python\n'+r['code']+'\n'+'\n'.join(r['test_list'])+'\n'+chr(96)*3
grab('Python-birim',p,mbpp(),400)
p=source('ise-uiuc')
dev=collections.defaultdict(list)
for r in jsonl(next(p.glob('*jsonl'))):
    m=re.search(chr(96)*3+r'([a-z+#]+)\s*\n',r['solution'],re.I)
    if not m or len(r['solution'])>3000:continue
    lang=m[1].lower()
    if lang in ('csharp','cpp','typescript','java','javascript','sql') and '...' not in r['solution']:
        dev[lang].append((r['problem'],r['solution']))
for lang,amt in [('csharp',3000),('cpp',1900),('typescript',900),('java',950),('javascript',1200),('sql',70)]:
    grab(lang,p,dev[lang],amt)
p=source('giggiovpg__android')
def android():
    for r in jsonl(next(p.glob('qwandroid_sft*'))):
        if r['instruction_language']!='English' or r['compile_status']!='verified' or not r.get('code'):continue
        yield r['instruction'],chr(96)*3+'kotlin\n'+r['code'].strip()+'\n'+chr(96)*3
grab('Android-Compose',p,android(),2100)
p=source('giggiovpg__ornith')
grab('Android-Studio',p,((r['instruction']+'\n'+(r['input'] or ''),r['output']) for r in jsonl(next(p.glob('*.jsonl'))) if not re.search('(?i)deprecated|root device|android.permission.(READ_SMS|CALL_PHONE)',r['output'])),1200)
p=source('wrayy')
repo[p.name]['license']='CC BY 4.0 prose / MIT code'
def unity():
    for j in jsonl(next(p.glob('*messages*'))):
        ms=j['messages']
        if len(ms)!=2:continue
        q=ms[0]['content'].split('originally):')[-1].strip()
        yield 'Unity 6 C# — explain with an example: '+q,ms[1]['content']
grab('Unity-6',p,unity(),3100)
p=source('AdamCodd__unreal-engine-5-code')
def ue():
    targets=set('Engine Core CoreUObject GameplayAbilities NavigationSystem EnhancedInput AIModule UMG Slate PhysicsCore Niagara AnimationCore GameplayTasks AssetRegistry AudioMixer Networking GameplayTags LevelSequence Json JsonUtilities InputCore PhysicsCore'.split())
    items=[]
    for r in jsonl(next(p.glob('*.gz'))):
        key=r['className'];module=r['module']
        if module not in targets or not re.fullmatch(r'[AUFIE][A-Z]\w+(?:::\w+)?',key):continue
        path=r['headerPath'].replace('\\','/')
        parts=re.split(r'/(?:Public|Classes)/',path)
        if len(parts)!=2 or not re.fullmatch(r'[\w./]+\.h',parts[-1]):continue
        api=key.split('::')[0]
        if '::' in key and not (api.startswith(('U','A')) and key.split('::')[1].startswith(('Get','Set','Is','Add','Remove','On','Can','Play','Stop','Find','Create','Apply','Start'))):continue
        items.append((key,module,parts[-1]))
    R.shuffle(items)
    classes=collections.Counter()
    for key,module,hdr in items:
        api=key.split('::')[0]
        if classes[api]>=4:continue
        classes[api]+=1
        if '::' in key:
            q=R.choice([f'UE5 C++ projemde {key} kullanacağım. Hangi başlık ve modül gerekli?',f'{key} için UE5 modül adını ve include satırını yaz.',f'Unreal C++ derlemesinde {key} nereden geliyor? Modül ve başlığı göster.'])
        else:q=f'Unreal Engine 5 C++ için {api} tipinin modülünü ve include satırını belirt.'
        yield q,f'{api} için modül {module}.\n'+chr(96)*3+f'cpp\n#include "{hdr}"\n'+chr(96)*3
grab('Unreal-API',p,ue(),1400)

cache=D/'aday.jsonl'
with cache.open('w',encoding='utf8') as f:
    for r in rows:f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
(D/'kaynak.json').write_text(json.dumps(repo,ensure_ascii=False,indent=2),'utf8')
print('Aday',len(rows))
