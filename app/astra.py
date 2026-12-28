"""Voxel • yerel masaüstü denetleyicisi ve telefon uç noktası."""
import ctypes
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import ajan
import gorev
import egitim
import medya
import esitle
import gonder
import dosya
import projeler
import masaustu
from mini import Mini
from motor import BASE,DATA,ModeEngine,child_guard,FLAGS
from telefon import Devices

WEB=BASE/"app"/"web"
LOCAL_PORT=18764
RUNTIME=DATA/"oturum.json"
engine=ModeEngine("colab32" if "--colab" in sys.argv else "standard" if "--standard" in sys.argv else "auto")
link=Devices()
exit_event=threading.Event()
pc_token=secrets.token_urlsafe(36)
pc=ajan.Session(engine,automatic=not ctypes.windll.shell32.IsUserAnAdmin())
projects=None
mini=Mini()
ASSETS={"/peerjs.min.js":("peerjs.min.js","text/javascript"),"/baglanti.js":("baglanti.js","text/javascript"),"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/gece.js":("gece.js","text/javascript"),
        "/style.css":("style.css","text/css"),"/logo.svg":("logo.svg","image/svg+xml")}


def select_folder():
    code="""import tkinter as t
from tkinter import filedialog
win=t.Tk()
win.withdraw()
win.attributes("-topmost",True)
print(filedialog.askdirectory(parent=win,title="Voxel için proje klasörü seç",mustexist=True))
win.destroy()"""
    return subprocess.check_output([sys.executable,"-I","-X","utf8","-c",code],creationflags=FLAGS,
                                   timeout=180).decode().strip()


def mobile_api(uid,path,body):
    if path in esitle.ROUTES:
        return esitle.handle(uid,path,body)
    if uid not in link.sessions:
        session=ajan.Session(engine,True)
        session.pc_access=link.links[uid].pc_access
        session.authorized_windows=lambda:pc.desk.selected
        if projects:
            session.changed=projects.changed
        session.device=lambda:uid
        link.sessions[uid]=session
    return api(link.sessions[uid],path,body)


def api(s,path,data):
    if s.mobile or path in {"state","read","files","send","select","upload","undo","new","projects","backup"}:
        with s.mutex:
            if projects and "project" in data and data["project"]!=projects.ident(s.root):
                raise ValueError("Etkin proje değişti. Yeni projeyi kontrol et.")
            return action_for(s,path,data)
    return action_for(s,path,data)


