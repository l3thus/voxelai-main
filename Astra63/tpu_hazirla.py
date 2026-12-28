"""Astra 6.3 NVIDIA defterini ve özgün veri ZIP'ini değiştirmeden tek TPU kopyası üret."""
from pathlib import Path
import json,hashlib,zipfile
A=Path(__file__).resolve().parent
target=A/'Astra_6_3_TPU_v6e_1.ipynb'
with zipfile.ZipFile(A/'Astra_6_3.zip') as z:
    nb=json.loads(z.read('Astra_6_3.ipynb'))
    digest=hashlib.sha256(z.read('token.bin.gz')+z.read('index.json')).hexdigest()
cells=nb['cells']
assert len(cells)==16 and digest in ''.join(cells[2]['source'])
nb['metadata'].update(accelerator='TPU',colab={'name':target.name,'tpuType':'v6e-1'})
def put(k,s):
    cells[k]['source']=s.strip().splitlines(True)
    if cells[k]['cell_type']=='code':
        compile(s.strip(),cells[k]['id'],'exec')
        cells[k].update(execution_count=None,outputs=[])
def get(k):
    return ''.join(cells[k]['source'])
def replace(k,old,new):
    assert get(k).count(old)==1,(k,old)
    put(k,get(k).replace(old,new))
def section(k,start,end,new):
    s=get(k)
    a=s.index(start)
    put(k,s[:a]+new.rstrip()+'\n'+s[s.index(end,a):])

put(0,'''# Astra 6.3 · 100K · Tek TPU v6e-1
1. Colab’da temiz bir **v6e-1 TPU** çalışma zamanı seç. Kurulumdan sonra yeniden başlatma istenirse oturumu yeniden başlat ve ilk hücreden devam et.
2. İkinci kod hücresinde **KAYNAK** seç. **TARAYICI** ile orijinal **Astra_6_3.zip** dosyasını seç. **DRIVE** dosyayı Drive ana klasöründe, **YEREL** ise /content altında arar. ZIP’i açman gerekmez.
3. **DENEME** 128 örnekle 8 güncelleme yapar. Tam eğitimde kapalı tut. Tam koşu tek turda 100.000 örnek ve 6.250 güncellemedir. Qwen3.5-9B, BF16, LoRA, eğitim sırası ve değerlendirmeler NVIDIA defteriyle aynıdır. Donanımın kayan nokta işlemleri ve dropout nedeniyle sayısal sonuçlar değişebilir.
4. **DRIVE_KAYDI** kapalıysa oturum silindiğinde ara kayıtlar kaybolur. Açarsan kayıtlar Drive’a yazılır. İlk ara kayıt 10. güncellemede, denemede 8. güncellemede alınır. **DEVAM** için aynı TPU klasörünü, DENEME ve DRIVE_KAYDI seçimlerini kullan. NVIDIA ara kayıtları ayrı kalır.
5. İlk XLA derlemeleri uzun sürebilir. Eğitim öncesinde en uzun eğitim örneğiyle geri yayılım denenir. Hata olursa o hücrede dur. Son hücre en iyi LoRA ekini ve karşılaştırma raporunu ZIP olarak indirir.
6. Çalışma Colab kotası tüketebilir. Durdurmak için hücreyi kes. Çıktı ve gerekli kayıtları sakladıktan sonra çalışma zamanının bağlantısını kesip sil.''')
gpu_data=get(2)
put(1,'## 1 · PyTorch ve tek TPU çalışma ortamı')
put(2,'''import os,sys,subprocess,importlib.metadata as metadata
os.environ['PJRT_DEVICE']='TPU'
if not (3,10)<=sys.version_info[:2]<=(3,13):
    raise RuntimeError("Bu PyTorch/XLA sürümü için Python 3.10–3.13 kullanan bir Colab çalışma zamanı seç.")
def version(name):
    try: return metadata.version(name)
    except metadata.PackageNotFoundError: return None
def pip_install(*packages):
    subprocess.run([sys.executable,'-m','pip','install','-q',*packages],check=True)
wanted={'torch':'2.9.0+cpu','torchvision':'0.24.0+cpu','torchaudio':'2.9.0+cpu',
        'torch_xla':'2.9.0','libtpu':'0.0.21','transformers':'5.27.1','peft':'0.22.0','accelerate':'1.16.0'}
was_loaded=any(n in sys.modules for n in (*wanted,'jax','jaxlib','tensorflow'))
change={n for n,v in wanted.items() if version(n)!=v}
# CPU derlemesi CUDA bağımlılıklarını kaldırır. Model PyTorch/XLA üzerinden TPU'ya taşınır.
if change.intersection(('torch','torchvision','torchaudio')):
    pip_install('--index-url','https://download.pytorch.org/whl/cpu',
                'torch==2.9.0+cpu','torchvision==0.24.0+cpu','torchaudio==2.9.0+cpu')
if change or version('safetensors') is None:
    pip_install('torch==2.9.0+cpu','torch_xla[tpu]==2.9.0','libtpu==0.0.21',
                'transformers==5.27.1','peft==0.22.0','accelerate==1.16.0','safetensors')
if was_loaded and change:
    raise RuntimeError('Kurulum tamamlandı. Oturumu yeniden başlat, ardından ilk hücreden yeniden çalıştır.')
import torch,torch_xla
import torch_xla.core.xla_model as xm
import torch_xla.runtime as xr
if torch.__version__!=wanted['torch'] or torch_xla.__version__.split('+')[0]!='2.9.0':
    raise RuntimeError('Eski PyTorch bellekte kaldı. Oturumu yeniden başlatıp ilk hücreden ilerle.')
dev=torch_xla.device()
if dev.type!='xla' or xr.device_type()!='TPU' or xr.global_runtime_device_count()!=1:
    raise RuntimeError('Tek TPU gerekli. Çalışma zamanı türünden v6e-1 TPU seç.')
chip=str(xr.global_runtime_device_attributes()[0].get('device_kind','TPU'))
check=torch.ones((8,8),dtype=torch.bfloat16,device=dev)
assert (check@check)[0,0].item()==8
del check
print(chip,dev,'· PyTorch',torch.__version__,'· XLA',torch_xla.__version__)''')
put(3,'## 2 · Paketi bağla')
put(4,gpu_data)
section(4,'import torch\nif not torch.cuda','if shutil.disk_usage',"""if 'dev' not in globals() or dev.type!='xla':
    raise RuntimeError('İlk hücrede TPU bağlantısını doğrula.')""")
