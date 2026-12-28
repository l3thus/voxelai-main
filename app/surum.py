"""Coder LoRA seçim kaydı. Değerlendirme tamamlanana kadar etkin sürüm değişmez."""
import hashlib
import json
import math
from pathlib import Path
import re

DEFAULT="Voxel-1798328960.gguf"

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def state(data):
    try:
        values=json.loads((data/"coder-surum.json").read_text("utf8"))
        if isinstance(values,list) and all(isinstance(x,dict) for x in values):return values
    except (OSError,ValueError):pass
    return []

def valid(folder,item):
    name=item.get("name","")
    if not isinstance(name,str) or not re.fullmatch(r"Voxel-\d{10}\.gguf",name):return False
    file=folder/name
    try:return file.is_file() and not file.is_symlink() and digest(file)==item.get("sha256")
    except OSError:return False

def current(data,folder):
    for item in state(data):
        if valid(folder,item):return folder/item["name"]
    return folder/DEFAULT

def save(data,items):
    import dosya
    dosya.atomic(data/"coder-surum.json",json.dumps(items,indent=2).encode())

def rollback(data,folder,failed):
    items=state(data)
    for i,x in enumerate(items):
        if x.get("name")==failed.name:
            save(data,items[i+1:])
            break
    return current(data,folder)

def decision(report,old,new):
    a,b=report["initial_loss"],report["final_loss"]
    if not all(math.isfinite(x) and x>0 for x in (a,b)) or b>=a:
        return False,"Sınama kaybı iyileşmedi"
    if len(old)!=len(new) or len(new)<5 or not all(isinstance(x,bool) for x in old+new):
        return False,"Karşılaştırma eksik"
    if any(x and not y for x,y in zip(old,new)):return False,"Önceden geçen bir görev başarısız"
    if sum(new)<=sum(old):return False,"Yeni başarı yok"
    return True,"Kayıp azaldı ve görev başarısı arttı"

def promote(data,folder,expected,candidate,report,old,new):
    ok,reason=decision(report,old,new)
    if not ok:return False,reason
    if current(data,folder)!=expected:raise ValueError("Etkin model değişti.")
    item=dict(name=candidate.name,sha256=digest(candidate))
    if candidate.parent!=folder or not valid(folder,item) or candidate==expected:
        raise ValueError("Geçersiz aday.")
    save(data,[item]+[x for x in state(data) if x.get("name")!=candidate.name][:9])
    return True,reason
