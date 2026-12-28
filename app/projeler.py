"""Kullanıcının açtığı projeler ve tek yönlü Google Drive yedekleri."""
import json
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path

import dosya as fs
from motor import BASE, DATA

sys.path.insert(0,str(BASE/"app"/"filters"))
from pathspec import GitIgnoreSpec

DRIVE=Path("G:/Drive'ım/Voxel Projeler")
LOCAL=Path.home()/"Documents"/"Voxel Projeler"
ASSETS=set("png svg jpg jpeg webp gif glb fbx wav ogg mp3 ttf otf woff woff2 ico bmp obj blend mat anim controller inputactions spriteatlas resx cshtml plist".split())
WEB="https://drive.google.com/drive/folders/1ppKdbM0Bd4auHpe1gAXrnif6PFV2SKwb"
SENSITIVE=re.compile(r"""(?im)(?:-----BEGIN [^-\n]*PRIVATE KEY|(?:api[_-]?key|password|secret|access_token|authorization|parola)\s*["']?\s*[:=]\s*["']?[^'"\s]{5,}|gh[pousr]_[a-zA-Z0-9_]{20,}|(?:sk-|AIza)[\w-]{18,}|AKIA[A-Z0-9]{16}|(?:postgres|mongodb|mysql)://\S+:\S+@)""")
EXCLUDE={"logs","temp","obj","bin","library","packages","intermediate","cache","generated","out","saved","coverage"}


def allowed(root,rel,cache):
    path=Path(rel)
    if any(p.lower() in EXCLUDE for p in path.parts[:-1]):
        return False
    for parent in reversed(path.parents):
        if parent not in cache:
            rules=[]
            for name in [".gitignore",".voxelignore"]:
                ignore=root/parent/name
                fs.check_link(ignore)
                if ignore.is_file():
                    if ignore.stat().st_size>500000:
                        raise ValueError("Yoksayma dosyası çok büyük.")
                    rules.extend(ignore.read_text(encoding="utf-8-sig").splitlines())
            cache[parent]=GitIgnoreSpec.from_lines(rules)
        if cache[parent].match_file(path.relative_to(parent).as_posix()):
            return False
    return True


def scan(root):
    cache={}
    for here,dirs,names in os.walk(root):
        dirs[:]=[d for d in dirs if fs.valid_name(d) and d.lower() not in EXCLUDE and
                 not (Path(here)/d).is_symlink() and not (Path(here)/d).is_junction()]
        for item in names:
            rel=(Path(here)/item).relative_to(root).as_posix()
            if fs.valid_name(item) and allowed(root,rel,cache):
                yield rel


def backup(root,dest,index,names=None,track=False):
    if root.is_relative_to(dest) or dest.is_relative_to(root):
        raise ValueError("Yedek konumu ile kaynak klasör iç içe olamaz.")
    fs.check_link(dest)
    dest.mkdir(exist_ok=True)
    old=json.loads(index.read_text(encoding="utf8")) if index.is_file() else {}
    results=old.copy()
    skipped=conflict=copied=0
    accepted=[]
    for name in (scan(root) if names is None else names):
        try:
            p=fs.safe_path(root,name,ASSETS)
            st=p.stat()
            if st.st_size>32*1024**2:
                skipped+=1
                continue
            stamp=[st.st_mtime_ns,st.st_size]
            prior=old.get(name,{})
            actual=prior.get("copy",name)
            target=fs.safe_path(dest,actual,ASSETS)
            if (prior.get("source")==stamp and target.is_file()
                and target.stat().st_mtime_ns==prior.get("dest") and target.stat().st_size==st.st_size):
                accepted.append(actual)
                if actual!=name: conflict+=1
                continue
            data=p.read_bytes()
            if p.suffix.lower()[1:] not in ASSETS:
                if b"\0" in data or SENSITIVE.search(fs.decode(data)):
                    skipped+=1
                    continue
            hashed=fs.digest(data)
            if track and st.st_size<=fs.LIMIT:
                with fs.IO_LOCK:
                    baseline=fs.marker(root,name)
                    if not baseline.exists():
                        fs.atomic(baseline,hashed.encode())
            if target.exists():
                present=fs.digest(target.read_bytes()) if target.stat().st_size<=32*1024**2 else "too-large"
                if present not in (hashed,prior.get("hash")):
                    actual=fs.sibling(dest,name,ASSETS)
                    target=fs.safe_path(dest,actual,ASSETS)
                    present=None
            else:
                present=None
            if present!=hashed:
                if present is None:
                    target.parent.mkdir(exist_ok=True,parents=True)
                    with target.open("xb") as dest_file:
                        dest_file.write(data)
                else:
                    fs.atomic(target,data)
                copied+=1
            results[name]=dict(hash=hashed,source=stamp,dest=target.stat().st_mtime_ns,copy=actual)
            accepted.append(actual)
            if actual!=name: conflict+=1
        except (ValueError,FileNotFoundError,PermissionError):
            skipped+=1
    if old!=results:
        fs.atomic(index,json.dumps(results,ensure_ascii=False).encode())
    return dict(count=len(accepted),copied=copied,skip=skipped,conflict=conflict),accepted


