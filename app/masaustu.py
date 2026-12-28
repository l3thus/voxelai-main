"""Yalnız bilgisayarda seçilen pencereye yönelik, adım başına onaylı giriş."""
import base64
import ctypes as c
from ctypes import wintypes as w
import io
import os
import sys
import time
from motor import BASE

sys.path.insert(0,str(BASE/"app"/"pillow"))
from PIL import ImageGrab, Image

user=c.WinDLL("user32",use_last_error=True)
user.GetForegroundWindow.restype=w.HWND
user.WindowFromPoint.restype=w.HWND
user.WindowFromPoint.argtypes=[w.POINT]
user.GetAncestor.restype=w.HWND
user.GetAncestor.argtypes=[w.HWND,w.UINT]
user.SetThreadDpiAwarenessContext.restype=c.c_void_p
SHORTCUTS={"enter":[13],"tab":[9],"esc":[27],"backspace":[8],"left":[37],"right":[39],"up":[38],"down":[40],
           "ctrl+a":[17,65],"ctrl+s":[17,83],"ctrl+z":[17,90],"ctrl+f":[17,70],"shift+tab":[16,9]}
POINTER={"move":"Fareyi götür","click":"Sol tıkla","double":"Çift tıkla","right":"Sağ tıkla",
         "scroll_up":"Yukarı kaydır","scroll_down":"Aşağı kaydır"}


def identify(number):
    hwnd=w.HWND(number)
    pid=w.DWORD()
    user.GetWindowThreadProcessId(hwnd,c.byref(pid))
    title=c.create_unicode_buffer(512)
    user.GetWindowTextW(hwnd,title,512)
    label=title.value.strip()
    if (not pid.value or pid.value==os.getpid() or not label or not user.IsWindowVisible(hwnd)
        or any(n in label.casefold() for n in ("voxel ·","astra ·","program manager","windows security",
        "windows güvenliği","keepass","bitwarden","1password","user account control","kullanıcı hesabı denetimi"))):
        raise ValueError("Bu pencereye erişilemiyor.")
    return dict(id=f"{number}-{pid.value}",title=label)


def windows():
    out=[]
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def each(h,_):
        try:
            out.append(identify(h))
        except ValueError:
            pass
        return True
    user.EnumWindows(each,0)
    return out


def jpeg(image):
    image.thumbnail((1050,740),Image.Resampling.LANCZOS)
    buf=io.BytesIO()
    image.convert("RGB").save(buf,format="JPEG",quality=88)
    return "data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode("ascii")


def image_input(data):
    if not isinstance(data,str) or len(data)>4500000 or not data.startswith(("data:image/png;base64,","data:image/jpeg;base64,","data:image/webp;base64,")):
        raise ValueError("PNG, JPEG veya WebP görseli seç.")
    try:
        with Image.open(io.BytesIO(base64.b64decode(data.split(",",1)[1],validate=True)),formats=("JPEG","PNG","WEBP")) as im:
            if im.width*im.height>18_000_000:
                raise ValueError("Görsel çok büyük.")
            return jpeg(im)
    except Exception:
        raise ValueError("Görsel okunamadı. Daha küçük bir ekran görüntüsü dene.")


class KEY(c.Structure):
    _fields_=[("vk",w.WORD),("scan",w.WORD),("flags",w.DWORD),("time",w.DWORD),("extra",c.c_size_t)]
class MOUSE(c.Structure):
    _fields_=[("x",w.LONG),("y",w.LONG),("data",w.DWORD),("flags",w.DWORD),("time",w.DWORD),("extra",c.c_size_t)]
class INPUTDATA(c.Union):
    _fields_=[("key",KEY),("mouse",MOUSE)]
class INPUT(c.Structure):
    _fields_=[("type",w.DWORD),("data",INPUTDATA)]


def send(events):
    packet=(INPUT*len(events))(*events)
    if user.SendInput(len(packet),packet,c.sizeof(INPUT))!=len(packet):
        raise ValueError("Windows bu pencereye girişi kabul etmedi.")


def keystroke(key=0,scan=0,up=False):
    return INPUT(1,INPUTDATA(key=KEY(key,scan,(4 if scan else 0)+(2 if up else 0),0,0)))


def normalize(value):
    v=int(value)
    if not 0<=v<=1000:
        raise ValueError("Koordinatlar 0–1000 aralığında olmalı.")
    return v


def rect(hwnd):
    r=w.RECT()
    if not user.GetWindowRect(hwnd,c.byref(r)) or not 16<r.right-r.left<=8192 or not 16<r.bottom-r.top<=8192:
        raise ValueError("Pencere boyutunu kontrol et.")
    return r.left,r.top,r.right-r.left,r.bottom-r.top


