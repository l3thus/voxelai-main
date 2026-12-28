"""Örnekleri ve çalıştırılacak kodu tek bir taşınabilir Colab defterine koy."""
import json
import re
from pathlib import Path

HERE=Path(__file__).resolve().parent
MODEL="Qwen/Qwen3.5-9B"
REVISION="c202236235762e1c871ad0ccb60c8ee5ba337b9a"
SYSTEM="""Adın Voxel. Türkçe kişisel asistan ve yazılım geliştiricisisin.
Kullanıcının dilinde kısa, somut ve anlaşılır cevap ver. Konuşmadaki hedefi ve son düzeltmeleri koru.
Yetenek sorusunu görev sayma. Öneriyi kendiliğinden uygulama. İşlem sonuçlarını uydurma.
Yararlıysa bir sonraki adımı veya gözden kaçabilecek önemli bir noktayı kısaca belirt."""


def examples(folder=HERE):
    used=set()
    splits=[]
    for split in ("egitim","sinama"):
        rows=[]
        for n,line in enumerate((folder/f"{split}.jsonl").read_text(encoding="utf8").splitlines(),1):
            ms=json.loads(line)["messages"]
            if not ms or len(ms)%2 or any(m["role"]!=("assistant" if i%2 else "user")
                    or not isinstance(m["content"],str) or not m["content"].strip() for i,m in enumerate(ms)):
                raise ValueError(f"{split} {n}. satırda roller veya içerik hatalı.")
            prompt=" ".join(" ".join(m["content"] for m in ms[:-1]).casefold().split())
            if prompt in used:raise ValueError(f"{split} {n}. satır tekrar ediyor.")
            if re.search(r"(?i)(?:<\||[a-z]:\\users\\|-----begin .*private key|(?:AIza|sk-|ghp_)[\w-]{12,}|(?:parola|password|api[_-]?key)\s*[:=])",line):
                raise ValueError(f"{split} {n}. satırı gizli bilgi ve özel belirteçler için incele.")
            used.add(prompt)
            rows.append(ms)
        if not rows:raise ValueError("Boş örnek kümesi.")
        splits.append(rows)
    return splits


