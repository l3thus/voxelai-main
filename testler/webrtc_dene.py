"""İzole Edge profilinde gerçek PeerJS, /ai arayüzü ve geçici Voxel eşleşmesi."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json, mimetypes, secrets, subprocess, sys, tempfile, threading
from urllib.parse import urlsplit

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"app"))
import telefon, medya, esitle
from types import SimpleNamespace

TEST=r"""<!doctype html><meta charset="utf-8"><iframe id="desktop" width="900" height="750"></iframe>
<iframe id="mobile" width="390" height="844"></iframe><script>
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const log=step=>fetch('/report',{method:'POST',body:step});
async function until(fn){
  for(let i=0;i<300;i++){if(fn())return;await wait(100)}
  throw Error("timeout");
}
(async()=>{
  const pc=desktop.contentWindow,m=mobile.contentWindow;
  function checkEyes(frame){
    const eyes=frame.document.querySelectorAll('#owl .eyes i');
    const colors=()=>[...eyes].map(i=>frame.getComputedStyle(i,':before').getPropertyValue('--pupil'));
    if(eyes.length!==2||frame.document.querySelector('#skyTitle .status,.dot')||colors().some(c=>c.trim()!=='#5bffb1'))throw Error();
    frame.owlState(false,"Test");
    if(colors().some(c=>c.trim()!=='#ffcf58'))throw Error();
    frame.owlState(true,"Test");
  }
  desktop.src="/#key=TOKEN";
  await until(()=>pc.document.querySelector('#owl')?.dataset.state==='ready');
  await log('PC');
  checkEyes(pc);
  const button=id=>pc.document.getElementById(id);
  const ensure=pc.ensureHost;
  let release;
  const delayed=new Promise(resolve=>release=resolve);
  pc.ensureHost=async h=>{await delayed;return ensure(h)};
  button('northTab').click();
  button('connect').click();
  const qr=()=>pc.document.querySelector('#qrBlock .qr')?.naturalWidth>0;
  const pin=()=>pc.document.querySelector('#qrBlock input')?.value;
  await until(qr);
  const expired=pin();
  await log('QR');
  pc.document.querySelector('#qrBlock button:last-child').click();
  await until(()=>qr()&&pin()!==expired);
  await log('RENEW');
  pc.ensureHost=ensure;release();
  await until(()=>button('qrStatus')?.textContent.includes('5 dakika'));
  await log('SIGNAL');
  const original=pin();
  pc.syncHosts({phoneOn:true,paired:false});
  pc.syncHosts({hosts:[]});
  await wait(2400);
  if(!qr()||pin()!==original)throw Error();
  await log('STABLE');
  mobile.src="/ai/#v="+pin();
  const ready=()=>m.document.querySelector('#owl')?.dataset.state==='ready';
  await until(ready);
  await log('PAIR');
  const picker=m.document.getElementById("upload"),chip=m.document.getElementById("fileChip");
  let opened=false;
  picker.click=()=>{opened=true};
  m.document.getElementById("attach").click();
  if(!opened)throw Error();
  const transfer=new m.DataTransfer();
  transfer.items.add(new m.File(["Voxel test ".repeat(42000)],"deneme.txt"));
  picker.files=transfer.files;
  await picker.onchange();
  if(chip.hidden||!chip.textContent.includes("deneme.txt"))throw Error();
  chip.click();
  if(!chip.hidden)throw Error();
  await log('FILE');
  checkEyes(m);
  const owl=m.document.getElementById("owl"),field=m.document.getElementById("text");
  for(const control of m.document.querySelectorAll('button,button *,input,textarea,a,select,summary')){
    if(m.getComputedStyle(control).webkitTapHighlightColor!=="rgba(0, 0, 0, 0)")throw Error();
  }
  const viewport=m.visualViewport;
  field.focus();
  Object.defineProperty(viewport,"height",{configurable:true,value:385});
  viewport.dispatchEvent(new m.Event("resize"));
  field.value="Satır 1\nSatır 2\nSatır 3";field.oninput();
  await until(()=>field.getBoundingClientRect().bottom<=385&&field.getBoundingClientRect().height>=38);
  const rect=field.getBoundingClientRect();
  if(rect.top<0||rect.bottom>385||rect.height<38)throw Error();
  delete viewport.height;
  viewport.dispatchEvent(new m.Event("resize"));
  field.blur();field.value="";field.oninput();
  const model=await m.api("state");
  m.render({...model,messages:[{kind:"user",text:"Deneme"}]});
  await until(()=>{
    const gap=m.innerHeight-m.document.querySelector(".composer").getBoundingClientRect().bottom;
    return gap>=7&&gap<=14;
  });
  const bottom=m.innerHeight-m.document.querySelector(".composer").getBoundingClientRect().bottom;
  if(!m.document.getElementById("south").hidden||bottom<7||bottom>14)throw Error();
  m.hub();
  if(m.document.getElementById("south").hidden)throw Error();
  m.render(model);
  await log('KEYBOARD');
  m.document.querySelector('#mode').click();
  await until(()=>m.document.querySelector('#modeCaption').textContent==='Coder');
  if((await m.api("state")).mode!=="coder")throw Error();
  await log('MODE');
  m.dispatchEvent(new m.Event('voxel-network'));
  await until(ready);
  await log('NETWORK');
  const old=m.document;
  m.location.reload();
  await until(()=>m.document!==old&&ready());
  await log('RESTORE');
  // Keep the host down until the phone actually observes disconnection.
  const restoreHosts=pc.syncHosts;
  pc.syncHosts=()=>{};
  pc.stopHosting();
  await until(()=>!ready());
  await log('OFFLINE');
  pc.syncHosts=restoreHosts;
  await pc.refresh();
  await until(ready);
  await log('RESTART');
  await until(()=>button('qrBlock').textContent.includes('Eşleşti'));
  pc.document.querySelector('.close').click();
  button('connect').click();
  pc.document.querySelector('#body .primary').click();
  await until(()=>qr()&&button('qrStatus')?.textContent.includes('5 dakika'));
  const second=m.makeVoxelLink(),code=pin();
  const paired=await second.request(code,'pair',{pin:code,remember:true,device:"Test 2"},"");
  if(paired.status!==200)throw Error();
  await until(()=>button('phoneLabel').textContent.endsWith('2'));
  const result=await second.request(paired.result.secret,"state",{},paired.result.key);
  if(result.status!==200||!(await m.api("state")).ready)throw Error();
  second.close();
  await log('TWO');
  await log('OK');
})().catch(e=>log(e.message==="timeout"?"TIMEOUT":"ERROR "+(e.stack?.match(/test:(\d+:\d+)/)?.[1]||"unknown")));
</script>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,body,typ="application/json",status=200):
        if isinstance(body,dict):body=json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type",typ+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path=="/test":
            return self.respond(TEST.replace("TOKEN",token).encode(),"text/html")
        path=urlsplit(self.path).path
        name=path.rsplit("/",1)[1] or "index.html"
        if name not in ("index.html","style.css","app.js","baglanti.js","aktar.js","gece.js","logo.svg","peerjs.min.js"):
            return self.respond({},status=404)
        base=BASE/"app/web"
        if path.startswith("/ai/") and name not in ("gece.js","logo.svg","peerjs.min.js"):
            base=BASE/"veri/site/ai"
        self.respond((base/name).read_bytes(),mimetypes.guess_type(name)[0])
    def do_POST(self):
        data=self.rfile.read(int(self.headers['Content-Length']))
        if self.path=="/report":
            step=data.decode()
            if step.startswith("ERROR "):
                print("Test sayfası satır ve sütun",step[6:30],flush=True)
                step="ERROR"
            if step in "PC QR RENEW SIGNAL STABLE PAIR FILE KEYBOARD MODE NETWORK RESTORE OFFLINE RESTART TWO OK ERROR TIMEOUT".split():
                results.append(step)
                print(step,flush=True)
                if step in ("OK","ERROR","TIMEOUT"):end.set()
            return self.respond({})
        if self.headers.get("Authorization")!="Bearer "+token:return self.respond({},status=401)
        if self.path=="/api/state":
            hosts=devices.hosts()
            return self.respond({**state,"hosts":hosts,"inviteChannel":next((h["channel"] for h in hosts if not h["label"]),"")})
        if self.path=="/api/connect":return self.respond(devices.enable())
        if self.path=="/api/relay":return self.respond(devices.handle(json.loads(data),dispatch))
        return self.respond({},status=400)