replace(4,"('Astra63-deneme' if DENEME else 'Astra63-egitim')","('Astra63-deneme-tpu-v6e1' if DENEME else 'Astra63-egitim-tpu-v6e1')")
replace(4,'torch.cuda.get_device_name()','chip')
replace(6,"device_map={'':0}","device_map={'':'cpu'}")
replace(6,"model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})",'''# XLA'nın kontrol noktası işlevi yeniden hesaplama sırasında TPU dropout durumunu da korur.
from torch_xla.utils.checkpoint import checkpoint as xla_checkpoint
model.to(dev)
torch_xla.sync(wait=True)
xm.set_rng_state(630)
model.activation_checkpointing_enable(activation_checkpointing_kwargs={'use_reentrant':True})
layers=base.model.language_model.layers
for layer in layers:
    assert layer.gradient_checkpointing
    layer._gradient_checkpointing_func=xla_checkpoint
gc.collect()''')
replace(6,'dev=model.get_input_embeddings().weight.device',"""assert model.get_input_embeddings().weight.device==dev
assert sum(p.numel() for p in params.values())==5898240 and all(p.device==dev for p in params.values())""")
replace(6,'weight_decay=.01)','weight_decay=.01,foreach=False,fused=False)')


section(8,'def arrays(batch):','@torch.no_grad()\ndef score', '''# GPU ile aynı mikro gruplar. TPU'da derleme sayısını sınırlamak için yalnızca sağa dolgu eklenir.
SHAPES=((4,512),(3,704),(2,1024),(1,1536),(1,2048))
def shape_for(count,length):
    return next((b,t) for b,t in SHAPES if count<=b and length<=t)
# Yalnızca gerçek yanıt konumları için logit hesapla. Her boyun üst sınırı aynı paketten gelir.
widths={t:32*((max(r[2] for r in index if r[1]<=t)+31)//32) for _,t in SHAPES}
def arrays(batch):
    size=max(len(ids[i]) for i in batch)
    b,t=shape_for(len(batch),size)
    x=np.full((b,t),tok.pad_token_id,dtype=np.int64)
    mask=np.zeros_like(x)
    mask[:,0]=1  # Dolgu satırında tümü maskeli dikkat oluşturma.
    active=np.zeros((b,widths[t]),dtype=np.int64)
    labels=np.full_like(active,-100)
    for j,i in enumerate(batch):
        row=ids[i].astype(np.int64)
        x[j,:len(row)]=np.where(row<0,-1-row,row)
        mask[j,:len(row)]=1
        pos=np.flatnonzero(row[1:]>=0)+1
        assert len(pos)==index[i][2] and len(pos)<=widths[t]
        active[j,:len(pos)]=pos-1
        labels[j,:len(pos)]=row[pos]
    return tuple(torch.from_numpy(a).to(dev) for a in (x,mask,active,labels))

def attention(mask):
    # Qwen3.5'in SDPA ve doğrusal dikkat maskelerini sabit şekille ver.
    t=mask.size(1)
    causal=torch.ones((t,t),device=mask.device,dtype=torch.bool).tril()
    return {'full_attention':causal & mask[:,None,None,:].bool(),'linear_attention':mask.bool()}

def losses(batch):
    x,mask,active,labels=arrays(batch)
    pred=model(input_ids=x,attention_mask=attention(mask),use_cache=False,logits_to_keep=active).logits
    assert pred.shape[:2]==labels.shape
    raw=torch.nn.functional.cross_entropy(pred.flatten(0,1).float(),labels.flatten(),ignore_index=-100,reduction='none')
    return raw.reshape_as(labels).sum(1)/(labels!=-100).sum(1).clamp_min(1)
''')
replace(8,'for i,v in zip(batch,losses(batch).tolist()):','''values=losses(batch)
        torch_xla.sync()
        for i,v in zip(batch,values.cpu().tolist()):''')
