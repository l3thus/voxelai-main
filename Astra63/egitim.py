# %% 1 · Paketi bağla
# İlk kullanımda TARAYICI seçeneği özgün ZIP dosyanı ister.
# DRIVE seçersen dosyayı önceden Drive ana dizinine kendin koy.
KAYNAK = "TARAYICI" # @param ["TARAYICI","DRIVE","YEREL"]
DRIVE_KAYDI = False # @param {type:"boolean"}
DENEME = False # @param {type:"boolean"}
DEVAM = False # @param {type:"boolean"}
import os,sys,zipfile,json,time,math,random,hashlib,shutil,subprocess,gzip,struct,collections
from pathlib import Path
from google.colab import files
import numpy as np
import torch
if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported() or torch.cuda.mem_get_info()[0]<32*2**30:
    raise RuntimeError("Temiz A100 oturumu ve en az 32 GiB boş GPU belleği gerekli.")
if shutil.disk_usage('/content').free<28*2**30:raise RuntimeError('Diskte en az 28 GiB boş alan gerekli.')
if KAYNAK=='DRIVE' or DRIVE_KAYDI:
    from google.colab import drive
    drive.mount('/content/drive')
disk=Path('/content/drive/MyDrive')
base_path=Path('/content')
bundle=(disk if KAYNAK=='DRIVE' else base_path)/'Astra_6_3.zip'
if KAYNAK=='TARAYICI' and not bundle.is_file():
    uploaded=files.upload()
    if len(uploaded)!=1:raise ValueError('Tek dosya seç. Astra_6_3.zip')
    bundle=Path(next(iter(uploaded)))
    del uploaded
if not bundle.is_file():raise FileNotFoundError(bundle)
with zipfile.ZipFile(bundle) as z:
    payload=z.read('token.bin.gz')
    idx=z.read('index.json')
bundle_id=hashlib.sha256(payload+idx).hexdigest()
assert bundle_id=='BUNDLE_DIGEST','Paket ve defter uyuşmuyor.'
index=json.loads(idx)
buf=gzip.decompress(payload)
del payload
ids=[];off=0
for cat,n,nt,split,origin in index:
    length=struct.unpack_from('<H',buf,off)[0];off+=2
    assert n==length and 1<=nt<n<=2048
    ids.append(np.frombuffer(buf,dtype='<i4',count=n,offset=off))
    off+=n*4
assert off==len(buf)
train=[i for i,r in enumerate(index) if r[3]=='train']
valid=[i for i,r in enumerate(index) if r[3]=='valid']
probe=[i for i,r in enumerate(index) if r[3]=='probe']
ground=[i for i,r in enumerate(index) if r[3]=='ground']
assert len(ground)==200 and len(train)==100000 and len(valid)==470 and len(probe)==45
rng=random.Random(630)
rng.shuffle(train)
rng.shuffle(valid)
if DENEME:train=train[:128]
# Benzer uzunlukta dizileri birlikte işle. Uzun örnekleri tek başına geçir.
steps=[]
for k in range(0,len(train),256):
    chunk=sorted(train[k:k+256],key=lambda i:len(ids[i]))
    steps.extend(chunk[j:j+16] for j in range(0,len(chunk),16))