def target_id(key):
    if not isinstance(key,str) or not key.split("-")[0].isdigit():
        raise ValueError("Önce bir uygulama seç.")
    n=int(key.split("-")[0])
    info=identify(n)
    if info["id"]!=key:
        raise ValueError("Pencere değişmiş. Yeniden seç.")
    return n,info


def focus(number,stop):
    hwnd=w.HWND(number)
    if user.IsIconic(hwnd):
        user.ShowWindow(hwnd,9)
    user.SetForegroundWindow(hwnd)
    for i in range(60):
        if stop.wait(.10) or user.GetAsyncKeyState(27)&0x8000:
            raise InterruptedError
        if user.GetForegroundWindow()==number:
            return
    raise ValueError("Pencere öne gelemedi. Onaydan hemen sonra hedefe Alt+Tab ile geç.")


class Desk:
    def __init__(self):
        self.selected={}
        self.frames={}

    def configure(self,ids):
        if not isinstance(ids,list) or len(ids)>6:
            raise ValueError("En fazla 6 pencere seç.")
        self.selected={key:target_id(key)[1]["title"] for key in ids}
        self.frames.clear()

    def act(self,session,fn,args):
        key=args["window"]
        if key not in self.selected or (session.mobile and (not session.pc_access or key not in session.authorized_windows())):
            raise ValueError("Pencere için yerel erişim verilmemiş.")
        number,info=target_id(key)
        hwnd=w.HWND(number)
        title=info["title"]
        user.SetThreadDpiAwarenessContext(c.c_void_p(-4))
        if fn=="observe_window":
            session.confirm("view",title,"Pencereyi öne getir ve görüntüsünü yerel modele göster.",
                            "Özel bilgi görünmediğini kontrol et. Görüntü diske kaydedilmez.")
            focus(number,session.stop)
            target_id(key)
            box=rect(hwnd)
            image=ImageGrab.grab(window=number)
            if image.size[0]<16 or image.size[1]<16:
                raise ValueError("Windows görüntü sağlamadı.")
            data=jpeg(image)
            self.frames[key]=(box,title,data,time.monotonic())
            session.event("step","Pencereye bakıldı • "+title)
            return data
        if key not in self.frames:
            raise ValueError("Önce observe_window ile pencereyi gör.")
        box,caption,image,stamp=self.frames[key]
        point=None
        if fn=="pointer":
            kind=args["action"]
            x,y=normalize(args["x"]),normalize(args["y"])
            label=POINTER[kind]+f" • {x}, {y}"
            point=[x,y]
        elif fn=="type_text":
            value=args["text"]
            if not 1<=len(value)<=800 or any(not ch.isprintable() for ch in value):
                raise ValueError("Tek satırlık görünür metin gerekli.")
            label="Odaktaki alana yaz\n"+value
        elif fn=="press_key":
            keys=SHORTCUTS[args["key"].lower()]
            label="Tuş • "+args["key"]
        else:
            raise ValueError("Geçersiz masaüstü işlemi.")
        if time.monotonic()-stamp>180 or title!=caption:
            raise ValueError("Önizleme eski. Pencereyi yeniden gör.")
        session.confirm("desktop",title,label,"Hedefi kontrol et. İşlemi kesmek için Esc tuşunu basılı tut.",
                        image=image,point=point)
        focus(number,session.stop)
        if session.stop.wait(.3) or user.GetAsyncKeyState(27)&0x8000:
            raise InterruptedError
        if (key not in self.selected or target_id(key)[1]["title"]!=caption or
            rect(hwnd)!=box or user.GetForegroundWindow()!=number or time.monotonic()-stamp>180):
            raise ValueError("Pencere değişti. Tekrar gözlemle.")
        self.frames.pop(key,None)
        if point:
            px=box[0]+round(x*(box[2]-1)/1000)
            py=box[1]+round(y*(box[3]-1)/1000)
            def hit():
                return user.GetAncestor(user.WindowFromPoint(w.POINT(px,py)),2)==number
            if not hit() or not user.SetCursorPos(px,py) or not hit():
                raise ValueError("Tıklama noktası seçilen pencerede değil.")
            if kind.startswith("scroll"):
                send([INPUT(0,INPUTDATA(mouse=MOUSE(0,0,360 if kind=="scroll_up" else -360,2048,0,0)))])
            elif kind!="move":
                flags=[8,16] if kind=="right" else [2,4]
                if kind=="double": flags*=2
                send([INPUT(0,INPUTDATA(mouse=MOUSE(0,0,0,f,0,0))) for f in flags])
        elif fn=="type_text":
            buf=value.encode("utf-16-le")
            send([keystroke(scan=int.from_bytes(buf[i:i+2],"little"),up=up) for i in range(0,len(buf),2) for up in (False,True)])
        else:
            send([keystroke(key=k) for k in keys]+[keystroke(key=k,up=True) for k in reversed(keys)])
        session.event("step","Giriş gönderildi • "+title,detail=label)
        return "Input sent. To verify or act again, call observe_window first."

