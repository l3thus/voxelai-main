"""Yerel veri → taşınabilir Colab eğitimi → aday testi → Coder sürümü."""
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

import colab_hazirla as colab
from kabul import compare,CASES
import dosya,egitim,motor,surum

def fingerprint(folder):
    return hashlib.sha256(json.dumps(colab.examples(folder),ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def prepare(data,*,exercise=False):
    folder=data/("egitim-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    source=(data/"alistirma" if exercise else data)/"ornekler.jsonl"
    train,test=egitim.export(source,folder,exercise=exercise)
    notebook=colab.notebook(folder,fingerprint(folder))
    path=folder/"Voxel_Gorev_9B.ipynb"
    dosya.atomic(path,json.dumps(notebook,ensure_ascii=False,indent=1).encode())
    print(train,"eğitim,",test,"sınama •",path)
    print("Defter örnekleri içerir. Yüklemeden önce kontrol et. Colab GPU kotası kullanabilir.")
    return folder

def unpack(archive,dest):
    with zipfile.ZipFile(archive) as z:
        for name,limit in (("karsilastirma.json",32),("adapter_config.json",1),("adapter_model.safetensors",96)):
            info=z.getinfo(name)
            if info.file_size>limit*1024**2:raise ValueError("Beklenmeyen dosya boyutu.")
            (dest/name).write_bytes(z.read(info))
    report=json.loads((dest/"karsilastirma.json").read_text("utf8"))
    if report["model"]!=colab.MODEL or report["revision"]!=colab.REVISION:
        raise ValueError("Temel model uyuşmuyor.")
    return report

def dataset(data,report):
    key=report.get("dataset","")
    if not re.fullmatch("[0-9a-f]{64}",key):raise ValueError("Eğitim kimliği eksik.")
    for folder in sorted(data.glob("egitim-*/Voxel_Gorev_9B.ipynb"),reverse=True):
        folder=folder.parent
        try:
            if fingerprint(folder)!=key:continue
        except (OSError,TypeError,KeyError,ValueError):
            continue
        train,test=colab.examples(folder)
        if len(train)!=report["train_count"] or len(test)!=report["test_count"]:
            raise ValueError("Örnek sayıları uyuşmuyor.")
        if any(len(row)!=2 for row in test):
            raise ValueError("Tek soru ve yanıt içeren sınama örnekleri gerekli.")
        expected=[(q["content"],a["content"]) for q,a in test]
        actual=[(x["context"][0]["content"],x["reference"]) for x in report.get("examples",[])]
        if actual!=expected:
            raise ValueError("ZIP içindeki sınama soruları veya yanıtları yerel kayıtla uyuşmuyor.")
        return folder,expected
    raise ValueError("Adayın yerel veri kümesi bulunamadı.")

def install(archive,*,allow_gpu=False):
    data=motor.DATA
    models=motor.LORA_500.parent
    active=surum.current(data,models)
    with tempfile.TemporaryDirectory(dir=data) as temp:
        stage=Path(temp)
        report=unpack(archive,stage)
        folder,holdout=dataset(data,report)
        initial,final=report["initial_loss"],report["final_loss"]
        if not all(math.isfinite(x) and x>0 for x in (initial,final)) or final>=initial:
            print("Aday reddedildi. Sınama kaybı iyileşmedi. Etkin sürüm",active.name)
            return False
        if not allow_gpu:
            print("Veri kimliği ve sınama kaybı kontrolü geçti. GPU ve model açılmadı.")
            print("Karşılaştırmayı daha sonra başlatmak için aynı ZIP'i GPU_KARSILASTIR.cmd üzerine bırak.")
            return False
        run=str(int(time.time()))
        subprocess.run([sys.executable,"-B","-X","utf8",str(colab.HERE/"donustur.py"),run,str(stage)],check=True)
        candidate=stage/f"Voxel-{run}.gguf"
        old,new=compare(active,candidate,holdout)
        if len(old)!=len(CASES)+len(holdout) or len(new)!=len(old):
            raise ValueError("Eksik ölçüm. Etkin sürüm korunuyor.")
        ok,reason=surum.decision(report,old,new)
        outcome=dict(previous=active.name,candidate=candidate.name,previous_results=old,candidate_results=new,
                     initial_loss=initial,final_loss=final,eligible=ok,reason=reason)
        dosya.atomic(folder/f"kabul-{run}.json",json.dumps(outcome,ensure_ascii=False,indent=2).encode())
        if ok:
            target=models/candidate.name
            with candidate.open("rb") as src,target.open("xb") as dst:shutil.copyfileobj(src,dst)
            if surum.digest(candidate)!=surum.digest(target):raise ValueError("Kopya doğrulanamadı.")
            ok,reason=surum.promote(data,models,active,target,report,old,new)
        print(reason,"• Sonraki açılışta",surum.current(data,models).name)
        return ok

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("zip",nargs="?",type=Path)
    parser.add_argument("--geri",action="store_true")
    parser.add_argument("--alistirma",action="store_true",help="Yalnız yerel alıştırma havuzunu paketle.")
    parser.add_argument("--gpu",action="store_true",help="9B değerlendirmesini başlatır ve başarılı adayı etkinleştirir.")
    args=parser.parse_args()
    if args.geri:
        folder=motor.LORA_500.parent
        print("Sonraki açılışta",surum.rollback(motor.DATA,folder,surum.current(motor.DATA,folder)).name)
    elif args.zip:
        if args.gpu:motor.child_guard()
        install(args.zip,allow_gpu=args.gpu)
    else:prepare(motor.DATA,exercise=args.alistirma)
