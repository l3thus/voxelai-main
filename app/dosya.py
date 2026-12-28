"""Metin dosyaları, değişiklik önizlemesi, yedek ve geri alma."""
from dataclasses import dataclass
from datetime import datetime
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import threading
from motor import BASE, DATA, FLAGS

ATOLYE = BASE / "Atolye"
PHONE = BASE / "Telefon"
NOTES = BASE / "bilgi"
for folder in [ATOLYE, PHONE, NOTES]:
    folder.mkdir(exist_ok=True)

EXT = set(("py pyw js mjs cjs ts tsx jsx vue svelte html htm css scss less xml md markdown txt "
           "json jsonl yaml yml toml ini cfg csv tsv sql rs go java kt kts scala dart c cc cpp h "
           "hpp cs csproj sln fs rb php swift lua r sh bat cmd ps1 gd gdshader zig ex exs erl "
           "hs ipynb dockerfile gradle tf proto gql graphql tex asm cmake properties "
           "shader hlsl glsl uss uxml asmdef cginc gdscript tscn vuex lock meta prefab unity asset").split())
SKIP = set(("node_modules vendor dist build target __pycache__ venv env appdata windows "
            "programdata recycle.bin system32 library temp obj logs intermediate").split()) | {"program files", "program files (x86)"}
PRIVATE = re.compile(r"(?i)(^|[_. -])(secrets?|tokens?|credentials?|parola|passwords?|passwd|api[_-]?key|id_rsa|id_ed25519|private[_-]?key|kubeconfig|cookies?|auth|service[_-]?account|keystore|firebase-adminsdk|oauth)([_. -]|$)")
BAD = re.compile(r'[<>:"|?*~\x00-\x1f\u202a-\u202e\u2066-\u2069]')
LIMIT = 1024*1024
IO_LOCK = threading.RLock()


def check_link(p):
    try:
        st = p.lstat()
    except FileNotFoundError:
        return
    if getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or p.is_symlink():
        raise ValueError("Bağlantı veya yönlendirilmiş klasör kullanılamaz.")
    if p.is_file() and st.st_nlink > 1:
        raise ValueError("Birden fazla bağlantısı olan dosyalar kapalı.")


def safe_root(path):
    p = Path(path)
    if not p.is_absolute() or str(p).startswith("\\\\"):
        raise ValueError("Yerel bir proje klasörü seç.")
    for parent in [*reversed(p.parents),p]:
        check_link(parent)
    p = p.resolve(strict=True)
    home = Path.home()
    if not p.is_dir() or p == Path(p.anchor) or p in (home,home/"Desktop",home/"Documents",home/"Downloads") or p in home.parents or p in BASE.parents:
        raise ValueError("Tüm disk veya masaüstü yerine tek bir proje klasörü seç.")
    if p.is_relative_to(BASE) and not any(p.is_relative_to(x) for x in (ATOLYE,PHONE)):
        raise ValueError("Voxel uygulamasına ait klasörler kapalı. Atölye veya başka bir proje seç.")
    if any(a.startswith(".") or a.lower() in SKIP for a in p.parts):
        raise ValueError("Gizli veya sistem klasörü seçilemez.")
    return p


def valid_name(name):
    return (name and not name.startswith(".") and name == name.strip(" .") and
            name.lower() not in SKIP and not BAD.search(name) and not PRIVATE.search(name) and
            not os.path.isreserved(name) and len(name) <= 150)


def safe_path(root, rel, extra_ext=()):
    if not isinstance(rel,str) or not rel or len(rel)>400:
        raise ValueError("Proje içinden göreli dosya adı gerekli.")
    parts = rel.replace("\\","/").split("/")
    if not all(valid_name(x) for x in parts):
        raise ValueError("Yol, gizli veya hassas dosya kurallarına uymuyor.")
    p = root
    check_link(p)
    for a in parts:
        p = p/a
        check_link(p)
    if not p.resolve().is_relative_to(root) or p.is_dir():
        raise ValueError("Dosya proje içinde olmalı.")
    if p.suffix.lower()[1:] not in EXT and p.suffix.lower()[1:] not in extra_ext and p.name.lower() not in ("makefile","dockerfile","cmakelists.txt"):
        raise ValueError("Yalnız desteklenen metin ve kod dosyaları açılabilir.")
    return p


def files(root):
    out = []
    check_link(root)
    for here, dirs, names in os.walk(root):
        dirs[:] = [d for d in sorted(dirs) if valid_name(d) and not (Path(here)/d).is_symlink()
                   and not (Path(here)/d).is_junction()]
        for name in sorted(names):
            rel = (Path(here)/name).relative_to(root).as_posix()
            try:
                if safe_path(root, rel).stat().st_size <= LIMIT:
                    out.append(rel)
            except (OSError, ValueError):
                continue
            if len(out) >= 1200:
                return out
    return out


def raw(p):
    if not p.exists():
        return None
    if not p.is_file() or p.stat().st_size > LIMIT:
        raise ValueError("Metin dosyası en fazla 1 MB olabilir.")
    data = p.read_bytes()
    if b"\0" in data:
        raise ValueError("Bu dosya düz metin değil.")
    try:
        data.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("Dosyayı önce UTF-8 olarak kaydet.")
    return data


def decode(b):
    return b.decode("utf-8-sig").replace("\r\n","\n")


def read(root, name):
    b = raw(safe_path(root,name))
    if b is None:
        raise ValueError("Dosya bulunamadı.")
    return decode(b)


def atomic(p, data):
    p.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, p)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def digest(b):
    return hashlib.sha256(b).hexdigest() if b is not None else None