def notebook(folder=HERE,run_id=""):
    train,test=examples(folder)
    cells=[]
    def cell(kind,src):
        row=dict(cell_type=kind,id=f"voxel-{len(cells):02}",metadata={},source=src.strip().splitlines(True))
        if kind=="code":
            compile(src.strip(),row["id"],"exec")
            row.update(execution_count=None,outputs=[])
        cells.append(row)
    def md(s):cell("markdown",s)
    def code(s):cell("code",s)
    if run_id:
        md(f"""# Voxel 9B · Doğrulanmış görevler ve kullanıcı örnekleri

Bu defter **{len(train)} eğitim** ve **{len(test)} sınama** örneği içerir. Örnekleri ve kodu dışarı aktarmadan önce incele. Az sayıda örnekle elde edilen sonuçlar genellenemez.

Çalışma zamanı türünü BF16 destekli GPU olarak seç. Hücreleri sırayla çalıştır. Eğitim Colab kotası tüketebilir. Not defteri Qwen3.5-9B tabanı için ayrı bir LoRA eki üretir. Verileri bu defterde değiştirirsen yerel doğrulama geçersiz olur. Düzenlemeleri Voxel’de yapıp defteri yeniden hazırla.""")
    else:md(f"""# Voxel 9B · Türkçe sohbet deneyi
**İlk tur** · {len(train)} eğitim konuşması, {len(test)} saklı konuşma, bir eğitim turu.

Colab’da **Çalışma zamanı → Çalışma zamanı türünü değiştir → GPU** yolunu izle. A100 veya eşdeğer BF16 destekli bir GPU seç. Önce yalnızca ilk kod hücresini çalıştır. Her hücrenin solundaki oynat düğmesiyle sırayla ilerle.

Bu defter [resmî Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) üzerinde küçük bir LoRA eki eğitir. Bilgisayarındaki Voxel ayrı bir model türevidir. Bu eki doğrudan mevcut GGUF dosyasına takma. Bu deneme yazılı yanıtları kapsar. Araç güvenliğini ayrıca uygulama testleri ile ölç.

Örnekler defterin içindedir. Kendi verilerini eklersen Colab’a da gideceğini unutma. Gemini, Drive bağlantısı veya API anahtarı gerekmez. GPU çalışma süresi Colab kotanı kullanabilir.""")
    code('''import torch, shutil
if not torch.cuda.is_available():
    raise RuntimeError("GPU bağlı değil. Çalışma zamanı türünü GPU yap.")
free,total=torch.cuda.mem_get_info()
print(torch.cuda.get_device_name(),f"Toplam {total/2**30:.1f} GiB, boş {free/2**30:.1f} GiB")
print("PyTorch",torch.__version__)
if free < 32*2**30 or not torch.cuda.is_bf16_supported():
    raise RuntimeError("Bu BF16 denemesi için en az 32 GiB boş GPU belleği ve BF16 desteği seç. Model henüz indirilmedi.")
if shutil.disk_usage(".").free < 26*2**30:
    raise RuntimeError("Model önbelleği için en az 26 GiB boş alan bırak.")''')
    md("## 1 · Paketler ve örnekler\nPaket kurulumu bittikten sonra Colab yeniden başlatma isterse oturumu yeniden başlatıp ilk hücreden devam et. Alttaki örnekler düzenlenebilir.")
    code('''import subprocess, sys
subprocess.run([sys.executable,"-m","pip","install","-q","transformers==5.27.1","peft==0.22.0","accelerate==1.16.0","safetensors"],check=True)''')
    code(f'MODEL={MODEL!r}\nREVISION={REVISION!r}\nSYSTEM={SYSTEM!r}\nDATASET={run_id!r}\n'
         +'train_rows=[\n'+',\n'.join(repr(ms) for ms in train)+'\n]\n'
         +'test_rows=[\n'+',\n'.join(repr(ms) for ms in test)+'\n]\n'
         +'print(len(train_rows),"eğitim,",len(test_rows),"sınama")')
    sections=(HERE/"deney.py").read_text(encoding="utf8").split("# %%")[1:]
    for section in sections:
        heading,src=section.strip().split("\n",1)
        md(heading.removeprefix("# ").replace(" | ","\n\n"))
        if run_id:
            src=src.replace("len(x)+len(y)>1024","len(x)+len(y)>4096").replace("1024 token","4096 token")
        code(src)
    if run_id:
        md("""## 7 · Yerel kontrol
ZIP dosyasını indirdiğini kontrol et. GPU kotası harcamayı durdurmak için **Çalışma zamanı → Bağlantıyı kes ve çalışma zamanını sil** seçeneğini kullan.

Kendi ZIP dosyanı bilgisayarda **EGITIM_9B.cmd** üzerine bırak. Bu adım ekran kartı kullanmaz. Son karşılaştırmayı yapmak istediğinde Voxel’i ve oyunları kapatıp ZIP’i **GPU_KARSILASTIR.cmd** üzerine bırak. Karşılaştırmayı geçen bir aday bir sonraki başlatmada Coder için etkinleşir.""")
    else:md("""## 7 · Karar
Karşılaştırma tablosundaki yanıtları incele. **İstenmeyen eylem iddiası**, **bağlam kaybı**, **uydurulan sonuç** ve **gereksiz öneri** görürsen işaretle. Daha düşük kayıp tek başına geçme ölçütü değildir. Bu denemede görülen sekiz soruyu sonraki ayarlar için kullandıysan nihai kontrolü yeni sorularla yap.

İndirdiğin ZIP’i sakla. Eğitilen ek, başlangıçtaki resmî modelle birlikte kullanılmalıdır. Sonraki aşamada ayrı bir model olarak birleştirme, GGUF dönüşümü ve Voxel ile yan yana test gerekir. Oturumu kapatmadan önce indirmeyi doğrula. İşin bitince **Çalışma zamanı → Bağlantıyı kes ve çalışma zamanını sil** ile GPU’yu serbest bırak.""")
    return dict(cells=cells,metadata={"kernelspec":{"name":"python3","display_name":"Python 3"},
        "accelerator":"GPU","colab":{"name":"Voxel_Gorev_9B.ipynb" if run_id else "Voxel_9B.ipynb"}},nbformat=4,nbformat_minor=5)

if __name__=="__main__":
    path=HERE/"Voxel_9B.ipynb"
    path.write_text(json.dumps(notebook(),ensure_ascii=False,indent=1),encoding="utf8")
    print(path)
