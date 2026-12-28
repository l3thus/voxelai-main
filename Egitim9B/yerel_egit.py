"""Çevrimdışı parçalı 9B LoRA eğitimi. Her kayıt aynı temel model ve veriyle sürdürülür."""
import os, sys, json, hashlib, random, time, shutil, argparse
from pathlib import Path
import numpy as np
import torch
from safetensors.torch import load_file,save_file
from jinja2.sandbox import ImmutableSandboxedEnvironment
from tokenizers import Tokenizer
from yerel_katman import ROOT,gguf,weight,norm,Block,DT,check_delta
import dongu, colab_hazirla as colab
import motor,surum,dosya

START=28
DATA=ROOT/"veri"
POOL=DATA/"egitim-20261228-165105-421114"
WORK=POOL/"yerel-3060"
def status(msg):
    print(time.strftime("%H:%M:%S"),msg,flush=True)

def stop():
    if (WORK/"DUR").exists():raise SystemExit("DUR dosyası bulundu. Son kayıt korunuyor.")

def encode(folder):
    tokenizer=DATA/"voxel_tokenizer"
    tok=Tokenizer.from_file(str(tokenizer/"tokenizer.json"))
    tmpl=ImmutableSandboxedEnvironment().from_string((tokenizer/"chat_template.jinja").read_text("utf8"))
    def ids(s):return tok.encode(s,add_special_tokens=False).ids
    train,test=colab.examples(folder)
    rows=[]
    for q,a in train+test:
        prompt=tmpl.render(messages=[q],add_generation_prompt=True,enable_thinking=False)
        if not prompt.endswith("<think>\n\n</think>\n\n"):raise ValueError("Sohbet şablonu uyuşmuyor.")
        x,y=ids(prompt),ids(a["content"])+[tok.token_to_id("<|im_end|>")]
        if len(x)+len(y)>512:raise ValueError("Bu koşuda 512 token sınırı var.")
        rows.append((x,y))
    return rows,len(train)

def cache(base,adapter,rows):
    file=WORK/"katman.safetensors"
    start=0
    if file.exists():
        saved=load_file(file)
        start=int(saved["next"])
        xs=[saved[str(i)].cuda() for i in range(len(rows))]
        del saved
    else:
        t=base["token_embd.weight"]
        xs=[torch.from_numpy(gguf.dequantize(t.data[x+y[:-1]],t.tensor_type)).cuda() for x,y in rows]
    ids=sorted(range(len(xs)),key=lambda i:len(xs[i]))
    status(f"Donmuş katmanlar {start}/{START}, en uzun dizi {len(xs[ids[-1]])} token")
    for i in range(start,START):
        stop()
        block=Block(base,adapter,i)
        for off in range(0,len(ids),6):
            idx=ids[off:off+6]
            batch=torch.nn.utils.rnn.pad_sequence([xs[j] for j in idx],batch_first=True)
            result=block(batch)
            for j,y in zip(idx,result):
                xs[j]=y[:len(xs[j])].clone()
        del block,result,batch,y
        if (i+1)%4==0:
            if not all(torch.isfinite(x).all() for x in xs):raise ValueError("Katman çıktısı geçersiz")
            tmp=file.with_suffix(".tmp")
            save_file({str(j):x.cpu() for j,x in enumerate(xs)}|{"next":torch.tensor(i+1)},tmp)
            tmp.replace(file)
            status(f"Katman {i+1}/{START} kaydedildi")
    return [x.cpu() for x in xs]

def setup():
    WORK.mkdir(exist_ok=True)
    stop()
    torch.set_num_threads(3)
    torch.manual_seed(42)
    status(torch.cuda.get_device_name()+" • yerel GPU")
    check_delta()
    active=surum.current(DATA,motor.LORA_500.parent)
    rows,split=encode(POOL)
    if active!=motor.LORA_500:raise ValueError("Başlangıç modeli değişmiş.")
    identity=dict(dataset=dongu.fingerprint(POOL),adapter=active.name,sha256=surum.digest(active),
                  base=surum.digest(motor.QWEN),start=START,split=split,
                  tokens=hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
                  forward=surum.digest(Path(__file__).with_name("yerel_katman.py")))
    if identity["base"]!="03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8":
        raise ValueError("Temel GGUF farklı.")
    manifest=WORK/"kimlik.json"
    if manifest.exists() and json.loads(manifest.read_text("utf8"))!=identity:
        raise ValueError("Kayıt başka bir modele veya veriye ait.")
    dosya.atomic(manifest,json.dumps(identity,indent=2).encode())
    def tensors(path):return {t.name:t for t in gguf.GGUFReader(str(path)).tensors}
    base,adapter=tensors(motor.QWEN),tensors(active)
    xs=cache(base,adapter,rows)
    torch.cuda.empty_cache()
    return rows,split,active,base,adapter,xs,identity

