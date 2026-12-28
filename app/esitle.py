"""Cihaz başına ayrı paylaşım. Aktarım bitmeden hedefe dokunulmaz."""
import base64
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
from contextlib import closing,contextmanager
import threading
import time
import dosya
from motor import DATA

CHUNK=384*1024
LIMIT=8*1024**3
ROOT=DATA/"Paylasim"
ROUTES={"renameSync","manifest","download","uploadStart","uploadPart","uploadEnd","receipt","pending"}
lock=threading.RLock()
cache={}
inflight={}

def folder(uid):
    if not re.fullmatch("[0-9a-f]{40}",uid):
        raise ValueError("Cihaz bulunamadı.")
    root=ROOT/uid
    for p in (ROOT,root):
        dosya.check_link(p)
        p.mkdir(exist_ok=True,parents=True)
    return root

def path_in(root,name):
    parts=name.split("/")
    if len(name)>500 or len(parts)>24 or any(not part or len(part)>200 or
            part.startswith(".") or part!=part.strip(" .") or os.path.isreserved(part) or
            re.search(r'[<>:"\\|?*\x00-\x1f\u202a-\u202e\u2066-\u2069]',part) or
            part.casefold() in {"desktop.ini","autorun.inf"} for part in parts):
        raise ValueError("Geçersiz paylaşım yolu.")
    path=root
    for part in parts:
        path/=part
        dosya.check_link(path)
    if not path.resolve().is_relative_to(root.resolve()) or path.is_dir():
        raise ValueError("Paylaşılan klasör dışına çıkılamaz.")
    return path

def version(path):
    if not path.is_file():
        return ""
    st=path.stat()
    stamp=(st.st_mtime_ns,st.st_size,st.st_ino)
    if path not in cache or cache[path][0]!=stamp:
        with path.open("rb") as f:
            cache[path]=(stamp,hashlib.file_digest(f,"sha256").hexdigest())
    return cache[path][1]

def manifest(root):
    out=[]
    for here,dirs,files in os.walk(root):
        dirs[:]=[d for d in dirs if not d.startswith(".") and not (Path(here)/d).is_junction()
                 and not (Path(here)/d).is_symlink()]
        for name in files:
            rel=(Path(here)/name).relative_to(root).as_posix()
            try:
                path=path_in(root,rel)
                if path.stat().st_size<=LIMIT:
                    out.append(dict(name=rel,size=path.stat().st_size,hash=version(path)))
            except (ValueError,OSError):
                continue
            if len(out)>6000:
                raise ValueError("Paylaşımda en fazla 6000 dosya olabilir.")
    return out

def copy_new(source,root,name):
    dosya.check_link(source)
    if not source.is_file() or source.stat().st_size>LIMIT:
        raise ValueError("En fazla 8 GB boyutunda dosya seç.")
    target=path_in(root,name)
    if target.exists():
        target=target.with_name(target.stem+"-"+secrets.token_hex(3)+target.suffix)
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=root/(".voxel-"+secrets.token_hex(12))
    try:
        shutil.copyfile(source,tmp)
        tmp.rename(target)
    finally:
        tmp.unlink(missing_ok=True)
    return target.name


@contextmanager
def deliveries():
    # Gezgin'in sağ tık komutu ayrı bir işlemde de çalışabilir.
    ROOT.mkdir(exist_ok=True,parents=True)
    db=ROOT/"teslim.sqlite3"
    dosya.check_link(ROOT)
    dosya.check_link(db)
    with closing(sqlite3.connect(db,timeout=5)) as conn, conn:
        conn.row_factory=sqlite3.Row
        conn.execute("""CREATE TABLE IF NOT EXISTS delivery(
            id INTEGER PRIMARY KEY, device TEXT NOT NULL, ticket TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL, size INTEGER NOT NULL, hash TEXT NOT NULL,
            sent INTEGER NOT NULL, confirmed INTEGER, changed INTEGER DEFAULT 0)""")
        conn.execute("CREATE INDEX IF NOT EXISTS device_delivery ON delivery(device,id)")
        yield conn


