from pathlib import Path
# İlk 49.793 satır doğrulandı. Aynı ayırıcı ve maske ile yeni örnekleri işle.
exec((Path(__file__).parent/'hazirla.py').read_text('utf8').split('index=check(iter(pipeline()))')[0])
import shutil
base=O;O=D/'ekpaket';O.mkdir(exist_ok=True)
def extra():
    used=set()
    with gzip.open(base/'ornekler.jsonl.gz','rt',encoding='utf8') as f:
        for line in f:used.add(norm(json.loads(line)))
    for r in chain(records(D/'kanit.jsonl'),records(D/'ek.jsonl')):
        if norm(r) in used:continue
        used.add(norm(r))
        yield r
index=check(iter(extra()))
final=A/'Astra_6_3'
final.mkdir(exist_ok=True)
oldidx=json.loads((base/'index.json').read_text('utf8'))
n=sum(z[3]=='train' for z in oldidx)
merged=oldidx.copy()
with gzip.open(final/'ornekler.jsonl.gz','wb',compresslevel=3) as logs,gzip.open(final/'token.bin.gz','wb',compresslevel=3) as data:
    with gzip.open(base/'ornekler.jsonl.gz','rb') as f:shutil.copyfileobj(f,logs)
    with gzip.open(base/'token.bin.gz','rb') as f:shutil.copyfileobj(f,data)
    with gzip.open(O/'ornekler.jsonl.gz','rb') as samples,gzip.open(O/'token.bin.gz','rb') as tokens:
        for item,line in zip(index,samples,strict=True):
            block=tokens.read(2+4*item[1])
            if item[3]=='train':
                if n>=100000:continue
                n+=1
            merged.append(item);logs.write(line);data.write(block)
        assert not tokens.read(1)
assert n==100000,n
print(collections.Counter(r[3] for r in merged),sum(r[1] for r in merged if r[3]=='train'))
shutil.copyfile(base/'sablon.json',final/'sablon.json')
shutil.copytree(base/'Kaynaklar',final/'Kaynaklar',dirs_exist_ok=True)
(final/'index.json').write_text(json.dumps(merged,separators=(',',':'),ensure_ascii=False),'utf8')

