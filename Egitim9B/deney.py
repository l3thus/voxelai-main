"""Bu dosya colab_hazirla.py tarafından hücrelere dönüştürülür."""
# %% # ## 2 · Konuşma biçimini doğrula | Önce yalnızca metni parçalayan küçük dosyalar indirilir. Modele önceki konuşma gösterilir. Eğitim puanı yalnız son asistan cevabından hesaplanır.
import json, math, random, time, os, gc
from pathlib import Path
import torch
if globals().get("DATASET"):
    import hashlib
    current=hashlib.sha256(json.dumps([train_rows,test_rows],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    if current!=DATASET:raise ValueError("Örnekler değişmiş. Yerel defteri yeniden hazırla.")
from transformers import AutoTokenizer, Qwen3_5ForConditionalGeneration, set_seed
from peft import get_peft_model, LoraConfig
os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
set_seed(42)
tok=AutoTokenizer.from_pretrained(MODEL,revision=REVISION,trust_remote_code=False)
def encode(ms):
    if len(ms)<2 or len(ms)%2 or any(m["role"]!=("assistant" if i%2 else "user")
                                  or not m["content"].strip() or "<|" in m["content"] for i,m in enumerate(ms)):
        raise ValueError("Konuşma sırasını ve özel karakterleri kontrol et.")
    past=[{"role":"system","content":SYSTEM}]+ms[:-1]
    prompt=tok.apply_chat_template(past,tokenize=False,add_generation_prompt=True,enable_thinking=False)
    x=tok.encode(prompt,add_special_tokens=False)
    y=tok.encode(ms[-1]["content"],add_special_tokens=False)+[tok.eos_token_id]
    if len(x)+len(y)>1024:raise ValueError("Örnek 1024 token sınırını aştı. Kısalt veya böl.")
    return x,y
train=[encode(ms) for ms in train_rows]
test=[encode(ms) for ms in test_rows]
if not train or not test or len({tuple(x) for x,y in train+test})!=len(train)+len(test):
    raise ValueError("Boş küme veya yinelenen soru bulundu.")
print("En uzun örnek",max(len(x)+len(y) for x,y in train+test),"token")
print("İlk hedef yanıt",tok.decode(train[0][1],skip_special_tokens=True))

# %% # ## 3 · Modeli ve LoRA katmanlarını aç | Bu hücre yaklaşık 19 GB model ağırlığı indirir. Ana ağırlıklar sabit kalır. Yalnızca dil katmanlarında küçük ek ağırlıklar güncellenir.
base=Qwen3_5ForConditionalGeneration.from_pretrained(
    MODEL,revision=REVISION,dtype=torch.bfloat16,device_map={"":0},
    trust_remote_code=False,use_safetensors=True,attn_implementation="sdpa")
base.config.use_cache=False
targets=r".*language_model\.layers\.\d+\.(?:self_attn\.(?:q_proj|k_proj|v_proj|o_proj)|linear_attn\.(?:in_proj_qkv|out_proj))"
adapter_config=LoraConfig(r=8,lora_alpha=16,lora_dropout=0.05,bias="none",
                          target_modules=targets,task_type="CAUSAL_LM")
model=get_peft_model(base,adapter_config)
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":False})
model.print_trainable_parameters()
params=[p for p in model.parameters() if p.requires_grad]
assert params and all("lora_" in n and "language_model." in n for n,p in model.named_parameters() if p.requires_grad)
device=model.get_input_embeddings().weight.device
def loss(row):
    x,y=row
    ids=torch.tensor([x+y],device=device)
    labels=torch.tensor([[-100]*len(x)+y],device=device)
    return model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels,use_cache=False).loss
@torch.no_grad()
def score():
    model.eval()
    return sum(loss(row).item() for row in test)/len(test)
@torch.no_grad()
def answers():
    model.eval()
    out=[]
    for x,y in test:
        ids=torch.tensor([x],device=device)
        generated=model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=144,
            do_sample=False,use_cache=True,pad_token_id=tok.eos_token_id,eos_token_id=tok.eos_token_id)
        out.append(tok.decode(generated[0,len(x):],skip_special_tokens=True).strip())
    return out