section(8,'@torch.no_grad()\ndef predict():','@torch.no_grad()\ndef grounding():', '''@torch.no_grad()
def greedy(items,limit,description):
    # Aynı açgözlü seçim ve durma koşulu. Büyüyen KV önbelleği yerine sabit giriş şekilleri kullan.
    model.eval()
    groups=collections.defaultdict(list)
    for i in items:
        row=ids[i]
        start=int(np.flatnonzero(row>=0)[0])
        groups[shape_for(1,start+limit)].append((i,-1-row[:start].astype(np.int64)))
    answers={}
    with tqdm(total=len(items),desc=description) as progress:
        for (b,t),rows in groups.items():
            for offset in range(0,len(rows),b):
                part=rows[offset:offset+b]
                x=np.full((b,t),tok.pad_token_id,dtype=np.int64)
                lengths=np.ones(b,dtype=np.int64)
                outputs=[[] for _ in part]
                done=[False]*len(part)
                for j,(i,seq) in enumerate(part):
                    x[j,:len(seq)]=seq
                    lengths[j]=len(seq)
                for _ in range(limit):
                    mask=(np.arange(t)[None,:]<lengths[:,None]).astype(np.int64)
                    positions=torch.from_numpy((lengths-1)[:,None]).to(dev)
                    logits=model(input_ids=torch.from_numpy(x).to(dev),attention_mask=attention(torch.from_numpy(mask).to(dev)),
                                 use_cache=False,logits_to_keep=positions).logits
                    tokens=logits[:,0,:].float().argmax(dim=-1)
                    del logits
                    torch_xla.sync()
                    for j,value in enumerate(tokens.cpu().tolist()[:len(part)]):
                        if done[j]:continue
                        if value==tok.eos_token_id:
                            done[j]=True
                        else:
                            outputs[j].append(value)
                            x[j,lengths[j]]=value
                            lengths[j]+=1
                    if all(done):break
                for (i,_),seq in zip(part,outputs):
                    answers[i]=tok.decode(seq).split('<|im_end|>')[0].strip()
                progress.update(len(part))
    return [answers[i] for i in items]
@torch.no_grad()
def predict():
    return greedy(probe if not DENEME else probe[:3],128,'İlk yanıtlar')
''')
section(8,"    for i in tqdm(subset,desc='Kaynağa dayalı cevaplar'):",'        result.append(', '''    for i,pred in zip(subset,greedy(subset,48,'Kaynağa dayalı cevaplar')):
        row=ids[i]
        start=int(np.flatnonzero(row>=0)[0])
        ref=tok.decode(row[row >= 0].tolist()).split('<|im_end|>')[0].strip()
''')
replace(8,'def save(path,full):',"""def save(path,full):
    torch_xla.sync(wait=True)
    meta={'state':json.dumps(state,ensure_ascii=False),'platform':'xla-tpu'}""")
