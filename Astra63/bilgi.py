from pathlib import Path
import requests,json,sys,concurrent.futures
D=Path('veri/astra63')
def lookup(ds):
    try:
        r=requests.get('https://huggingface.co/api/datasets/'+ds,params={'blobs':'true'},timeout=20)
        r.raise_for_status();d=r.json(); p=D/ds.replace('/','__');p.mkdir(exist_ok=True)
        (p/'meta.json').write_text(json.dumps(d),'utf8')
        files=[x for x in d['siblings'] if x['rfilename'].endswith(('.parquet','.jsonl','.csv','.json','.gz','.zip','.jsonl.zst'))]
        print(ds,d['downloads'],str((d.get('cardData') or {}).get('license')),len(files),[(x['rfilename'],round((x.get('size') or 0)/1e6,1)) for x in files[:3]])
    except Exception as e:print(ds,str(e)[:100])
with concurrent.futures.ThreadPoolExecutor(6) as pool:list(pool.map(lookup,sys.argv[1:]))

