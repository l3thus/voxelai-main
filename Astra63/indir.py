import requests,concurrent.futures,json,pathlib,sys,hashlib
D=pathlib.Path('veri/astra63')
choices={
'openai':['main/train-'],'EleutherAI':['/train-'],'google-research-datasets':['full/train-'],
'giggiovpg__android':['qwandroid_sft'],'giggiovpg__ornith':['ornith_dataset'],
'MehdiFe':['train/data-'],'wrayy':['data/exports/messages','LICENSE','PROVENANCE'],
'AdamCodd__unreal-engine-5-code':['unreal-engine-5-code-dataset'],
'microsoft__orca':['data/train-'],'HuggingFaceTB':['data/smol-constraints/train-','data/everyday-conversations/train-'],
'vishnuOI':['data/train.jsonl']}
choices.update({'ise-uiuc':['data-oss_'],'nvidia__OpenCodeInstruct':['data/train-00000-of-00050.parquet'],
                'allenai__ai2_arc':['/train-'],'Neuratal':['data/akisame_train.jsonl'],
                'nampdn-ai':['part_1_200000.parquet'],'OpenAssistant':['2023-04-12_oasst_ready.trees.jsonl.gz']})
if 'grounded' in sys.argv:
    choices={'hayriyigit':['/train-','manifest.json'],'rajpurkar':['/train-'],'google__boolq':['/train-'],'hotpotqa':['distractor/train-00000']}
def fetch(t):
    root,d,f=t
    name=f['rfilename']
    dest=root/name.replace('/','--')
    try:
        if not dest.exists():
            url='https://huggingface.co/datasets/'+d['id']+'/resolve/'+d['sha']+'/'+name
            r=requests.get(url,timeout=80)
            r.raise_for_status()
            assert len(r.content)==f['size']
            if f.get('lfs'):assert hashlib.sha256(r.content).hexdigest()==f['lfs']['sha256']
            dest.write_bytes(r.content)
    except Exception as e:print(root.name,name,str(e)[:80],flush=True)
jobs=[]
for p in D.glob('*/meta.json'):
    for prefix,keys in choices.items():
        if p.parent.name.startswith(prefix):
            meta=json.loads(p.read_text('utf8'))
            jobs.extend((p.parent,meta,f) for f in meta['siblings'] if f['rfilename']=='README.md' or any(k in f['rfilename'] for k in keys))
with concurrent.futures.ThreadPoolExecutor(5) as ex:list(ex.map(fetch,jobs))
print('Kaynak dosyaları',len(jobs))

