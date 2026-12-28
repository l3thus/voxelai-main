"""Canlı /ai istemcisi + örnek bilgisayar. Hiçbir gerçek proje veya oturuma erişmez."""
from http.server import HTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import time
web=Path(__file__).resolve().parents[1]/"app"/"web"
demo="""<!doctype html><meta charset=utf-8><title>Voxel WebRTC testi</title>
<style>body{margin:0;color:white;background:#131227;font:16px system-ui;display:flex;gap:20px}iframe{border:0;width:390px;height:100vh}pre{max-width:40vw;white-space:pre-wrap}</style>
<iframe title="390 px"></iframe><pre>Başlatılıyor</pre>
<script src="/peerjs.min.js"></script><script src="/baglanti.js"></script>
<script>
(async()=>{
  const el=document.querySelector("pre");
  const pin=btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32)))).replaceAll("+","-").replaceAll("/","_").slice(0,-1);
  const auth=crypto.randomUUID();
  const routes=new Set();
  let active=false;
  try{
    await VoxelLink.host(pin,async(route,payload,key)=>{
      if(!active&&route==="pair"&&payload.pin===pin){
        active=true;el.textContent="Eşleşme başarılı";return {status:200,result:{key:auth}}
      }
      if(!active||auth!==key)return {status:401};
      routes.add(route);el.textContent="Eşleşme başarılı · "+[...routes].join(", ");
      const replies={state:{ready:true,mobile:true,status:"Bağlantı testi",windows:[],messages:[],root:"Örnek",project:"ornek",vision:true},
        projects:{items:[{id:"ornek",name:"Örnek",phone:true,backup:true,sync:{time:"12.00",count:1}}],current:"ornek"},
        files:{files:["deneme.py"]},read:{text:"print(42)"}};
      return Object.hasOwn(replies,route)?{status:200,result:replies[route]}:{status:403,error:"Sadece bağlantı testi."};
    });
    el.textContent="Sinyal hazır";
    document.querySelector("iframe").src="https://burak-yucel.com.tr/ai/#v="+pin
  }catch(e){el.textContent="Test başarısız · "+e.message}
})();
</script>"""
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/":
            data=demo.encode()
            mime="text/html"
        elif self.path in ["/peerjs.min.js","/baglanti.js"]:
            data=(web/self.path[1:]).read_bytes()
            mime="text/javascript"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
if __name__=="__main__":
    with HTTPServer(("127.0.0.1",18779),Handler) as h:
        h.timeout=1
        deadline=time.monotonic()+230
        while time.monotonic()<deadline:h.handle_request()