rng.shuffle(steps)
schedule=hashlib.sha256(str(steps).encode()).hexdigest()
root=(disk if DRIVE_KAYDI else base_path)/('Astra63-deneme' if DENEME else 'Astra63-egitim')
root.mkdir(exist_ok=True)
last=root/'son.safetensors'
best=root/'en_iyi.safetensors'
if DEVAM and not last.exists():raise RuntimeError('Devam dosyası yok. Kayıt konumunu ve DENEME seçimini kontrol et.')
if not DEVAM and (last.exists() or best.exists()):raise RuntimeError('Bu konumda önceki çalışma var. DEVAM seç veya önce bu çalışma klasörünü yeniden adlandır.')
print(torch.cuda.get_device_name(),len(train),'eğitim,',len(steps),'güncelleme. Kayıt konumu',root)
# %% 2 · Sabitlenmiş paketler
subprocess.run([sys.executable,'-m','pip','install','-q','transformers==5.27.1','peft==0.22.0','accelerate==1.16.0','safetensors'],check=True)
# %% 3 · Temel model ve LoRA
import gc
from safetensors.torch import save_file,load_file
from safetensors import safe_open
from transformers import AutoTokenizer,Qwen3_5ForConditionalGeneration,set_seed
from peft import LoraConfig,get_peft_model
from tqdm.auto import tqdm
if 'model' in globals():raise RuntimeError('Model zaten yüklü. Temiz oturumla başla.')
MODEL='Qwen/Qwen3.5-9B'
REV='c202236235762e1c871ad0ccb60c8ee5ba337b9a'
set_seed(630)
tok=AutoTokenizer.from_pretrained(MODEL,revision=REV,trust_remote_code=False)
assert tok.eos_token_id==248046 and tok.pad_token_id==248044
base=Qwen3_5ForConditionalGeneration.from_pretrained(MODEL,revision=REV,dtype=torch.bfloat16,device_map={'':0},trust_remote_code=False,use_safetensors=True,attn_implementation='sdpa')
base.config.use_cache=False
targets=r".*language_model\.layers\.\d+\.(?:self_attn\.(?:q_proj|k_proj|v_proj|o_proj)|linear_attn\.(?:in_proj_qkv|out_proj))"
model=get_peft_model(base,LoraConfig(r=8,lora_alpha=16,lora_dropout=0.05,bias='none',target_modules=targets,task_type='CAUSAL_LM'))
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
model.print_trainable_parameters()
params={k:p for k,p in model.named_parameters() if p.requires_grad}
assert len(params)==160 and all('lora_' in k for k in params)
dev=model.get_input_embeddings().weight.device
LR=6e-6
opt=torch.optim.AdamW(list(params.values()),lr=LR,weight_decay=.01)
# %% 4 · Yalnızca asistan hedeflerini eğit
def batches(group):
    batch=[]
    for i in sorted(group,key=lambda i:len(ids[i])):
        if batch and (len(batch)>=4 or len(ids[i])*(len(batch)+1)>2048):
            yield batch
            batch=[]
        batch.append(i)
    if batch:yield batch
def arrays(batch):
    size=max(len(ids[i]) for i in batch)
    buf=np.full((len(batch),size),-1-tok.pad_token_id,dtype=np.int64)
    mask=np.zeros_like(buf)
    for j,i in enumerate(batch):
        buf[j,:len(ids[i])]=ids[i]
        mask[j,:len(ids[i])]=1
    targets=np.where(buf>=0,buf,-100)
    x=np.where(buf<0,-1-buf,buf)
    return torch.as_tensor(x,device=dev),torch.as_tensor(mask,device=dev),torch.as_tensor(targets,device=dev)
def losses(batch):
    x,mask,y=arrays(batch)
    # Her hedefi kendisinden bir önceki konumun logitiyle eşleştir.
    active=(y[:,1:]!=-100).any(dim=0).nonzero(as_tuple=True)[0]
    labels=y.index_select(1,active+1)
    pred=model(input_ids=x,attention_mask=mask,use_cache=False,logits_to_keep=active).logits
    assert pred.shape[:2]==labels.shape
    raw=torch.nn.functional.cross_entropy(pred.flatten(0,1).float(),labels.flatten(),ignore_index=-100,reduction='none')
    return raw.reshape_as(labels).sum(1)/(labels!=-100).sum(1).clamp_min(1)
@torch.no_grad()
def score(items):
    model.eval()
    vals=collections.defaultdict(list)
    for batch in batches(items):
        for i,v in zip(batch,losses(batch).tolist()):
            assert math.isfinite(v)
            vals[index[i][0]].append(v)
    return {'mean':sum(sum(g) for g in vals.values())/len(items),'n':len(items),
            'groups':{k:sum(g)/len(g) for k,g in vals.items()}}
