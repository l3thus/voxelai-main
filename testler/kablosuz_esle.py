"""Kablosuz ADB için tek kullanımlık kodu yalnız yerel adb işlemine ilet."""
from pathlib import Path
import subprocess, re, tkinter as tk, ipaddress
adb=Path(__file__).resolve().parents[1]/"veri/android-tools/platform-tools/adb.exe"
def run(*args,code=None):
    return subprocess.run([str(adb),*args],input=code,capture_output=True,text=True,timeout=24,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout
win=tk.Tk()
win.title("Voxel · A34 kablosuz test")
win.attributes("-topmost",True)
win.geometry("+350+230")
win.option_add("*Font","{Segoe UI} 12")
def label(s):
    tk.Label(win,text=s,justify="left").pack(anchor="w",padx=24,pady=6)
label("Telefonda “Eşleştirme koduyla cihaz eşleştir” ekranını açık tut.")
label("Eşleştirme ekranındaki IP adresi ve bağlantı noktası")
address=tk.Entry(win,width=33)
address.pack(anchor="w",padx=24)
try:
    services=run("mdns","services")
    pairs=re.findall(r"_adb-tls-pairing\._tcp\s+([\d.:]+)",services)
    if len(pairs)==1:address.insert(0,pairs[0])
except Exception:pass
label("6 haneli Wi-Fi eşleştirme kodu")
pin=tk.Entry(win,show="•",width=12)
pin.pack(anchor="w",padx=24)
status=tk.Label(win,text="Kod kaydedilmez. Bağlantı kurulunca pencere kapanır.")
status.pack(padx=24,pady=8)
def pair(event=None):
    addr=address.get().strip()
    code=pin.get().strip()
    try:
        ip,port=addr.split(":")
        assert ipaddress.IPv4Address(ip).is_private and 0<int(port)<65536 and re.fullmatch("[0-9]{6}",code)
    except (AssertionError,ValueError):
        status.config(text="IP:port ve 6 haneli kodu kontrol et.")
        return
    status.config(text="Eşleştiriliyor…")
    win.update_idletasks()
    try:
        if "Successfully paired" in run("pair",addr,code=code+"\n"):
            print("PAIRED",flush=True)
            win.destroy()
            return
    except Exception:pass
    pin.delete(0,"end")
    status.config(text="Bağlanamadı. Yeni eşleştirme portunu ve kodunu gir.")
tk.Button(win,text="Eşleştir",command=pair).pack(pady=12)
win.bind("<Return>",pair)
(pin if address.get() else address).focus_force()
win.after(300000,win.destroy)
win.mainloop()
