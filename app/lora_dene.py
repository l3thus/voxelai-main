"""İsteğe bağlı küçük LoRA deneyi. Voxel’in ana modeline yazmaz."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import random
from egitim import DATA

MODEL="Qwen/Qwen3.5-0.8B"
LIMIT=512


def dataset():
    sources=sorted(p for p in DATA.glob("egitim-*/egitim.jsonl")
                   if not (p.parent/"dagilim.json").exists())
    if not sources:
        raise ValueError("Önce EGITIM_VERISI.cmd ile örnekleri ayır.")
    folder=sources[-1].parent
    def rows(name):
        with (folder/name).open(encoding="utf8") as f:
            return [json.loads(l)["messages"] for l in f if l.strip()]
    return folder,rows("egitim.jsonl"),rows("sinama.jsonl")


def encode(tokenizer,rows):
    result=[]
    for q,a in rows:
        prompt=tokenizer.apply_chat_template([q],tokenize=False,add_generation_prompt=True,enable_thinking=False)
        first=tokenizer.encode(prompt,add_special_tokens=False)
        last=tokenizer.encode(a["content"],add_special_tokens=False)+[tokenizer.eos_token_id]
        if len(first)+len(last)<=LIMIT:
            result.append((first+last,[-100]*len(first)+last))
    print(f"{len(rows)} kayıttan {len(result)} tanesi uzunluk sınırına uydu.")
    if not result:
        raise ValueError("Bu kümede yeterince kısa örnek yok. Kısa ve temiz örnekler ekle.")
    return result


def train(folder,train_rows,eval_rows):
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    import torch
    if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
        raise RuntimeError("BF16 destekli bir CUDA kurulumu gerekli.")
    if torch.cuda.mem_get_info()[0] < 4*1024**3:
        raise RuntimeError("Önce Voxel ve ekran kartını meşgul eden diğer uygulamaları kapat.")
    from transformers import AutoTokenizer,Qwen3_5ForConditionalGeneration
    from peft import get_peft_model,LoraConfig
    torch.manual_seed(42)
    tokenizer=AutoTokenizer.from_pretrained(MODEL,trust_remote_code=False)
    train_set=encode(tokenizer,train_rows)
    test_set=encode(tokenizer,eval_rows)
    model=Qwen3_5ForConditionalGeneration.from_pretrained(MODEL,dtype=torch.bfloat16,
        device_map={"":0},use_safetensors=True)
    adapter=LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,bias="none",
                       target_modules=["q_proj","k_proj","v_proj","o_proj"])
    model=get_peft_model(model,adapter)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":False})
    model.print_trainable_parameters()
    opt=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=0.0001)
    def loss(pair):
        ids,labels=pair
        out=model(input_ids=torch.tensor([ids],device="cuda"),
                  labels=torch.tensor([labels],device="cuda"),use_cache=False)
        return out.loss
    @torch.no_grad()
    def evaluate():
        model.eval()
        return sum(loss(row).item() for row in test_set)/len(test_set)
    before=evaluate()
    print("İlk sınama kaybı",before)
    model.train()
    random.Random(42).shuffle(train_set)
    for i in range(0,len(train_set),4):
        mini=train_set[i:i+4]
        opt.zero_grad(set_to_none=True)
        for row in mini:
            out=loss(row)
            if not torch.isfinite(out):
                raise ValueError("Kayıp kararsızlaştı. Eğitim durdu.")
            (out/len(mini)).backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
        opt.step()
        print("İşlenen örnek",i+len(mini),"/",len(train_set))
    after=evaluate()
    output=folder/("lora-08b-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    model.save_pretrained(output,safe_serialization=True)
    (output/"deney.json").write_text(json.dumps(dict(model=MODEL,before=before,after=after,
        train_size=len(train_set),test_size=len(test_set)),indent=2),encoding="utf8")
    print("Son sınama kaybı",after,"\nKüçük modele özel adaptör",output)
    print("Bu deneme Voxel 9B'yi değiştirmedi. Gerçek görevlerde ayrıca kontrol et.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--egit",action="store_true")
    args=parser.parse_args()
    try:
        folder,examples,holdout=dataset()
        print("Veri klasörü",folder,"\nEğitim",len(examples), "Sınama",len(holdout))
        if args.egit:
            print("Bu deney ilk seferde Hugging Face üzerinden ayrı Qwen3.5-0.8B modelini indirir.")
            print("Örnekler bu bilgisayarda kalır. Ana Voxel modeli değişmez. Voxel’i önce kapat.")
            if input("Devam etmek için EVET yazıp Enter'a bas: ").strip()=="EVET":
                train(folder,examples,holdout)
        else:
            print("Veri kontrolü tamamlandı. Model indirilmedi, eğitim başlamadı.")
    except (OSError,RuntimeError,ValueError,ImportError) as err:
        print("Deney başlatılamadı veya tamamlanamadı.",err)