def sibling(root,name,extra_ext=()):
    p=Path(name)
    stamp=datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    for i in range(1000):
        suffix=f" {i}" if i else ""
        new=p.with_name(f"{p.stem[:105]} (Voxel {stamp}{suffix}){p.suffix}").as_posix()
        if not safe_path(root,new,extra_ext).exists():
            return new
    raise ValueError("Yeni kopya adı oluşturulamadı.")


def marker(root,name):
    return DATA/"surumler"/digest(str((root/name).resolve()).casefold().encode())


def externally_changed(root,name,before):
    stamp=marker(root,name)
    return before is not None and stamp.is_file() and stamp.read_text(encoding="ascii")!=digest(before)


def preview(name, old, new):
    return "\n".join(difflib.unified_diff(old.split("\n"),new.split("\n"),name,name,lineterm="",n=3))


def check_syntax(name, content):
    try:
        if name.lower().endswith(".py"):
            compile(content,name,"exec")
            return "Python sözdizimi doğru. Kod çalıştırılmadı."
        if name.lower().endswith(".json"):
            json.loads(content)
            return "JSON geçerli."
    except (SyntaxError, ValueError,RecursionError) as exc:
        return "Kontrol hatası • " + str(exc)[:400]
    return ""


@dataclass
class Change:
    name: str
    before: bytes | None
    after: bytes
    diff: str
    check: str

    def save(self, root, preserve=False):
        with IO_LOCK:
            p = safe_path(root,self.name)
            if raw(p) != self.before or (preserve and externally_changed(root,self.name,self.before)):
                if not preserve:
                    raise ValueError("Önizlemeden sonra dosya değişti. Tekrar oku.")
                self.name=sibling(root,self.name)
                p=safe_path(root,self.name)
                self.before=None
            folder = DATA/"yedek"/(datetime.now().strftime("%Y%m%d-%H%M%S-")+secrets.token_hex(5))
            folder.mkdir(parents=True)
            if self.before is not None:
                (folder/"once.bin").write_bytes(self.before)
            meta = dict(root=str(root),name=self.name,before=digest(self.before),after=digest(self.after))
            (folder/"kayit.json").write_text(json.dumps(meta,ensure_ascii=False),encoding="utf8")
            p.parent.mkdir(parents=True,exist_ok=True)
            if self.before is None:
                with safe_path(root,self.name).open("xb") as new_file:
                    new_file.write(self.after)
            else:
                atomic(safe_path(root,self.name), self.after)
            atomic(marker(root,self.name),digest(self.after).encode())
            return folder


def undo(root,folder):
    with IO_LOCK:
        meta=json.loads((folder/"kayit.json").read_text(encoding="utf8"))
        if str(root)!=meta["root"]:
            raise ValueError("Önce doğru proje klasörüne dön.")
        p=safe_path(root,meta["name"])
        if digest(raw(p))!=meta["after"]:
            raise ValueError("Dosya sonradan değişmiş. Üzerine yazmadım.")
        if meta["before"] is None:
            os.replace(p,folder/"geri-alinan.bin")
        else:
            old=(folder/"once.bin").read_bytes()
            if digest(old)!=meta["before"]:
                raise ValueError("Yedek değişmiş.")
            atomic(p,old)
        atomic(marker(root,meta["name"]),(meta["before"] or "new").encode())
        return meta["name"]


def proposal(root, name, text, old_part=None, seen=None):
    p = safe_path(root,name)
    before = raw(p)
    if before is not None and (seen is None or seen.get(name) != digest(before)):
        raise ValueError("Dosya zaten var veya değişmiş. Önce read_file ile tekrar oku.")
    if not isinstance(text,str) or "\0" in text or len(text.encode())>LIMIT:
        raise ValueError("Geçersiz veya çok uzun içerik.")
    old = decode(before) if before is not None else ""
    text = text.replace("\r\n","\n")
    if old_part is not None:
        if not old_part or old.count(old_part)!=1:
            raise ValueError("Eski metin birebir ve tam bir kez geçmeli. Dosyayı tekrar oku.")
        text = old.replace(old_part,text,1)
    if not text.strip() or text == old:
        raise ValueError("Boş veya değişmemiş içerik kaydedilmedi.")
    after = text.replace("\n","\r\n").encode() if before and b"\r\n" in before else text.encode()
    if before and before.startswith(b"\xef\xbb\xbf"):
        after = b"\xef\xbb\xbf"+after
    if len(after)>LIMIT:
        raise ValueError("Yeni dosya 1 MB sınırını aşıyor.")
    return Change(name,before,after,preview(name,old,text),check_syntax(name,text))


def run_test(root,name,expected):
    p=safe_path(root,name)
    if p.suffix.lower() != ".py" or digest(raw(p))!=expected or not expected:
        raise ValueError("Geçerli bir Python dosyası seç. Değiştiyse tekrar oku.")
    # User-approved execution has the same Windows rights as the user.
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","TEMP","TMP","PATH","USERPROFILE","LOCALAPPDATA","APPDATA")}
    with tempfile.TemporaryFile() as log:
        try:
            task = subprocess.run([sys.executable,"-E","-s","-B","-X","utf8",str(p)], cwd=root,env=env,
                                  stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                  timeout=30,creationflags=FLAGS)
        except subprocess.TimeoutExpired:
            return "30 saniyelik süre doldu."
        log.seek(max(0,log.tell()-3500))
        return f"Çıkış kodu {task.returncode}\n"+log.read().decode("utf8","replace")

