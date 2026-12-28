import requests,concurrent.futures,json,sys,pathlib
d=pathlib.Path('veri/astra63')
def load(q):
    try:
        r=requests.get('https://huggingface.co/api/datasets',params=dict(search=q,sort='downloads',direction=-1,limit=25),timeout=15)
        r.raise_for_status();data=r.json()
        (d/(q.replace('/','_')+'.json')).write_text(json.dumps(data),encoding='utf8')
        print(q,'  '.join('%s %s %s'%(a['id'],a.get('downloads'),','.join(t[8:] for t in a.get('tags',[]) if t.startswith('license:'))) for a in data[:5]))
    except Exception as err:print(str(err)[:110])
with concurrent.futures.ThreadPoolExecutor(5) as ex:list(ex.map(load,sys.argv[1:]))

