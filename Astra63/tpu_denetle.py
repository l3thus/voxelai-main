"""Küçük rastgele Qwen3.5 modeliyle iki defteri CPU üzerinde karşılaştır. TPU donanım testi değildir."""
from pathlib import Path
import os,sys,random,json,collections,math,struct,gzip,hashlib,tempfile,zipfile,gc,shutil,time
from types import SimpleNamespace
os.environ['CUDA_VISIBLE_DEVICES']=''
import torch,numpy as np
from transformers import Qwen3_5Config,Qwen3_5ForConditionalGeneration
from peft import LoraConfig,get_peft_model,PeftModel
from safetensors import safe_open
from safetensors.torch import save_file,load_file
from tqdm.auto import tqdm as real_tqdm
from functools import partial
tqdm=partial(real_tqdm,disable=True)
torch.set_num_threads(3)
torch.manual_seed(630)
A=Path(__file__).resolve().parent
def code(nb):
    return [''.join(c['source']) for c in nb['cells']]
with zipfile.ZipFile(A/'Astra_6_3.zip') as z:
    gpu=code(json.loads(z.read('Astra_6_3.ipynb')))
    idx=z.read('index.json')
    payload=z.read('token.bin.gz')
nb=json.loads((A/'Astra_6_3_TPU_v6e_1.ipynb').read_text('utf8'))
tpu=code(nb)
for k in range(2,15,2): compile(tpu[k],str(k),'exec')
assert nb['metadata']['accelerator']=='TPU'
assert gpu[2][gpu[2].index('bundle_id='):gpu[2].index('root=(disk')]==tpu[4][tpu[4].index('bundle_id='):tpu[4].index('root=(disk')]
assert gpu[8].split('def arrays')[0] in tpu[8]
assert gpu[6].split('targets=')[1].split('model.gradient_checkpointing_enable')[0].strip() in tpu[6]
for DENEME in (True,False):
    exec(tpu[4][tpu[4].index('bundle_id='):tpu[4].index('root=(disk')].replace('del payload',''))
    assert len(steps)==(8 if DENEME else 6250)
assert schedule=='d9ea5128faa12b5c940a50925ced3da6ba531f4e656c97aec5fba89ff75024e3'
dev=torch.device('cpu')
torch_xla=SimpleNamespace(sync=lambda **kw:None)
xm=SimpleNamespace(set_rng_state=lambda seed:None,get_rng_state=lambda:630)
tok=SimpleNamespace(pad_token_id=0,eos_token_id=2,decode=lambda ids:' '.join(map(str,ids)))
exec(tpu[8])
print('Veri',len(train),'güncelleme',len(steps),'hedef genişlikleri',widths,flush=True)
seen=correct=0
counts=collections.Counter()
for items in [*steps,valid,probe]:
    for batch in batches(items):
        x,m,a,y=arrays(batch)
        counts[tuple(x.size())]+=1
        for j,i in enumerate(batch):
            row=ids[i].astype(np.int64)
            p=np.flatnonzero(row>=0)
            assert np.array_equal(a[j,:len(p)].numpy()+1,p)
            assert np.array_equal(y[j,:len(p)].numpy(),row[p])
            assert np.array_equal(x[j,:len(row)].numpy(),np.where(row<0,-1-row,row))
            assert m[j].sum().item()==len(row)
            seen+=1
            correct+=len(p)
        assert int((y!=-100).sum())==sum(index[i][2] for i in batch)
assert seen==100515
print('Tüm etiketler eşleşti',seen,correct,counts,flush=True)
tiny=(A/'denetle.py').read_text('utf8')
exec(tiny[tiny.index('cfg=Qwen'):tiny.index('tok=SimpleNamespace')])
ids=[np.where(y<0,-1-((-y-1)%510),y%510).astype(np.int32) for y in ids[:52]]
REV='test';MODEL='test';chip='cpu';DRIVE_KAYDI=False
xla_checkpoint=partial(torch.utils.checkpoint.checkpoint,use_reentrant=True)
exec(tpu[6][tpu[6].index('base.config.use_cache'):].replace('from torch_xla.utils.checkpoint import checkpoint as xla_checkpoint','').replace('len(params)==160','len(params)==12').replace('5898240','sum(p.numel() for p in params.values())'))
model.eval()
g=globals().copy()
exec(gpu[8],g)
with torch.no_grad():
    for batch in ([2,5,7,8],[0],[11,15],[9,17,23]):
        a=losses(batch)
        b=g['losses'](batch)
        assert torch.allclose(a[:len(batch)],b,atol=.02,rtol=.001),(a,b)
        assert torch.count_nonzero(a[len(batch):])==0
        print('Kayıp farkı',float((a[:len(batch)]-b).abs().max()))
probe=[0,2,5]
ground=[1,3,4,7]
pred=greedy(probe,3,'test')
g.update(probe=probe,DENEME=False)
exec(gpu[8].replace('max_new_tokens=128','max_new_tokens=3'),g)
gen=g['predict']()
print('Açgözlü seçim',pred,gen)
assert all(a.split()[:1]==b.split()[:1] for a,b in zip(pred,gen))
train=list(range(16));valid=[3,5];DENEME=False;DEVAM=False
steps=[train]
class DummyDownload:
    def download(self,fn):
        with zipfile.ZipFile(fn) as z:
            assert {'adapter_model.safetensors','adapter_config.json','karsilastirma.json'}<=set(z.namelist())
files=DummyDownload()
with tempfile.TemporaryDirectory() as tmp:
    root=base_path=Path(tmp)
    last=root/'son.safetensors'
    best=root/'en_iyi.safetensors'
    exec(tpu[8].replace('else probe[:3],128','else probe[:3],2').replace('greedy(subset,48','greedy(subset,2'))
    exec(tpu[10])
    exec(tpu[12])
    assert all(opt.state[p]['step']==1 for p in params.values())
    old={k:p.detach().clone() for k,p in params.items()}
    with torch.no_grad():
        for p in params.values():p.zero_()
    saved=restore(last,True)
    assert all(torch.equal(old[k],p) for k,p in params.items()) and saved['step']==1
    exec(tpu[14].replace('5898240','sum(p.numel() for p in params.values())'))
    exported=load_file(str(out/'adapter_model.safetensors'))
    assert len(exported)==len(params)
    assert all(torch.equal(exported[k.replace('.default.', '.')],v) for k,v in old.items())
    print('LoRA güncelleme, devam ve ZIP testi geçti.')