def action_for(s,path,data):
    restricted=s.mobile and not s.pc_access
    if projects and restricted and s.root!=dosya.PHONE:
        if not projects.ident(s.root) or projects.get(projects.ident(s.root),True)!=s.root:
            raise ValueError("Proje izni kapalı.")
    if path=="state":
        result=s.summary()
        result["modelLabel"]=engine.label(result.get("mode")=="coder")
        result["media"]=True
        if s.mobile:
            result["pcAccess"]=s.pc_access
            result["transferVersion"]=esitle.pending(s.device())
            result["messageVersion"]=s.message_version
            if data.get("messageVersion")==s.message_version:
                del result["messages"]
        if projects:
            uid=projects.ident(s.root)
            result.update(project=uid,sync=projects.status.get(uid,{}) if projects.items.get(uid,{}).get("backup") else {})
        if not s.mobile:
            result["trained"]=engine.trained
            result["modelProfile"]=engine.profile
            hosts=link.hosts()
            latest=esitle.latest(s.device())
            if latest:result["lastDelivery"]=esitle.delivery_text(latest)
            result.update(hosts=hosts,inviteChannel=next((h["channel"] for h in hosts if not h["label"]),""),
                          demo=s.root==dosya.ATOLYE,hotkey=mini.registered)
        return result
    if path=="mode":
        with s.mutex:
            s.idle()
            if data["mode"] not in {"assistant","coder"}:
                raise ValueError("Geçersiz mod.")
            s.mode=data["mode"]
    elif path=="send":
        s.ask(data["text"],data.get("mode","coder" if data.get("agent") is True else "assistant"),data.get("file",""),data.get("image",""),data.get("media",""))
    elif path=="decide":
        s.decide(data["id"],data.get("allow") is True)
    elif path=="stop":
        s.cancel()
    elif path=="files":
        return dict(files=s.names())
    elif path=="read":
        s.guard(data["name"])
        return dict(text=dosya.read(s.root,data["name"]))
    elif path=="projects" and projects:
        return dict(items=projects.listing(restricted),current=projects.ident(s.root))
    elif path=="select" and projects:
        with s.mutex:
            s.reset(projects.get(data["id"],restricted))
    elif path=="attachment":
        return medya.attachment(s,data)
    elif path=="upload":
        with s.mutex:
            s.idle()
            name=data["name"]
            if not dosya.valid_name(name) or "/" in name or "\\" in name:
                raise ValueError("Dosya adı geçersiz.")
            p=dosya.safe_path(s.root,name)
            i=1
            while p.exists():
                i+=1
                p=dosya.safe_path(s.root,f"{Path(name).stem}-{i}{Path(name).suffix}")
            ch=dosya.proposal(s.root,p.name,data["text"])
            if s.mobile:
                s.guard(p.name)
                if projeler.SENSITIVE.search(data["text"]):
                    raise ValueError("Bu dosyada gizli bilgi olabilir.")
            s.changes.append(ch.save(s.root))
            s.changed(s.root)
            s.event("step","Kopya eklendi • "+p.name)
            return dict(name=p.name)
    elif path=="undo":
        with s.mutex:
            s.undo_last()
    elif path=="new":
        with s.mutex:
            s.reset()
    elif s.mobile:
        raise ValueError("Bu özellik sadece bilgisayarda kullanılabilir.")
    elif path=="media":
        root=medya.folder(s)
        op=data["op"]
        if op=="open":os.startfile(str(root))
        elif op=="manifest":
            result=esitle.handle("local-media",op,data,local_root=root)
            sync=medya.shared(s)
            if sync:
                from_phone=[dict(i,name="Telefon:"+i["name"]) for i in esitle.manifest(sync)
                            if Path(i["name"]).suffix.lower() in medya.DOC|medya.PIC|medya.MOV]
                result["items"]=from_phone+result["items"]
                result["sync"]=True
            return result
        elif op=="attach":
            name=data["name"]
            base,rel=medya.locate(s,name)
            src=medya.source(base,rel)
            sync=medya.shared(s)
            if sync and base!=sync:
                with esitle.lock:
                    for item in esitle.manifest(sync):
                        if item["hash"]==esitle.version(src) and Path(item["name"]).suffix.lower()==src.suffix.lower():
                            return dict(name="Telefon:"+item["name"])
                    name="Telefon:"+s.send_phone(src,sync.name)
            return dict(name=name)
        elif op=="send":
            uid=data["channel"]
            with link.lock:
                if uid not in link.links:raise ValueError("Eşleşmiş cihazı seç.")
            src=medya.source(root,data["name"])
            with esitle.lock:
                target=esitle.path_in(esitle.folder(uid),src.name)
                if target.is_file() and esitle.version(target)==esitle.version(src):
                    return dict(name=src.name,existing=True)
            return dict(name=s.send_phone(src,uid))
        elif op=="reuse":
            src=medya.source(*medya.locate(s,data["name"]))
            if esitle.version(src)!=data["hash"]:raise ValueError("Dosya değişti. Tekrar seç.")
            return dict(name=data["name"])
        elif op=="create":return dict(name=medya.create(root,**data["options"]))
        elif op in {"manifest","uploadStart","uploadPart","uploadEnd"}:
            if op=="uploadStart" and (Path(data["name"]).suffix.lower() not in medya.DOC|medya.PIC|medya.MOV or data.get("base")):
                raise ValueError("Belge veya medya seç. Mevcut dosyaların üzerine yazılmaz.")
            return esitle.handle("local-media",op,data,local_root=root)
        else:raise ValueError("Geçersiz medya işlemi.")
    elif path=="projectSettings":
        uid=data["id"]
        with link.lock:
            for mobile in link.sessions.values():
                with mobile.mutex:
                    if projects.ident(mobile.root)==uid and data["phone"] is not True:
                        mobile.cancel()
                        if mobile.active:
                            raise ValueError("Telefon görevi durduruluyor. Biraz sonra tekrar dene.")
                        mobile.reset(dosya.PHONE)
            projects.update(uid,data["phone"] is True,data["backup"] is True,data.get("drive") is True)
    elif path=="backup":
        projects.changed(s.root)
    elif path=="windows":
        return dict(items=masaustu.windows(),selected=list(s.desk.selected))
    elif path=="access":
        with s.mutex:
            s.idle()
            s.desk.configure(data["ids"])
    elif path=="mini":
        mini.toggle.set()
    elif path=="folder":
        s.idle()
        target=data.get("target")
        folder={"default":dosya.ATOLYE,"mobile":dosya.PHONE}.get(target)
        if not folder:
            folder=select_folder()
        if folder:
            with s.mutex:
                s.idle()
                checked=dosya.safe_root(folder)
                projects.add(checked,data.get("share") is True,data.get("backup") is True,False)
                s.reset(checked)
    elif path=="open":
        target=data.get("target")
        if target=="cloud":
            webbrowser.open(projeler.WEB)
        elif target=="code":
            code=Path(os.getenv("LOCALAPPDATA",""))/"Programs"/"Microsoft VS Code"/"Code.exe"
            if not code.is_file():
                raise ValueError("VS Code bulunamadı.")
            subprocess.Popen([str(code),str(s.root)],creationflags=FLAGS)
        else:
            os.startfile(str({"notes":dosya.NOTES,"help":BASE/"KURULUM.txt","train":BASE/"EGITIM.txt",
                              "data":DATA,"work":s.root,"backups":projeler.LOCAL}[target]))
    elif path in {"lessons","training"}:
        with s.mutex:
            s.idle()
            if projects and data.get("project")!=projects.ident(s.root):
                raise ValueError("Etkin proje değişti. Ayarları yeniden aç.")
            if path=="training":
                pool=ajan.EXAMPLES if data.get("manual") is True else gorev.Lessons(s.root).examples
                if data.get("exercise") is True:pool=dosya.DATA/"alistirma"/"ornekler.jsonl"
                return egitim.manage(pool,data)
            return gorev.Lessons(s.root).settings(data.get("enabled"),data.get("clear") is True,
                                                  data.get("training"),data.get("erase") is True)
    elif path=="prefs":
        if "text" in data:
            dosya.atomic(ajan.PREF,data["text"][:1200].encode())
        return dict(text=ajan.get_prefs())
    elif path=="example":
        ajan.save_example(data["question"],data["answer"])
    elif path=="deviceAccess":
        link.access(data["channel"],data["allow"])
    elif path=="prefer":
        link.prefer(data["channel"])
    elif path=="shareFolder":
        with link.lock:
            if data["channel"] not in link.links:
                raise ValueError("Cihaz eşleşmemiş.")
            os.startfile(str(esitle.folder(data["channel"])))
    elif path=="installMenu":
        gonder.install()
    elif path=="connect":
        return link.enable()
    elif path=="relay":
        return link.handle(data,mobile_api)
    elif path=="disconnect":
        link.remove(data.get("channel"))
    elif path=="quit":
        exit_event.set()
    else:
        raise ValueError("Bilinmeyen işlem.")
    return dict(ok=True)


