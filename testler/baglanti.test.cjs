const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict");
const {EventEmitter}=require("node:events"),crypto=require("node:crypto");
const ids=new Map(),wire=[];
class Pipe extends EventEmitter{
  constructor(){super();this.open=true}
  send(data){wire.push(data);queueMicrotask(()=>this.other.emit("data",data))}
  close(){if(!this.open)return;this.open=false;this.emit("close");this.other.close()}
}
class Peer extends EventEmitter{
  constructor(id){super();ids.set(id,this);this.links=[];queueMicrotask(()=>this.emit("open",id))}
  connect(id,options){
    assert.equal(options.serialization,"raw");
    const other=ids.get(id),a=new Pipe(),b=new Pipe();
    a.other=b;b.other=a;this.links.push(a);other.links.push(b);
    queueMicrotask(()=>other.emit("connection",b));return a
  }
  destroy(){this.destroyed=true;for(const link of this.links)link.close()}
}
function context(file="app/web/baglanti.js",expr="VoxelLink",clock={}){
  return vm.runInNewContext(fs.readFileSync(file,"utf8")+"\n"+expr,
    {Peer,crypto:crypto.webcrypto,TextEncoder,TextDecoder,btoa,atob,clearTimeout,setTimeout,...clock})
}
(async()=>{
 const pc=context(),mobile=context(),password=crypto.randomBytes(32).toString("base64url");
 await pc.host(password,async (route,data,auth)=>({status:200,result:[route,data.message,auth]}));
 for(const n of [1,9500,125000,720000]){
   const message="Voxel gizli mesajı "+("öçî".repeat(n));
   const got=await mobile.request(password,"send",{message},"private-value");
   assert.equal(got.result[1],message);assert.equal(got.result[2],"private-value")
 }
 assert.ok(!wire.join("").includes("private-value")&&!wire.join("").includes(password));
 mobile.close();pc.close();
 const make=context("app/web/baglanti.js","makeVoxelLink");
 const clients=[0,1].map(()=>context("veri/site/ai/baglanti.js"));
 const desktop=[make(),make()],keys=desktop.map(()=>crypto.randomBytes(32).toString("base64url"));
 const host=i=>desktop[i].host(keys[i],async(route,data,auth)=>({status:200,result:[i,data.test,auth]}));
 await Promise.all([host(0),host(1)]);
 const check=async i=>{
   const reply=await clients[i].request(keys[i],"state",{test:"device"+i},"auth"+i);
   assert.deepEqual([...reply.result],[i,"device"+i,"auth"+i]);
 };
 await Promise.all([check(0),check(1)]);
 desktop[0].close();await check(1);
 await host(0);await check(0);
 for(const c of [...clients,...desktop])c.close();
 assert.equal(fs.readFileSync("app/web/baglanti.js","utf8"),fs.readFileSync("veri/site/ai/baglanti.js","utf8"));
 const timers=new Map();
 const clock={setTimeout:(fn,ms)=>{timers.set(fn,ms);return fn},clearTimeout:fn=>timers.delete(fn)};
 const tick=ms=>{
   const fn=[...timers].find(([,delay])=>delay===ms)?.[0];
   assert.ok(fn,"timer "+ms); timers.delete(fn);fn();
 };
 const server=context(undefined,undefined,clock),phone=context(undefined,undefined,clock);
 ids.clear();
 let calls=0;
 const reply=async()=>({status:200,result:++calls});
 await server.host(password,reply);
 const signal=[...ids.values()].at(-1);
 signal.reconnect=()=>{signal.disconnected=false};
 signal.disconnected=true;signal.emit("disconnected");tick(1200);signal.emit("open");
 assert.ok(server.alive());assert.equal(timers.size,0);
 signal.disconnected=true;signal.emit("disconnected");tick(1200);tick(9000);
 assert.ok(!server.alive());
 await server.host(password,reply);
 const request=()=>phone.request(password,"state",{},"token");
 await request();
 const c=[...ids.values()].at(-1).links[0];
 c.emit("iceStateChanged","disconnected");c.emit("iceStateChanged","connected");
 assert.equal(timers.size,0);assert.ok(c.open);
 c.emit("iceStateChanged","disconnected");tick(4500);
 assert.ok(!c.open);await request();
 const hang=[...ids.values()].at(-1).links[0];
 hang.send=()=>{};
 const lost=request();await new Promise(setImmediate);tick(9000);
 await assert.rejects(lost);assert.equal((await request()).result,3);
 phone.close();server.close();assert.equal(timers.size,0);
 console.log("OK · signaling timeout · ICE grace and recovery · dead channel");
 console.log("OK · two simultaneous clients · reconnect after host restart");
 console.log("OK · encrypted frames · 4 sizes · "+wire.length+" packets")
})().catch(e=>{console.error(e);process.exitCode=1})

