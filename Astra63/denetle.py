"""CPU üzerinde küçük, rastgele Qwen modeliyle kayıp, güncelleme ve yeniden yükleme testi."""
from pathlib import Path
import os,sys,random,json,collections,math,struct,gzip,hashlib,tempfile
os.environ['CUDA_VISIBLE_DEVICES']=''
import torch,numpy as np
from transformers import Qwen3_5Config,Qwen3_5ForConditionalGeneration,AutoTokenizer
from peft import LoraConfig,get_peft_model
from safetensors import safe_open
from safetensors.torch import save_file,load_file
from types import SimpleNamespace
A=Path(__file__).parent
src=(A/'egitim.py').read_text('utf8')
parts=src.split('# %% ')[1:]
for c in parts:compile(c.split('\n',1)[1],'<cell>','exec')
d=A/'Astra_6_3'
idx=(d/'index.json').read_bytes()
payload=(d/'token.bin.gz').read_bytes()
bundle_id=hashlib.sha256(payload+idx).hexdigest()
DENEME=False
exec(src[src.index('index=json.loads'):src.index('root=(disk')])
print('records',len(ids),'updates',len(steps))
torch.set_num_threads(3)
tok=AutoTokenizer.from_pretrained('veri/voxel_tokenizer',local_files_only=True)
cfg=Qwen3_5Config.from_pretrained('veri/voxel_tokenizer',local_files_only=True)
cfg.text_config.update(dict(hidden_size=64,intermediate_size=128,num_hidden_layers=2,num_attention_heads=4,num_key_value_heads=2,head_dim=16,linear_num_key_heads=2,linear_num_value_heads=4,linear_key_head_dim=16,linear_value_head_dim=16,layer_types=['linear_attention','full_attention'],vocab_size=512,tie_word_embeddings=False))
cfg.vision_config.update(dict(hidden_size=64,intermediate_size=128,num_heads=4,depth=1,out_hidden_size=64,deepstack_visual_indexes=[]))
cfg.tie_word_embeddings=False
base=Qwen3_5ForConditionalGeneration(cfg).to(dtype=torch.bfloat16)
tok=SimpleNamespace(pad_token_id=0,eos_token_id=2)
for j in range(len(ids)):
    raw=ids[j]
    assert (raw>=0).sum()==index[j][2] and raw[-2]==248046
ids=[np.where(y<0,-1-((-y-1)%510),y%510).astype(np.int32) for y in ids[:52]]
exec(src[src.index('base.config.use_cache'):src.index('# %% 5')].replace('assert len(params)==160','assert len(params)==12').replace("torch.cuda.get_rng_state()", "torch.get_rng_state()").replace("torch.cuda.set_rng_state(tensors['cuda_rng'])","pass"))
model.eval()
with torch.no_grad():
    a=losses([2,5,7,8])
    for i,j in enumerate([2,5,7,8]):
        x,m,y=arrays([j]);b=model(input_ids=x,attention_mask=m,labels=y,use_cache=False).loss
        assert abs(float(a[i]-b))<.08,(a,b)
print('loss check ok')
model.train();losses([1,2]).mean().backward();opt.step();opt.zero_grad()
REV='test'
state=dict(data=bundle_id,schedule=schedule,revision=REV)
with tempfile.TemporaryDirectory() as td:
    path=Path(td)/'state.safetensors'
    save(path,True)
    old=next(iter(params.values())).detach().clone()
    with torch.no_grad():next(iter(params.values())).zero_()
    restore(path,True)
    assert torch.equal(old,next(iter(params.values())))
    losses([4]).mean().backward();opt.step()
print('checkpoint ok')



