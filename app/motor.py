"""Voxel'in yerel llama.cpp işlemi. Ağ istekleri yalnızca loopback'e gider."""
import ctypes
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time
import surum

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "veri"
DATA.mkdir(exist_ok=True)
EXE = BASE / "motor" / "llama-server.exe"
MODEL = BASE / "model" / "Voxel.gguf"
QWEN = MODEL.with_name("Qwen3.5-9B-Q4_K_M.gguf")
LORA = MODEL.with_name("Voxel-1798326291.gguf")
ASSISTANT_LORA = MODEL.with_name("Voxel-1798331470.gguf")
LORA_500 = MODEL.with_name("Voxel-1798328960.gguf")
VISION = BASE / "model" / "voxel-vision.gguf"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JOB = None

def free_vram():
    """En boş NVIDIA kartındaki MiB. Sorgu desteklenmiyorsa otomatik ayarı koru."""
    if os.name!="nt":return None
    try:
        exe=Path(os.environ["SystemRoot"])/"System32"/"nvidia-smi.exe"
        result=subprocess.run([str(exe),"--query-gpu=memory.free","--format=csv,noheader,nounits"],
                              capture_output=True,timeout=2,check=True,creationflags=FLAGS)
        return max(int(n) for n in result.stdout.splitlines())
    except (OSError,subprocess.SubprocessError,ValueError,KeyError):
        return None


def child_guard():
    # Keep only our server helpers in a job, never the user's browser or editor.
    global JOB
    if os.name != "nt":
        return
    from ctypes import wintypes as w
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateJobObjectW.restype = w.HANDLE
    job = w.HANDLE(api.CreateJobObjectW(None, None))
    limits = (ctypes.c_ubyte * 144)()
    ctypes.c_ulong.from_buffer(limits, 16).value = 0x2000
    if job and api.SetInformationJobObject(job, 9, ctypes.byref(limits), len(limits)):
        JOB=job
    else:
        if job:
            api.CloseHandle(job)
        print("Pencereyi kapatırken Voxel'den Çık düğmesini kullan.")


def protect(proc):
    if JOB:
        from ctypes import wintypes as w
        if not ctypes.windll.kernel32.AssignProcessToJobObject(JOB,w.HANDLE(int(proc._handle))):
            print("Pencereyi kapatırken Voxel'den Çık düğmesini kullan.")


