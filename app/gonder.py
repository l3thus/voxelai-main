"""Windows Gezgini • seçilen dosyayı varsayılan cihazın kuyruğuna kopyala."""
import ctypes
from pathlib import Path
import sys
import winreg
from motor import DATA
from telefon import Devices
import esitle

REG=r"Software\Classes\*\shell\VoxelTelefon"

def install():
    exe=Path(sys.executable).with_name("pythonw.exe")
    if not exe.is_file():
        raise ValueError("pythonw.exe bulunamadı.")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,REG) as key:
        winreg.SetValueEx(key,"",0,winreg.REG_SZ,"Voxel ile telefona gönder")
        winreg.SetValueEx(key,"Icon",0,winreg.REG_SZ,str(Path(__file__).with_name("voxel.ico")))
        winreg.SetValueEx(key,"MultiSelectModel",0,winreg.REG_SZ,"Document")
        with winreg.CreateKey(key,"command") as cmd:
            winreg.SetValueEx(cmd,"",0,winreg.REG_SZ,f'"{exe}" -B -X utf8 "{Path(__file__).resolve()}" "%1"')

def send(path):
    devices=Devices(DATA/"cihazlar.dat")
    if not devices.links:
        raise ValueError("Önce Voxel üzerinden bir cihaz eşleştir.")
    uid=next(iter(devices.links))
    esitle.send(path,uid)

if __name__=="__main__":
    try:
        if sys.argv[1]=="--install":
            install()
        elif sys.argv[1]=="--remove":
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER,REG+r"\command")
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER,REG)
        else:
            send(Path(sys.argv[1]))
    except Exception as exc:
        if Path(sys.executable).stem.lower()!="pythonw":
            raise
        ctypes.windll.user32.MessageBoxW(None,str(exc),"Voxel",16)