replace(8,"tensors['cuda_rng']=torch.cuda.get_rng_state()","meta['xla_rng']=str(xm.get_rng_state())")
replace(8,"metadata={'state':json.dumps(state,ensure_ascii=False)}","metadata=meta")
replace(8,"saved=json.loads(file.metadata()['state'])","""meta=file.metadata()
        assert meta.get('platform')=='xla-tpu','TPU ara kaydı gerekli.'
        saved=json.loads(meta['state'])""")
replace(8,"p.copy_(tensors['p.'+k])","p.copy_(tensors['p.'+k].to(p.device))")
replace(8,"torch.cuda.set_rng_state(tensors['cuda_rng'])","""xm.set_rng_state(int(meta['xla_rng']))
    torch_xla.sync(wait=True)""")
section(10,'with torch.no_grad():','model.train()',"""with torch.no_grad():
    j=probe[0]
    row=ids[j].astype(np.int64)
    x=torch.from_numpy(np.where(row<0,-1-row,row)[None,:]).to(dev)
    y=torch.from_numpy(np.where(row<0,-100,row)[None,:]).to(dev)
    ref=model(input_ids=x,attention_mask=torch.ones_like(x),labels=y,use_cache=False).loss.item()
    direct=losses([j])[0].item()
    assert abs(ref-direct)<0.08,(ref,direct)
    del x,y
    print('Referans ve TPU kaybı',ref,direct)
""")
replace(10,"losses([max(train,key=lambda i:len(ids[i]))]).mean().backward()", """losses([max(train,key=lambda i:len(ids[i]))]).sum().backward()
torch_xla.sync(wait=True)
assert all(p.grad is not None for p in params.values()),'Eksik LoRA gradyanı.'""")
replace(10,"torch.cuda.empty_cache()","torch_xla.sync(wait=True)")
replace(12,"            l.backward()","""            l.backward()
            del l
            torch_xla.sync()  # Gradyanları silmeden mikro grubu tamamla.""")
replace(12,"        opt.step()","""        opt.step()  # Tek TPU. Cihazlar arası indirgeme yok.
        torch_xla.sync()""")
replace(14,'model.save_pretrained(out,safe_serialization=True,save_embedding_layers=False)',"""torch_xla.sync(wait=True)
adapter={k:p.detach().cpu().contiguous() for k,p in params.items()}
model.save_pretrained(out,state_dict=adapter,safe_serialization=True,save_embedding_layers=False)
with safe_open(str(out/'adapter_model.safetensors'),framework='pt',device='cpu') as f:
    assert len(f.keys())==len(params) and sum(f.get_tensor(k).numel() for k in f.keys())==5898240""")
replace(14,'peak_gpu_gib=round(torch.cuda.max_memory_allocated()/2**30,2)',"peak_gpu_gib=None,accelerator=chip,backend='PyTorch/XLA'")
assert not any('torch.cuda' in get(k) for k in range(2,len(cells),2))
assert digest in get(4)
target.write_text(json.dumps(nb,ensure_ascii=False,indent=1)+'\n','utf8')
print(target.name, target.stat().st_size)