# %% # ## 4 · Eğitimsiz sonuç ve tek örneklik deneme | Önce yanıtları kaydet. Bir örnekte geri yayılımı dene. Bu hücre ağırlıkları değiştirmez.
if "started" in globals():
    raise RuntimeError("Yeni bir karşılaştırma için önce çalışma zamanını yeniden başlat.")
model.train()
model.zero_grad(set_to_none=True)
probe=loss(max(train,key=lambda row:len(row[0])+len(row[1])))
if not torch.isfinite(probe):raise RuntimeError("İlk kayıp geçersiz.")
probe.backward()
norm=torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True).item()
if norm<=0:raise RuntimeError("LoRA katmanları gradyan almıyor.")
model.zero_grad(set_to_none=True)
del probe
gc.collect()
torch.cuda.empty_cache()
initial=score()
before=answers()
print("Başlangıç kaybı",round(initial,4),"• tepe GPU belleği",round(torch.cuda.max_memory_allocated()/2**30,2),"GiB")
print(test_rows[0][-2]["content"],"\n",before[0])

# %% # ## 5 · İlk eğitim turu | Bu hücrede tek tur eğitim yapılır. Aynı hücreyi tekrar çalıştırmak ikinci bir tur başlatmaz. Önceki yanıtlar ve sınama kaybı karşılaştırma için saklanır.
if "started" in globals():raise RuntimeError("Bu oturumda eğitim başlatıldı. Tekrar eğitim için yeni oturum aç.")
assert len(before)==len(test) and math.isfinite(initial)
started=time.time()
lr=5e-5
opt=torch.optim.AdamW(params,lr=lr,weight_decay=0.01)
order=train.copy()
random.Random(42).shuffle(order)
model.train()
for i in range(0,len(order),4):
    group=order[i:i+4]
    opt.zero_grad(set_to_none=True)
    group_loss=0.
    for row in group:
        one=loss(row)
        if not torch.isfinite(one):raise RuntimeError("Kayıp geçersiz. Eğitim durdu.")
        group_loss+=one.item()/len(group)
        (one/len(group)).backward()
    torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
    opt.step()
    print(i+len(group),"/",len(order),"• kayıp",round(group_loss,4))
opt.zero_grad(set_to_none=True)
output=Path("voxel-9b-"+str(int(started)))
output.mkdir(exist_ok=False)
model.save_pretrained(output,safe_serialization=True,save_embedding_layers=False)
assert (output/"adapter_model.safetensors").is_file()
print("Ek ağırlıklar hazır",output)

# %% # ## 6 · Karşılaştır ve indir | Yanıtları tek tek karşılaştır. ZIP içinde küçük LoRA eki, yapılandırma ve ölçüm raporu bulunur. Asıl 9B ağırlıkları bu arşive girmez.
import shutil
from google.colab import files
final=score()
after=answers()
report=dict(model=MODEL,revision=REVISION,dataset=DATASET,system=SYSTEM,seed=42,lr=lr,train_count=len(train),test_count=len(test),
            initial_loss=initial,final_loss=final,examples=[])
for i,(ms,a,b) in enumerate(zip(test_rows,before,after),1):
    report["examples"].append(dict(context=ms[:-1],reference=ms[-1]["content"],before=a,after=b))
    print("\n",i,ms[-2]["content"],"\nÖnce •",a,"\nSonra •",b,"\nÖrnek yanıt •",ms[-1]["content"])
print("\nSınama kaybı",round(initial,4),"→",round(final,4))
(output/"karsilastirma.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
archive=shutil.make_archive(str(output),"zip",output)
files.download(archive)
