# %% 1 · GPU ve paketler
import torch, shutil, sys, subprocess, os, json, time, random, math, gc
from pathlib import Path
if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported() or torch.cuda.mem_get_info()[0]<32*2**30:
    raise RuntimeError("A100 seç ve en az 32 GiB GPU belleğini boşalt. Gerekirse temiz oturum başlat.")
if shutil.disk_usage('.').free<26*2**30:raise RuntimeError("En az 26 GiB disk alanı gerekiyor.")
print(torch.cuda.get_device_name(),torch.__version__)
subprocess.run([sys.executable,'-m','pip','install','-q','transformers==5.27.1','peft==0.22.0','accelerate==1.16.0','safetensors'],check=True)
# %% 2 · Veriyi aç ve aynı Qwen sürümünü kullan
from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration, set_seed
from peft import LoraConfig, get_peft_model
from google.colab import files
from tqdm.auto import tqdm
MODEL='Qwen/Qwen3.5-9B'
REVISION='c202236235762e1c871ad0ccb60c8ee5ba337b9a'
set_seed(42)
tok=AutoTokenizer.from_pretrained(MODEL,revision=REVISION,trust_remote_code=False)
# DATA_HERE
# ENCODE_HERE
# %% 3 · LoRA ve değerlendirme
if 'model' in globals():raise RuntimeError('Model zaten açık. Yeni koşu için temiz bir çalışma zamanı seç.')
base=Qwen3_5ForConditionalGeneration.from_pretrained(MODEL,revision=REVISION,dtype=torch.bfloat16,device_map={'':0},trust_remote_code=False,use_safetensors=True,attn_implementation='sdpa')
base.config.use_cache=False
targets=r".*language_model\.layers\.\d+\.(?:self_attn\.(?:q_proj|k_proj|v_proj|o_proj)|linear_attn\.(?:in_proj_qkv|out_proj))"
model=get_peft_model(base,LoraConfig(r=8,lora_alpha=16,lora_dropout=0.05,bias='none',target_modules=targets,task_type='CAUSAL_LM'))
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
model.print_trainable_parameters()
params=[p for p in model.parameters() if p.requires_grad]
assert len(params)==160
device=model.get_input_embeddings().weight.device
def loss(row):
    ids,labels,_,_=row
    x=torch.tensor([ids],device=device)
    return model(input_ids=x,attention_mask=torch.ones_like(x),labels=torch.tensor([labels],device=device),use_cache=False).loss
@torch.no_grad()
def evaluate():
    model.eval()
    values={}
    for r in tqdm(test,desc='Kontrol'):
        v=loss(r).item()
        assert math.isfinite(v)
        values.setdefault(r[3],[]).append(v)
    return {k:sum(v)/len(v) for k,v in values.items()}
@torch.no_grad()
def answers():
    model.eval()
    out=[]
    for ids,labels,start,_ in tqdm(test,desc='İlk yanıtlar'):
        x=torch.tensor([ids[:start]],device=device)
        y=model.generate(input_ids=x,attention_mask=torch.ones_like(x),max_new_tokens=128,do_sample=False,use_cache=True,pad_token_id=tok.pad_token_id,eos_token_id=tok.eos_token_id)
        out.append(tok.decode(y[0,len(ids[:start]):],skip_special_tokens=False).split('<|im_end|>')[0].strip())
    return out
def mean(scores):return sum(scores.values())/len(scores)
# %% 4 · Bellek denemesi ve eğitim öncesi ölçüm
if 'started' in globals():raise RuntimeError('Eğitim başladı. Başlangıç ölçümünü tekrarlama.')
model.train()
model.zero_grad(set_to_none=True)
loss(max(train,key=lambda r:len(r[0]))).backward()
assert torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True).item()>0
model.zero_grad(set_to_none=True)
gc.collect()
torch.cuda.empty_cache()
initial=evaluate()
print('Başlangıç',initial)
before=answers()
# %% 5 · Tek tur, 375 güncelleme
if 'started' in globals():raise RuntimeError('Bu oturumda eğitim zaten başlatıldı. Tamamlandıysa son hücreye geç.')
assert len(before)==45
started=int(time.time())
output=Path('voxel-9b-'+str(started))
output.mkdir()
order=train.copy()
random.Random(42).shuffle(order)
lr=7e-6
opt=torch.optim.AdamW(params,lr=lr,weight_decay=0.01)
model.train()
losses=[]
for i in tqdm(range(0,len(order),8),desc='Eğitim'):
    k=i//8+1
    opt.param_groups[0]['lr']=lr*min(k/20,1)*(.1+.9*(1+math.cos(math.pi*max(0,k-20)/355))/2)
    opt.zero_grad(set_to_none=True)
    group=0.
    for row in order[i:i+8]:
        v=loss(row)/8
        if not torch.isfinite(v):raise RuntimeError('Kayıp geçersiz.')
        group+=v.item()
        v.backward()
    torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
    opt.step()
    losses.append(group)
    if k%75==0:
        model.save_pretrained(output,safe_serialization=True,save_embedding_layers=False)
        print(k*8,'/ 3000 • son 75 adım ortalaması',round(sum(losses[-75:])/75,4))
opt.zero_grad(set_to_none=True)
assert (output/'adapter_model.safetensors').is_file()
# %% 6 · Karşılaştırma ve ZIP
assert len(losses)==375
final=evaluate()
after=answers()
examples=[]
for r,enc,a,b in zip(data['test'],test,before,after):
    ids,_,start,_=enc
    target=tok.decode(ids[start:ids.index(tok.eos_token_id,start)],skip_special_tokens=False).strip()
    examples.append(dict(context=r['messages'][:1],reference=target,before=a,after=b,category=r['cat'],profile=r['profile']))
report=dict(model=MODEL,revision=REVISION,system=data['system'],seed=42,train_count=len(train),test_count=len(test),lr=lr,
    initial_loss=mean(initial),final_loss=mean(final),by_category_before=initial,by_category_after=final,
    peak_gpu_gib=round(torch.cuda.max_memory_allocated()/2**30,2),examples=examples,training_loss=losses)
(output/'karsilastirma.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
archive=shutil.make_archive(str(output),'zip',output)
print('Başlangıç',initial,'Son',final)
print('Kayıp',round(mean(initial),4),'→',round(mean(final),4),'Tepe bellek',report['peak_gpu_gib'],'GiB')
print(archive)
files.download(archive)