def send(source,uid):
    with lock:
        root=folder(uid)
        with deliveries() as db:
            name=copy_new(source,root,source.name)
            path=path_in(root,name)
            ticket=secrets.token_hex(16)
            db.execute("INSERT INTO delivery(device,ticket,name,size,hash,sent) VALUES(?,?,?,?,?,?)",
                       (uid,ticket,name,path.stat().st_size,version(path),int(time.time())))
            db.execute("""DELETE FROM delivery WHERE device=? AND (confirmed IS NOT NULL OR changed=1)
                AND id NOT IN (SELECT id FROM delivery WHERE device=? ORDER BY id DESC LIMIT 200)""",(uid,uid))
            return name,ticket


def pending(uid):
    if not uid or not (ROOT/"teslim.sqlite3").exists():return ""
    with deliveries() as db:
        row=db.execute("SELECT MAX(id),COUNT(*) FROM delivery WHERE device=? AND confirmed IS NULL AND changed=0",(uid,)).fetchone()
        return f"{row[0]}-{row[1]}" if row[1] else ""


def latest(uid,ticket=None):
    if not uid or not (ROOT/"teslim.sqlite3").exists():return None
    query="SELECT name,ticket,confirmed,changed FROM delivery WHERE device=?"
    with deliveries() as db:
        record=db.execute(query+" AND ticket=?",(uid,ticket)).fetchone() if ticket else (
            db.execute(query+" ORDER BY id DESC LIMIT 1",(uid,)).fetchone())
        return dict(record) if record else None


def delivery_text(record):
    if record["confirmed"]:
        stamp=time.strftime("%d.%m %H:%M",time.localtime(record["confirmed"]))
        return f'{record["name"]} • Teslim edildi ✓ Telefon dosyayı kaydetti ve doğruladı ({stamp}).'
    if record["changed"]:
        return record["name"]+" • Aktarım dosyası değişti veya taşındı. Teslim doğrulanamadı."
    return record["name"]+" • Eşitleme sırasında. Telefondan teslim onayı bekleniyor."


def attach_tickets(uid,items):
    if not pending(uid):return
    by_name={item["name"]:item for item in items}
    with deliveries() as db:
        rows=db.execute("SELECT * FROM delivery WHERE device=? AND confirmed IS NULL AND changed=0 ORDER BY id",(uid,)).fetchall()
        for row in rows:
            item=by_name.get(row["name"])
            if item and item["size"]==row["size"] and item["hash"]==row["hash"]:
                item["ticket"]=row["ticket"]
            else:
                db.execute("UPDATE delivery SET changed=1 WHERE id=?",(row["id"],))


def confirm_delivery(uid,root,data):
    with deliveries() as db:
        row=db.execute("SELECT * FROM delivery WHERE device=? AND ticket=?",(uid,data.get("ticket"))).fetchone()
        if not row or row["changed"] or any(row[k]!=data.get(k) for k in ("name","size","hash")):
            raise ValueError("Teslim bilgisi beklenen dosyayla uyuşmuyor.")
        if not row["confirmed"]:
            path=path_in(root,row["name"])
            if version(path)!=row["hash"] or path.stat().st_size!=row["size"]:
                raise ValueError("Gönderilen sürüm değişti.")
            db.execute("UPDATE delivery SET confirmed=? WHERE id=?",(int(time.time()),row["id"]))
    return dict(ok=True)

def discard(uid):
    with lock:
        job=inflight.pop(uid,None)
        if job:
            job["tmp"].unlink(missing_ok=True)