def train(limit=None):
    rows,split,active,base,adapter,xs,identity=setup()
    layers=[Block(base,adapter,i,True) for i in range(START,32)]
    params={name:p for block in layers for name,p in block.adapter.items()}
    outnorm=weight(base["output_norm.weight"])
    head=weight(base["output.weight"])
    status(f"Eğitilebilir {sum(p.numel() for p in params.values()):,} LoRA parametresi")
    # Çapraz entropinin çıkış gradyanını dilimler halinde biriktir.
    # 248320 sözcüklük logits matrisinin tamamını bellekte tutma.
    def step(i,training):
        stop()
        x=xs[i].cuda()
        for block in layers:x=block(x[None])[0]
        answers=rows[i][1]
        labels=torch.tensor(answers,device="cuda")
        z=norm(x[-len(answers):],outnorm).to(DT)
        leaf=z.detach().requires_grad_(training)
        value=0.
        for start in range(0,len(answers),32):
            scores=torch.nn.functional.linear(leaf[start:start+32],head)
            loss=torch.nn.functional.cross_entropy(scores.float(),labels[start:start+32],reduction="sum")/len(answers)
            if training:loss.backward()
            value+=loss.item()
        if not np.isfinite(value):raise ValueError("Geçersiz kayıp")
        if training:z.backward(leaf.grad)
        return value
    @torch.no_grad()
    def score():
        return [step(i,False) for i in range(split,len(rows))]
    def snapshot(path,state):
        tmp=path.with_suffix(".tmp")
        torch.save(dict(state,weights=params,optimizer=opt.state_dict(),identity=identity),tmp)
        tmp.replace(path)
    def restore(path):
        saved=torch.load(path,weights_only=True,map_location="cpu")
        if saved["identity"]!=identity:raise ValueError("Kayıt eşleşmedi.")
        weights=saved.pop("weights")
        if params.keys()!=weights.keys():raise ValueError("Eksik LoRA ağırlıkları.")
        with torch.no_grad():
            for k,p in params.items():p.copy_(weights[k])
        opt.load_state_dict(saved.pop("optimizer"))
        return saved
    opt=torch.optim.AdamW(params.values(),lr=1e-4,weight_decay=0.01)
    path=WORK/"egitim.pt"
    order=list(range(split))
    random.Random(42).shuffle(order)
    if path.exists():
        state=restore(path)
        status(f"Kayıttan devam {state['done']}/{split}")
    else:
        initial=score()
        status(f"Eski LoRA sınama kaybı {np.mean(initial):.5f}")
        if not 0<np.mean(initial)<5:raise ValueError("Beklenmeyen kayıp, ileri hesaplamayı incele.")
        state=dict(done=0,initial=initial,losses=[],run=int(time.time()))
    while state["done"]<split:
        start=state["done"]
        size=1 if start==0 else min(2,10-start%10)
        batch=order[start:start+size]
        opt.zero_grad(set_to_none=True)
        losses=[step(i,True) for i in batch]
        for p in params.values():p.grad.div_(len(batch))
        grad=torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True).item()
        if grad==0:raise ValueError("Sıfır gradyan")
        opt.step()
        state["losses"].extend(losses)
        state["done"]+=len(batch)
        done=state["done"]
        if done==1 or done%10==0 or done==split:
            snapshot(path,state)
            status(f"{done}/{split} kaydedildi • son kayıp {losses[-1]:.4f} • gradyan {grad:.4f} • tepe {torch.cuda.max_memory_allocated()/2**20:.0f} MiB")
            if done==1:
                state=restore(path)
                if state["done"]!=1 or not opt.state:raise RuntimeError("Geri yükleme başarısız.")
            if limit and done>=limit:return
    final=score()
    candidate=WORK/f"Voxel-{state['run']}.gguf"
    tmp=candidate.with_suffix(".tmp")
    shutil.copyfile(active,tmp)
    def replace_tensors():
        reader=gguf.GGUFReader(str(tmp),"r+")
        changed=0
        for t in reader.tensors:
            if t.name in params:
                data=params[t.name].detach().cpu().numpy()
                if not np.isfinite(data).all() or data.shape!=t.data.shape:raise ValueError(t.name)
                changed+=int(not np.array_equal(t.data,data))
                t.data[:]=data
        if changed!=len(params):raise ValueError("LoRA güncellemesi eksik.")
        reader.data.flush()
    replace_tensors()
    tmp.replace(candidate)
    report=dict(identity=identity,initial_loss=float(np.mean(state["initial"])),final_loss=float(np.mean(final)),
                before=state["initial"],after=final,train_count=split,test_count=len(final),
                model=candidate.name,sha256=surum.digest(candidate),train_losses=state["losses"],
                peak_mib=round(torch.cuda.max_memory_allocated()/2**20),device=torch.cuda.get_device_name(),
                trainable=sum(p.numel() for p in params.values()),lr=1e-4)
    dosya.atomic(WORK/"egitim.json",json.dumps(report,indent=2).encode())
    status(f"Sınama kaybı {report['initial_loss']:.5f} → {report['final_loss']:.5f}")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--ilk-adim",action="store_true")
    args=parser.parse_args()
    train(1 if args.ilk_adim else None)