class Projects:
    def __init__(self,config=DATA/"projeler.json",drive=DRIVE,local=LOCAL):
        self.config=config
        self.drive=drive
        self.local=local
        self.todo=set()
        self.lock=threading.RLock()
        self.wake=threading.Event()
        self.status={}
        self.items={}
        if self.config.exists():
            self.items=json.loads(config.read_text(encoding="utf8"))
        else:
            self.add(fs.ATOLYE,True,True,False)
        self.todo.update(k for k,v in self.items.items() if v.get("backup",True))
        self.items["telefon"]=dict(root=str(fs.PHONE),phone=True,backup=False,drive=False)

    def save(self):
        fs.atomic(self.config,json.dumps(self.items,ensure_ascii=False,indent=2).encode())
        self.wake.set()

    def add(self,root,share=True,backup=True,drive=False):
        root=fs.safe_root(root)
        if any(root.is_relative_to(d) or d.is_relative_to(root) for d in (self.drive,self.local)):
            raise ValueError("Yedek klasörünün dışında bir proje seç.")
        with self.lock:
            current=self.ident(root)
            if current:
                return current
            uid=secrets.token_hex(6)
            self.items[uid]=dict(root=str(root),phone=share,backup=backup,drive=bool(backup and drive))
            if backup: self.todo.add(uid)
            self.save()
            return uid

    def ident(self,root):
        with self.lock:
            return next((k for k,v in self.items.items() if Path(v["root"])==root),None)

    def get(self,uid,phone=False):
        with self.lock:
            item=self.items.get(uid)
            if not item or (phone and not item["phone"]):
                raise ValueError("Bu proje erişime açık değil.")
            return fs.safe_root(item["root"])

    def update(self,uid,phone,backup,drive=False):
        with self.lock:
            if uid=="telefon" or uid not in self.items:
                raise ValueError("Bu kayıt değiştirilemez.")
            self.items[uid].update(phone=bool(phone),backup=bool(backup),drive=bool(backup and drive))
            if backup: self.todo.add(uid)
            self.save()

    def listing(self,mobile=False):
        with self.lock:
            out=[]
            for key,item in self.items.items():
                if mobile and not item["phone"]:
                    continue
                root=Path(item["root"])
                out.append(dict(id=key,name=root.name,phone=item["phone"],backup=item.get("backup",True),drive=item["drive"],
                                path="" if mobile else str(root),sync=self.status.get(key,{})))
            return out

    def changed(self,root):
        with self.lock:
            key=self.ident(root)
            if key and self.items[key].get("backup",True):
                self.todo.add(key)
                self.status[key]={"pending":True}
                self.wake.set()

    def sync(self):
        with self.lock:
            todo=[(k,Path(self.items[k]["root"])) for k in self.todo if self.items[k].get("backup",True)]
            self.todo.clear()
        for key,root in todo:
            res={}
            try:
                root=fs.safe_root(root)
                name=root.name+"-"+key
                local=self.local/name
                self.local.mkdir(exist_ok=True)
                fs.check_link(self.local)
                stats,names=backup(root,local,self.config.parent/("yerel-"+key+".json"),track=True)
                res.update(stats,time=time.strftime("%H:%M"))
                if self.items[key]["drive"]:
                    if not self.drive.is_dir():
                        raise ValueError("Drive kapalı. Bir dakika sonra tekrar denenecek.")
                    cloud,_=backup(local,self.drive/name,self.config.parent/("drive-"+key+".json"),names)
                    res.update(cloud=cloud["count"],conflict=stats["conflict"]+cloud["conflict"])
            except Exception as e:
                res.update(error=str(e) if isinstance(e,ValueError) else "Klasöre erişilemedi. Drive ve yerel klasörü kontrol et.")
                with self.lock:
                    self.todo.add(key)
            with self.lock:
                self.status[key]=res if key not in self.todo or "error" in res else {"pending":True}

    def run(self,exit_event):
        while not exit_event.is_set():
            self.wake.clear()
            self.sync()
            self.wake.wait(60)
        self.sync()