def handle(uid,route,d,*,local_root=None):
    with lock:
        root=local_root if local_root is not None else folder(uid)
        for other,job in list(inflight.items()):
            if time.monotonic()-job["time"]>600:
                discard(other)
        if route=="pending" and local_root is None:
            return dict(version=pending(uid))
        if route=="receipt" and local_root is None:
            return confirm_delivery(uid,root,d)
        if route=="manifest":
            items=manifest(root)
            if local_root is None:attach_tickets(uid,items)
            return dict(items=items,chunk=CHUNK,device=uid[:8])
        if route=="renameSync":
            old=path_in(root,d["name"])
            new=path_in(root,d["new"])
            if old.parent!=new.parent or not old.is_file() or version(old)!=d["hash"] or new.exists():
                raise ValueError("İsim değişikliği çakıştı.")
            old.rename(new)
            return dict(ok=True)
        if route=="download":
            p=path_in(root,d["name"])
            if not p.is_file() or version(p)!=d["hash"] or not 0<=d["offset"]<=p.stat().st_size:
                raise ValueError("Dosya değişti. Yeniden eşitle.")
            with p.open("rb") as f:
                f.seek(d["offset"])
                return dict(data=base64.b64encode(f.read(CHUNK)).decode("ascii"))
        if route=="uploadStart":
            p=path_in(root,d["name"])
            if version(p)!=d.get("base",""):
                raise ValueError("Dosya PC'de değişti. İki kopya da korunuyor.")
            job=inflight.get(uid)
            if (job and d.get("resume") is True and d.get("hash")
                    and job["hash"]==d["hash"] and job["name"]==d["name"]
                    and job["size"]==d["size"] and job["base"]==d.get("base","")):
                dosya.check_link(job["tmp"])
                if job["tmp"].is_file():
                    job["time"]=time.monotonic()
                    return dict(id=job["id"],chunk=CHUNK,offset=job["tmp"].stat().st_size)
            if not 0<=d["size"]<=LIMIT or d["size"]+256*1024**2>shutil.disk_usage(root).free:
                raise ValueError("Dosya çok büyük veya disk dolu.")
            discard(uid)
            token=secrets.token_hex(16)
            tmp=root/(".voxel-"+token)
            tmp.touch(exist_ok=False)
            inflight[uid]=dict(tmp=tmp,id=token,name=d["name"],size=d["size"],base=d.get("base",""),
                               time=time.monotonic(),hash=d.get("hash"))
            return dict(id=token,chunk=CHUNK,offset=0)
        job=inflight.get(uid)
        if not job or d.get("id")!=job["id"]:
            raise ValueError("Aktarımı yeniden başlat.")
        tmp=job["tmp"]
        dosya.check_link(tmp)
        size=tmp.stat().st_size
        if route=="uploadPart":
            part=base64.b64decode(d["data"],validate=True)
            if size!=d["offset"] or len(part)>CHUNK or size+len(part)>job["size"]:
                raise ValueError("Parça sırası veya uzunluğu yanlış.")
            with tmp.open("ab") as f:
                f.write(part)
            job["time"]=time.monotonic()
            return dict(offset=size+len(part))
        if route=="uploadEnd":
            dest=path_in(root,job["name"])
            if size!=job["size"] or version(dest)!=job["base"]:
                raise ValueError("Eksik aktarım veya dosya değişti.")
            digest=version(tmp)
            if job["hash"] and digest!=job["hash"]:
                cache.pop(tmp,None)
                discard(uid)
                raise ValueError("Dosya aktarılırken değişti.")
            if uid=="attach-pc" and local_root is not None:
                for entry in root.iterdir():
                    if entry.name.startswith(".") or entry==tmp:continue
                    try:
                        existing=path_in(root,entry.name)
                        if (existing.is_file() and existing.stat().st_size==size
                                and version(existing)==digest):
                            cache.pop(tmp,None)
                            discard(uid)
                            return dict(hash=digest,existing=existing.name)
                    except (ValueError,OSError):
                        continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists():
                backup=DATA/"AktarimYedek"/uid/(secrets.token_hex(8)+"-"+dest.name)
                backup.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(dest,backup)
            tmp.replace(dest)
            cache.pop(tmp,None)
            cache.pop(dest,None)
            inflight.pop(uid)
            return dict(hash=digest)
        raise ValueError("Bilinmeyen aktarım.")