def end_process(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


class Engine:
    def __init__(self, trained=False, *, reasoning_budget=None, adapter=None):
        self.reasoning_budget = reasoning_budget
        self.trained = trained or adapter is not None
        self.adapter = adapter if adapter is not None else LORA
        self.key = secrets.token_urlsafe(32)
        self.proc = None
        self.status = "Model yükleniyor"
        self.ready = False
        self.closed = False
        self.lock = threading.Lock()
        self.speed = 0
        self.ctx = 12288
        self.vision = False

    def request(self, path, data=None, timeout=200):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            body = None if data is None else json.dumps(data, ensure_ascii=False).encode()
            conn.request("GET" if data is None else "POST", path, body, {
                "Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
            res = conn.getresponse()
            if res.status != 200:
                err = res.read(1500).decode(errors="replace")
                if "context" in err or "token" in err:
                    raise ValueError("Bu görev bağlama sığmadı. Yeni sohbet açıp daha küçük bir bölüm seç.")
                raise RuntimeError(f"Model hatası {res.status} " + err[:250])
            return json.loads(res.read())
        finally:
            conn.close()

    def adapter_paths(self):
        return [self.adapter] if self.trained else []

    def verify_adapters(self):
        loaded=self.request("/lora-adapters",timeout=3)
        return (len(loaded)==1 and loaded[0].get("scale")==1 and
                Path(loaded[0].get("path","")).name==self.adapter.name)

    def select_adapter(self,coder,params):
        pass

    def profiles(self):
        available=free_vram()
        if available is not None and 0<=available<1024:
            return [(12288,"0",True),(8192,"0",False)]
        return [(24576,"auto",True),(12288,"auto",True),(12288,"auto",False),(8192,"24",False),(8192,"0",False)]

    def start(self):
        model = QWEN if self.trained else MODEL
        if self.trained and not (model.is_file() and all(x.is_file() for x in self.adapter_paths())):
            self.status = "Colab 9B modeli veya LoRA dosyası eksik."
            return
        if not EXE.is_file() or not model.is_file():
            self.status = "Model veya motor eksik. KURULUM.txt dosyasını kontrol et."
            return
        for ctx, layers,vision in self.profiles():
            if vision and not VISION.is_file():
                continue
            self.vision=vision
            if self.closed:
                return
            self.ctx = ctx
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                self.port = s.getsockname()[1]
            args = [str(EXE), "-m", str(model), "--alias", "Voxel", "--offline",
                    "--host", "127.0.0.1", "--port", str(self.port), "--no-webui", "--no-slots",
                    "-np", "1", "-c", str(ctx), "-b", "512", "-ub", "128", "-t", "6",
                    "-ngl", layers, "--fit-target", "200", "-fa", "on", "-ctk", "q8_0",
                    "-ctv", "q8_0", "--cache-ram", "0", "--no-context-shift", "--jinja",
                    "--reasoning","auto","--reasoning-effort","xhigh","--no-cache-idle-slots"]
            if self.trained:
                for path in self.adapter_paths():
                    args += ["--lora",str(path)]
                if len(self.adapter_paths())>1:
                    args += ["--lora-init-without-apply"]
            if self.reasoning_budget is not None:
                args += ["--reasoning-budget",str(min(self.reasoning_budget,ctx//3-768))]
            args += ["--mmproj",str(VISION),"--no-mmproj-offload","--image-max-tokens","640"] if vision else ["--no-mmproj"]
            env = {k:v for k,v in os.environ.items() if not k.startswith("LLAMA_")}
            env["LLAMA_API_KEY"] = self.key
            try:
                with open(DATA / "motor.log", "wb") as log:
                    self.proc = subprocess.Popen(args, cwd=EXE.parent, env=env, stdin=subprocess.DEVNULL,
                        stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS)
                    protect(self.proc)
                for _ in range(360):
                    if self.closed or self.proc.poll() is not None:
                        break
                    try:
                        if self.request("/v1/models", timeout=1).get("data"):
                            if self.trained and not self.verify_adapters():
                                end_process(self.proc)
                                self.status = "Beklenen LoRA yüklenemedi."
                                return
                            self.status = "Hazır" if layers == "auto" else ("Düşük bellek" if layers != "0" else "İşlemci")
                            if self.trained:
                                self.status = "Colab 9B · " + self.status
                            self.ready = True
                            return
                    except (OSError, http.client.HTTPException, ValueError, RuntimeError):
                        pass
                    time.sleep(.35)
            except OSError as exc:
                self.status = str(exc)
                return
            end_process(self.proc)
            self.status = "Daha az bellekle tekrar deneniyor"
        self.status = "Model açılamadı. veri/motor.log dosyasını kontrol et."

    def chat(self, messages, tools=None, limit=None, coder=False):
        limit=limit or (min(8192,self.ctx//3) if coder else 2304)
        params = dict(model="Voxel", messages=messages, max_tokens=limit, temperature=.6 if coder else (.22 if tools else .65),
                      top_p=.95 if coder else .85, top_k=20, min_p=0, chat_template_kwargs={"enable_thinking":coder})
        if tools:
            params["tools"] = tools
        with self.lock:
            if not self.ready or self.proc.poll() is not None:
                raise RuntimeError("Model hazır değil. Biraz bekle veya Voxel’i tekrar aç.")
            self.select_adapter(coder,params)
            out = self.request("/v1/chat/completions", params,timeout=900 if coder else 200)
        self.speed = round(out.get("timings", {}).get("predicted_per_second", 0), 1)
        choice = out["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Yanıt sınırına gelindi. Dosyayı daha küçük parçalar hâlinde düzenlememi iste.")
        msg = choice["message"]
        msg.pop("reasoning_content", None)
        return msg

    def close(self):
        self.closed = True
        self.ready = False
        end_process(self.proc)


class ModeEngine(Engine):
    """Bir temel model, iki bağımsız LoRA. Ölçek değişimi ve istek aynı kilidin içinde."""
    def __init__(self, profile="auto"):
        self.profile=profile
        coder=surum.current(DATA,LORA_500.parent) if profile=="auto" else LORA_500
        self.adapters={"auto":(ASSISTANT_LORA,coder),
                       "standard":(None,None),"colab32":(LORA,LORA)}[profile]
        self._ids={}
        self._active=None
        super().__init__(adapter=self.adapters[0],reasoning_budget=1536)

    def label(self,coder):
        return {None:"Standart",LORA:"LoRA 32",LORA_500:"LoRA 500",
                ASSISTANT_LORA:"LoRA 3000"}.get(self.adapters[bool(coder)],"LoRA "+self.adapters[1].stem.removeprefix("Voxel-") if self.adapters[1] else "Standart")

    def start(self):
        super().start()
        while not self.closed and not self.ready and self.profile=="auto" and self.adapters[1]!=LORA_500:
            old=self.adapters[1]
            fallback=surum.rollback(DATA,LORA_500.parent,old)
            if fallback==old:break
            self.adapters=(ASSISTANT_LORA,fallback)
            super().start()
            if self.ready:self.status+=" · Önceki Coder sürümüne dönüldü"

    def adapter_paths(self):
        return list(dict.fromkeys(p for p in self.adapters if p is not None))

    def verify_adapters(self):
        if self.profile!="auto":return super().verify_adapters()
        loaded=self.request("/lora-adapters",timeout=3)
        self._ids={Path(x["path"]).name:x["id"] for x in loaded}
        self._active=None
        if len(loaded)!=2 or set(self._ids)!={p.name for p in self.adapters}:
            return False
        self.select_adapter(False,{})
        return True

    def select_adapter(self,coder,params):
        if self.profile!="auto":return
        target=self.adapters[bool(coder)]
        scales={self._ids[p.name]:float(p==target) for p in self.adapters}
        config=[dict(id=i,scale=s) for i,s in sorted(scales.items())]
        if target!=self._active:
            self._active=None
            self.request("/lora-adapters",config,timeout=30)
            loaded=self.request("/lora-adapters",timeout=5)
            if {x["id"]:x["scale"] for x in loaded}!=scales:
                raise RuntimeError("İstenen LoRA etkinleştirilemedi.")
            self._active=target
        params["lora"]=config

if __name__ == "__main__":
    child_guard()
    e = Engine()
    try:
        e.start()
        print(e.status, e.ctx, flush=True)
        if e.ready:
            print(e.chat([dict(role="user", content="Türkçe üç cümleyle Python listesi nedir anlat.")], limit=200))
            print(e.speed, "token/sn")
            subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader"])
    finally:
        e.close()