@torch.no_grad()
def predict():
    model.eval();out=[]
    for i in tqdm(probe if not DENEME else probe[:3],desc='İlk yanıtlar'):
        arr=ids[i]
        start=int(np.flatnonzero(arr>=0)[0])
        x=torch.tensor((-arr[:start]-1).astype('int64'),device=dev)[None,:]
        generated=model.generate(input_ids=x,attention_mask=torch.ones_like(x),max_new_tokens=128,do_sample=False,use_cache=True,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)
        out.append(tok.decode(generated[0,start:].tolist()).split('<|im_end|>')[0].strip())
    return out
@torch.no_grad()
def grounding():
    model.eval()
    import re
    unknown={'metinde belirtilmiyor','bilgi yetersiz','kaynakta yok','belirsiz','not stated','unknown','insufficient information'}
    def norm(v):
        return ' '.join(v.strip().casefold().replace('i̇','i').strip('“”." ').split())
    result=[]
    subset=ground if not DENEME else [ground[j] for j in (0,50,100,150)]
    for i in tqdm(subset,desc='Kaynağa dayalı cevaplar'):
        row=ids[i]
        start=int(np.flatnonzero(row>=0)[0])
        ref=tok.decode(row[row >= 0].tolist()).split('<|im_end|>')[0].strip()
        x=torch.tensor((-row[:start]-1).astype('int64'),device=dev)[None,:]
        y=model.generate(input_ids=x,attention_mask=torch.ones_like(x),max_new_tokens=48,do_sample=False,use_cache=True,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)
        pred=tok.decode(y[0,start:].tolist()).split('<|im_end|>')[0].strip()
        result.append(dict(id=i,category=index[i][0],reference=ref,answer=pred,exact=norm(ref)==norm(pred),abstained=norm(pred) in unknown))
    stats={}
    for k in sorted({x['category'] for x in result}):
        group=[x for x in result if x['category']==k]
        stats[k]=dict(n=len(group),exact=sum(x['exact'] for x in group),abstained=sum(x['abstained'] for x in group))
    print(stats)
    return dict(summary=stats,items=result)
def save(path,full):
    tensors={'p.'+k:p.detach().cpu().contiguous() for k,p in params.items()}
    if full:
        for k,p in params.items():
            for key,v in opt.state[p].items():
                tensors[key+'.'+k]=v.detach().cpu().contiguous()
        tensors['cuda_rng']=torch.cuda.get_rng_state()
        tensors['cpu_rng']=torch.get_rng_state()
    tmp=path.with_suffix('.partial')
    save_file(tensors,str(tmp),metadata={'state':json.dumps(state,ensure_ascii=False)})
    os.replace(tmp,path)
@torch.no_grad()
def restore(path,full):
    with safe_open(str(path),framework='pt',device='cpu') as file:
        saved=json.loads(file.metadata()['state'])
    assert saved['data']==bundle_id and saved['schedule']==schedule and saved['revision']==REV
    tensors=load_file(str(path),device='cpu')
    for k,p in params.items():
        p.copy_(tensors['p.'+k])
        if full:
            opt.state[p]['step']=tensors['step.'+k]
            for j in ['exp_avg','exp_avg_sq']:opt.state[p][j]=tensors[j+'.'+k].to(p.device)
    if full:
        torch.set_rng_state(tensors['cpu_rng'])
        torch.cuda.set_rng_state(tensors['cuda_rng'])
    return saved
# %% 5 · Bellek ve doğruluk kontrolü
if 'started' in globals():raise RuntimeError('Eğitim zaten başlatıldı.')
model.eval()
with torch.no_grad():
    j=probe[0]
    x,mask,y=arrays([j])
    ref=model(input_ids=x,attention_mask=mask,labels=y,use_cache=False).loss.item()
    direct=losses([j]).item()
    assert abs(ref-direct)<0.08,(ref,direct)
model.train()
opt.zero_grad(set_to_none=True)
losses([max(train,key=lambda i:len(ids[i]))]).mean().backward()
assert torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True).item()>0
opt.zero_grad(set_to_none=True)
gc.collect()
torch.cuda.empty_cache()
panel=valid[:16 if DENEME else 96]
if DEVAM:
    state=restore(last,True)
    assert not state['best_step'] or best.exists()
else:
    state=dict(data=bundle_id,schedule=schedule,revision=REV,step=0,best_step=0,history=[],base_score=score(panel),
        initial=score(probe),before=predict(),ground_before=grounding(),samples=0)