def dispatch(uid,route,body):
    if route=="attachment":
        session=SimpleNamespace(mobile=True,device=lambda:uid)
        reply=medya.attachment(session,body)
        if body["op"]=="uploadEnd":
            assert (medya.folder(session)/reply["name"]).read_bytes()==b"Voxel test "*42000
        return reply
    if route=="state":return state
    if route=="mode":
        state.update(mode=body["mode"])
        return {"ok":True}
    raise ValueError("Sadece test.")

if __name__=="__main__":
    end=threading.Event()
    results=[]
    token=secrets.token_urlsafe(32)
    devices=telefon.Devices()
    state=dict(messages=[],ready=True,active=False,root="Test",mode="assistant",windows=[],status="Hazır")
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as http, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        esitle.ROOT=Path(tmp)/"test-sync"
        threading.Thread(target=http.serve_forever,daemon=True).start()
        edge=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
        proc=subprocess.Popen([edge,"--headless=new","--no-first-run","--no-default-browser-check",
             "--disable-background-networking","--disable-gpu","--user-data-dir="+tmp,
             "http://127.0.0.1:%s/test"%http.server_port],creationflags=subprocess.CREATE_NO_WINDOW,
             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            end.wait(110)
            assert results=="PC QR RENEW SIGNAL STABLE PAIR FILE KEYBOARD MODE NETWORK RESTORE OFFLINE RESTART TWO OK".split(),results
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            http.shutdown()
