"""Voxel · /ai ile cihaz başına tek kullanımlık eşleştirme. Ek sunucu veya gelen bağlantı noktası yok."""
import sys, secrets, threading, time, ctypes, json
from dosya import atomic
import esitle
from motor import BASE
sys.path.insert(0,str(BASE/"app"/"vendor"))
import segno

WEB="https://burak-yucel.com.tr/ai/"
ALLOWED=esitle.ROUTES|{"attachment","mode","state","send","decide","stop","files","read","projects","select","upload","undo","new"}


class Link:
    def __init__(self):
        self.lock=threading.RLock()
        self.pc_access=False
        self.close()

    def running(self):
        return bool(self.channel and self.expires>time.monotonic())

    def enable(self):
        with self.lock:
            self.close()
            self.pin=secrets.token_urlsafe(32)
            self.channel=secrets.token_hex(20)
            self.expires=time.monotonic()+300
            qr=segno.make(WEB+"#v="+self.pin,micro=False,error="m")
            return dict(url=WEB,pin=self.pin,image=qr.png_data_uri(scale=6),channel=self.channel)

    def pair(self,code):
        with self.lock:
            if not self.running() or not self.pin or self.attempts>=5:
                raise ValueError("Kod geçersiz veya süresi doldu. Bilgisayardan yeni kod al.")
            self.attempts+=1
            if not secrets.compare_digest(self.pin.encode(),str(code).encode()):
                raise ValueError("Eşleştirme kodu yanlış.")
            self.pin=""
            self.token=secrets.token_urlsafe(36)
            self.paired=True
            self.expires=time.monotonic()+8*3600
            return self.token

    def close(self):
        with self.lock:
            self.channel=self.token=self.pin=""
            self.expires=0
            self.paired=False
            self.attempts=0

    def handle(self,envelope,dispatch):
        with self.lock:
            if not self.running() or envelope.get("channel")!=self.channel:
                return dict(status=401,error="Eşleştirme sona erdi.")
            path=envelope.get("route")
            body=envelope.get("payload",{})
            if not isinstance(body,dict):
                return dict(status=400,error="Geçersiz istek.")
            if path=="pair":
                try:
                    return dict(status=200,result=dict(key=self.pair(body.get("pin"))))
                except ValueError as e:
                    return dict(status=401,error=str(e))
            if not self.token or not secrets.compare_digest(str(envelope.get("auth")).encode(),self.token.encode()):
                return dict(status=401,error="Oturum kapandı. QR kodu yeniden tara.")
            if path not in ALLOWED:
                return dict(status=403,error="Bu özelliği bilgisayardan kullan.")
            try:
                return dict(status=200,result=dispatch(path,body))
            except ValueError as exc:
                return dict(status=400,error=str(exc)[:320])
            except Exception:
                return dict(status=400,error="İşlem tamamlanamadı. Dosya ve bağlantı durumunu kontrol et.")

# Anahtarlar yalnız mevcut Windows hesabınca açılabilsin.
def protect(data, decrypt=False):
    class Blob(ctypes.Structure):
        _fields_=[("size",ctypes.c_uint32),("ptr",ctypes.c_void_p)]
    src=Blob(len(data),ctypes.cast(ctypes.c_char_p(data),ctypes.c_void_p))
    out=Blob()
    api=ctypes.windll.crypt32
    fn=api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.ptr,out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.ptr))


class Devices:
    def __init__(self,path=None):
        self.lock=threading.RLock()
        self.path=path
        self.links={}
        self.sessions={}
        self.invite=None
        if path and path.exists():
            for item in json.loads(protect(path.read_bytes(),True)):
                link=Link()
                link.channel=item["channel"]
                link.secret=item["secret"]
                link.token=item["token"]
                link.label=item["label"]
                link.pc_access=item.get("pc_access") is True
                link.expires=float("inf")
                link.paired=True
                self.links[link.channel]=link

    def save(self,links):
        if self.path:
            data=[dict(channel=l.channel,secret=l.secret,token=l.token,label=l.label,pc_access=l.pc_access)
                  for l in links.values() if l.paired]
            atomic(self.path,protect(json.dumps(data).encode()))

    def enable(self):
        with self.lock:
            if len(self.links)>=12:
                raise ValueError("Önce kullanmadığın bir cihazı kaldır.")
            self.invite=Link()
            info=self.invite.enable()
            self.invite.secret=info["pin"]
            return info

    def hosts(self):
        with self.lock:
            active=list(self.links.values())
            if self.invite and self.invite.running():
                active.append(self.invite)
            return [dict(channel=l.channel,pin=l.secret,label=l.label if l.paired else "",pcAccess=l.pc_access) for l in active]

    def access(self,uid,allow):
        with self.lock:
            link=self.links.get(uid)
            if not link or not link.label.startswith("Voxel Android · "):
                raise ValueError("Eşleşmiş Android uygulamasını seç.")
            old=link.pc_access
            link.pc_access=allow is True
            try:self.save(self.links)
            except Exception:
                link.pc_access=old
                raise
            if uid in self.sessions:
                s=self.sessions.pop(uid)
                s.pc_access=False
                s.cancel()

    def prefer(self,uid):
        with self.lock:
            if uid not in self.links:
                raise ValueError("Cihaz eşleşmemiş.")
            ordered={uid:self.links[uid],**self.links}
            self.save(ordered)
            self.links=ordered

    def remove(self,channel=None):
        with self.lock:
            remaining={k:v for k,v in self.links.items() if channel and k!=channel}
            self.save(remaining)
            if self.invite and (not channel or channel==self.invite.channel):
                self.invite=None
            for uid in self.links.keys()-remaining.keys():
                self.links[uid].close()
                esitle.discard(uid)
                if uid in self.sessions:
                    self.sessions[uid].pc_access=False
                    self.sessions.pop(uid).cancel()
            self.links=remaining

    def handle(self,data,dispatch):
        uid=data.get("channel")
        if data.get("route") in esitle.ROUTES:
            # Hashing a large file must not hold up another device's QR or status.
            with self.lock:
                link=self.links.get(uid)
            if not link:
                return dict(status=401,error="Bu cihazın erişimi kapalı.")
            return link.handle(data,lambda path,body:dispatch(uid,path,body))
        with self.lock:
            link=self.links.get(uid)
            if not link and self.invite and uid==self.invite.channel:
                link=self.invite
            if not link:
                return dict(status=401,error="Bu cihazın erişimi kapalı.")
            reply=link.handle(data,lambda path,body:dispatch(uid,path,body))
            if data["route"]=="pair" and reply["status"]==200:
                self.invite=None
                # Yeni istemciler QR sırrını saklamaz. Eski siteyle geçici uyumluluk.
                if data["payload"].get("remember") is True:
                    link.secret=secrets.token_urlsafe(32)
                    reply["result"]["secret"]=link.secret
                link.label=str(data["payload"].get("device") or "Tarayıcı")[:32]+" · "+uid[:5]
                link.expires=float("inf")
                updated={**self.links,uid:link}
                self.save(updated)
                self.links=updated
            return reply