class Handler(BaseHTTPRequestHandler):
    server_version="Voxel"
    sys_version=""
    def log_message(self,*args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def reply(self,content,code=200,mime="application/json"):
        if isinstance(content,dict):
            content=json.dumps(content,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; connect-src 'self' https://0.peerjs.com wss://0.peerjs.com; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(content)
        except OSError:
            pass

    def valid(self):
        host="127.0.0.1:"+str(self.server.server_port)
        return self.headers.get("Host")==host and self.headers.get("Origin","http://"+host)=="http://"+host

    def do_GET(self):
        if not self.valid() or self.path not in ASSETS:
            return self.reply({},404)
        name,kind=ASSETS[self.path]
        self.reply((WEB/name).read_bytes(),mime=kind)

    def do_POST(self):
        if not self.valid() or not self.path.startswith("/api/") or self.headers.get_content_type()!="application/json":
            # Windows can reset a connection closed with unread POST data before
            # the client gets the 403. Drain small bodies without parsing them.
            try:
                length=int(self.headers.get("Content-Length",0))
                if 0<length<=4096:
                    self.rfile.read(length)
            except (ValueError,OSError):
                pass
            return self.reply({},403)
        try:
            action=self.path[5:]
            length=int(self.headers.get("Content-Length",0))
            if not 0<length<=4800000:
                raise ValueError("İstek boyutu geçersiz.")
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):
                raise ValueError("Geçersiz istek.")
            key=pc_token
            if not key or not secrets.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+key).encode()):
                return self.reply(dict(error="Oturum kapandı. Yeniden bağlan."),401)
            self.reply(api(pc,action,data))
        except (KeyError,TypeError,AttributeError,UnicodeError):
            self.reply(dict(error="İstek veya metin biçimi geçersiz."),400)
        except Exception as exc:
            self.reply(dict(error=str(exc)[:380]),400)


