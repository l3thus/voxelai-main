"""Onaylanmış, süre sınırlı PowerShell görevleri."""
import ctypes
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from motor import FLAGS

PS=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
WARN="Komut normal Windows hesabınla çalışır. Proje dışındaki dosyalara ve internete erişebilir. Komutların etkisi Geri al ile geri dönmez."
HIDDEN=re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def validate(command):
    if not isinstance(command,str) or not command.strip() or len(command)>4000 or HIDDEN.search(command):
        raise ValueError("Görünen karakterlerle en fazla 4.000 karakterlik bir komut kullan.")
    if "\r" in command.replace("\r\n",""):
        raise ValueError("Geçersiz satır sonu.")
    return command.replace("\r\n","\n")


def run(root,cmd,stop,timeout=120):
    cmd=validate(cmd)
    # GUI uygulamasını PowerShell tek başına beklemez. Test bitene kadar
    # boruyu açık tut ve Unity'nin gerçek çıkış kodunu üst sürece ilet.
    import kanit
    if kanit.UNITY.fullmatch(cmd.strip()):
        cmd=cmd.strip()+" | Out-Null\nif ($null -eq $LASTEXITCODE) { exit 1 }\nexit $LASTEXITCODE"
    args=[str(PS),"-NoLogo","-NoProfile","-NonInteractive","-Command",
          "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)\n$OutputEncoding=[Console]::OutputEncoding\n"+cmd]
    return execute(root,args,stop,timeout)


def execute(root,args,stop,timeout):
    if stop.is_set():
        raise InterruptedError
    env={k:v for k,v in os.environ.items() if k.upper() in {
        "SYSTEMROOT","WINDIR","TEMP","TMP","PATH","USERPROFILE","LOCALAPPDATA","APPDATA",
        "COMSPEC","PATHEXT","HOMEDRIVE","HOMEPATH","PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMDATA",
        "SYSTEMDRIVE","NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE","PROGRAMW6432","COMMONPROGRAMFILES"}}
    env.update(PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",GIT_TERMINAL_PROMPT="0",NO_COLOR="1")
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateJobObjectW.restype=w.HANDLE
    job=w.HANDLE(kernel.CreateJobObjectW(None,None))
    flags=(ctypes.c_ubyte*144)()
    ctypes.c_ulong.from_buffer(flags,16).value=0x2000
    if not job or not kernel.SetInformationJobObject(job,9,ctypes.byref(flags),len(flags)):
        if job: kernel.CloseHandle(job)
        raise OSError("İşlem grubu kurulamadı.")
    with tempfile.TemporaryFile() as out:
        child=None
        end=time.monotonic()+timeout
        failure=None
        try:
            child=subprocess.Popen(args,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=out,
                                   stderr=subprocess.STDOUT,creationflags=FLAGS)
            if not kernel.AssignProcessToJobObject(job,w.HANDLE(int(child._handle))) and child.poll() is None:
                child.kill()
                raise OSError("İşlem grubuna eklenemedi.")
            while child.poll() is None:
                if stop.wait(.12):
                    raise InterruptedError
                if time.monotonic()>end or os.fstat(out.fileno()).st_size>4_000_000:
                    failure="Süre veya çıktı sınırına ulaşıldı."
                    break
        finally:
            kernel.CloseHandle(job)
            if child is not None:
                child.wait(timeout=5)
        size=os.fstat(out.fileno()).st_size
        out.seek(max(0,size-12000))
        result=out.read(12000).decode("utf-8","replace").replace("\r\r\n","\n").replace("\r\n","\n").strip()
        prefix=failure or f"Çıkış kodu {child.returncode}"
        if size>12000:
            prefix+=" • Son 12 KB"
        return prefix+"\n"+result