print('Doğrulama kaybı',round(state['base_score']['mean'],4),'Son adım',state['step'])
# %% 6 · Eğitim, ara ölçümler ve devam kaydı
if 'started' in globals():raise RuntimeError('Eğitimi aynı oturumda yeniden başlatma. Kesildiyse devam kaydıyla temiz oturum aç.')
started=time.monotonic()
first=state['step']
total=len(steps)
warm=min(100,max(1,total//20))
def validate_step():
    val=score(panel)['mean']
    improved=not state['history'] or val<min(x['loss'] for x in state['history'])
    state['history'].append(dict(step=state['step'],loss=val,samples=state['samples']))
    if improved:
        state['best_step']=state['step']
        save(best,False)
    print('Örnek',state['samples'],'Doğrulama',round(val,4),'En iyi adım',state['best_step'])
    model.train()
model.train()
try:
    for n in tqdm(range(first,total),initial=first,total=total,desc='Astra 6.3'):
        k=n+1
        opt.param_groups[0]['lr']=LR*min(k/warm,1)*(.1+.9*(1+math.cos(math.pi*max(0,k-warm)/max(1,total-warm)))/2)
        opt.zero_grad(set_to_none=True)
        for batch in batches(steps[n]):
            l=losses(batch).sum()/len(steps[n])
            l.backward()
        torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True)
        opt.step()
        state['step']=k
        state['samples']+=len(steps[n])
        if k==first+10:
            print('Bu hızla kalan eğitim yaklaşık',round((time.monotonic()-started)*(total-k)/10/3600,2),'saat. Doğrulamalar hariç.')
        if k%250==0 or k==total or k==64:validate_step()
        if k%100==0 or k%250==0 or k==total or k in [10,64]:save(last,True)
except KeyboardInterrupt:
    print('Eğitim durduruldu. Son tamamlanmış devam kaydı',last)
    raise
opt.zero_grad(set_to_none=True)
# %% 7 · En iyi ek, bağımsız karşılaştırma ve indirme
assert state['step']==total and best.is_file()
chosen=restore(best,False)
final=score(probe)
val_final=score(valid if not DENEME else panel)
after=predict()
ground_after=grounding()
out=base_path/('astra63-'+str(int(time.time())))
out.mkdir()
model.save_pretrained(out,safe_serialization=True,save_embedding_layers=False)
assert (out/'adapter_model.safetensors').is_file()
examples=[]
for i,b,a in zip(probe,state['before'],after):
    y=ids[i];start=int(np.flatnonzero(y>=0)[0])
    prompt=tok.decode((-y[:start]-1).tolist()).split('<|im_start|>user\n')[-1].split('<|im_end|>')[0]
    reference=tok.decode(y[y >= 0].tolist()).split('<|im_end|>')[0].strip()
    examples.append(dict(context=[dict(role='user',content=prompt)],category=index[i][0],reference=reference,before=b,after=a))
result=dict(model=MODEL,revision=REV,seed=630,lr=LR,train_count=len(train),test_count=len(probe),selected_step=chosen['step'],
    selected_count=chosen['samples'],initial_loss=state['initial']['mean'],final_loss=final['mean'],initial=state['initial'],final=final,
    validation=val_final,ground_before=state['ground_before'],ground_after=ground_after,history=state['history'],dataset_sha256=bundle_id,examples=examples,peak_gpu_gib=round(torch.cuda.max_memory_allocated()/2**30,2))
(out/'karsilastirma.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
archive=shutil.make_archive(str(out),'zip',out)
if DRIVE_KAYDI:shutil.copy2(archive,root)
print('Kaynakta yok için doğru çekimserlik, metinde var için tam eşleşme sayısını karşılaştır. Eş anlamlı cevaplar farklı sayılabilir.')
print('Kontrol kaybı',round(result['initial_loss'],4),'→',round(result['final_loss'],4),'Seçilen adım',chosen['step'])
if min(x['loss'] for x in state['history'])>=state['base_score']['mean']:print('Doğrulama temel modelden iyi değil. Otomatik geçiş yapma.')
print(archive)
files.download(archive)