class LocalHTTP(ThreadingHTTPServer):
    allow_reuse_address=False

    def server_bind(self):
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


def server(port):
    h=LocalHTTP(("127.0.0.1",port),Handler)
    threading.Thread(target=h.serve_forever,daemon=True).start()
    return h


def pc_url(key):
    return f"http://127.0.0.1:{LOCAL_PORT}/#key="+key+("&phone=1" if "--phone" in sys.argv else "")


def reopen():
    try:
        key=json.loads(RUNTIME.read_text(encoding="utf8"))["key"]
        conn=http.client.HTTPConnection("127.0.0.1",LOCAL_PORT,timeout=2)
        conn.request("POST","/api/state","{}",{"Content-Type":"application/json","Authorization":"Bearer "+key})
        response=conn.getresponse()
        if response.status==200:
            state=json.loads(response.read())
            if state.get("modelProfile") != engine.profile:
                raise SystemExit("Diğer Voxel açık. Güç düğmesiyle kapatıp istediğin sürümü aç.")
            webbrowser.open(pc_url(key))
            return True
    except Exception:
        pass
    return False


def start_engine():
    engine.start()
    while engine.ready and not exit_event.wait(1):
        if engine.proc.poll() is not None:
            engine.ready=False
            engine.status="Motor durdu. Voxel’i kapatıp tekrar aç."


def main():
    global projects, link
    try:
        local=server(LOCAL_PORT)
    except OSError:
        if reopen():
            return
        raise RuntimeError("18764 portu kullanımda. Açık Voxel penceresini kontrol et.")
    child_guard()
    projects=projeler.Projects()
    link=Devices(DATA/"cihazlar.dat")
    pc.device=lambda:next(iter(link.links),None)
    pc.android=lambda:next((uid for uid,h in link.links.items() if h.label.startswith("Voxel Android · ")),None)
    pc.changed=projects.changed
    sync=threading.Thread(target=projects.run,args=(exit_event,),daemon=True)
    sync.start()
    dosya.atomic(RUNTIME,json.dumps(dict(key=pc_token)).encode())
    print("VOXEL   |   Assistant",engine.label(False),"  ·  Coder",engine.label(True))
    print("Bu pencereyi açık tut. Kapatmak için alt menüdeki güç düğmesini kullan.")
    previous=signal.signal(signal.SIGINT,lambda *_:exit_event.set())
    try:
        threading.Thread(target=start_engine,daemon=True).start()
        if "--no-browser" not in sys.argv:
            webbrowser.open(pc_url(pc_token))
        try:
            mini.run(pc,exit_event,lambda:webbrowser.open(pc_url(pc_token)))
        except Exception as exc:
            print("Mini pencere açılamadı.",exc)
            while not exit_event.wait(.5):
                pass
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGINT,previous)
        exit_event.set()
        pc.cancel()
        with link.lock:
            for mobile in link.sessions.values():
                mobile.cancel()
        engine.close()
        projects.wake.set()
        sync.join(timeout=12)
        RUNTIME.unlink(missing_ok=True)
        for h in (local,):
            h.shutdown()
            h.server_close()

if __name__=="__main__":
    main()

