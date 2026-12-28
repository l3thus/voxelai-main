from pathlib import Path
import json,shutil,requests
D=Path('veri/astra63')
O=Path('Astra63/Paket/Kaynaklar')
O.mkdir(exist_ok=True)
data=json.loads((D/'kaynak.json').read_text('utf8'))
for k,a in data.items():
    f=D/k
    to=O/k;to.mkdir(exist_ok=True)
    for p in ('README.md','LICENSE','LICENSE-CODE','PROVENANCE.md'):
        if (f/p).is_file():shutil.copyfile(f/p,to/p)
    meta=json.loads((f/'meta.json').read_text('utf8'))
    a['files']=[{'path':x['rfilename'],'sha256':x.get('lfs',{}).get('sha256')} for x in meta['siblings'] if x['rfilename']!='README.md' and (f/x['rfilename'].replace('/','--')).exists()]
(O/'kaynaklar.json').write_text(json.dumps(data,indent=2,ensure_ascii=False),'utf8')
for key in ['Apache-2.0','MIT','CC-BY-4.0','CC-BY-SA-4.0']:
    r=requests.get('https://raw.githubusercontent.com/spdx/license-list-data/main/text/'+key+'.txt',timeout=20)
    r.raise_for_status()
    (O/(key+'.txt')).write_bytes(r.content)

