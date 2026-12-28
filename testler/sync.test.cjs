const vm=require("node:vm"),fs=require("node:fs"),assert=require("node:assert/strict"),crypto=require("node:crypto");
const index=m=>Array.from(m,([name,value])=>({name,size:value.length,hash:hash(value)}));
const hash=b=>crypto.createHash('sha256').update(b).digest("hex");
const noop=()=>{};
const local=new Map([["mobile.bin",Buffer.alloc(500000,5)]]),pc=new Map([["desk.txt",Buffer.from("voxel")]]);
let parts,uploadParts=[],resume=false,partial,failAt,readOffsets=[],downloadOffsets=[],folderId="one";
const storage=new Map();
let show,saved,ticket="",confirmations=0,badCopy=false;
const rows=[];
const ctx={on:(id,fn)=>show=fn,node:()=>({isConnected:true}),body:{append:b=>rows.push(b)},modal:noop,btn:(text,click)=>({text,click}),key:"ok",state:{},pairing:"secret",setInterval:noop,dialog:{open:false},localStorage:{setItem:(k,v)=>storage.set(k,v),getItem:k=>storage.get(k)},
  VoxelAndroid:{request:(id,raw)=>queueMicrotask(()=>ctx.voxelReply(id,ctx.VoxelAndroid.call(raw))),call:raw=>{
    const q=JSON.parse(raw);
    if(q.op!=="status"&&!q.saveAs)assert.equal(q.folderId,folderId);
    switch(q.op){
    case "index":return JSON.stringify({items:index(local)});
    case "verify":return JSON.stringify({hash:badCopy?"invalid":hash(local.get(q.name)),size:local.get(q.name).length});
    case "status":return JSON.stringify({ready:true,folderId});
    case "read":readOffsets.push(q.offset);return JSON.stringify({data:local.get(q.name).subarray(q.offset,q.offset+393216).toString("base64")});
    case "rename":local.set(q.new,local.get(q.name));local.delete(q.name);break;
    case "start":
      if(partial!==q.hash){partial=q.hash;parts=[]}
      return JSON.stringify({offset:Buffer.concat(parts).length});
    case "part":parts.push(Buffer.from(q.data,"base64"));break;
    case "finish":assert.equal(hash(Buffer.concat(parts)),q.hash);if(q.saveAs)saved=Buffer.concat(parts);else local.set(q.name,Buffer.concat(parts));partial=null;break;
    default:throw Error(q.op);
    }
    return "{}";
  }},
  api:async(route,q)=>{
    switch(route){
    case "pending":return {version:ticket};
    case "manifest":return {items:index(pc).map(i=>i.name==="queued.txt"?{...i,ticket}:i),device:"id"};
    case "receipt":
      assert.equal(q.ticket,ticket);
      assert.equal(q.hash,hash(pc.get(q.name)));
      assert.equal(q.size,pc.get(q.name).length);
      confirmations++;ticket="";return {ok:true};
    case "renameSync":pc.set(q.new,pc.get(q.name));pc.delete(q.name);return {};
    case "uploadStart":
      if(!resume||!q.resume)uploadParts=[];
      return {id:q.name,chunk:393216,offset:Buffer.concat(uploadParts).length};
    case "uploadPart":
      uploadParts.push(Buffer.from(q.data,"base64"));
      if(failAt==="upload"){resume=true;failAt=null;throw Error("offline")}
      return {offset:Buffer.concat(uploadParts).length};
    case "uploadEnd":resume=false;pc.set(q.id,Buffer.concat(uploadParts));return {hash:hash(pc.get(q.id))};
    case "download":
      downloadOffsets.push(q.offset);
      if(failAt==="download"&&q.offset){failAt=null;throw Error("offline")}
      return {data:pc.get(q.name).subarray(q.offset,q.offset+393216).toString("base64")};
    default:throw Error(route);
    }
  }};
ctx.window=ctx;
vm.runInNewContext(fs.readFileSync("veri/site/ai/aktar.js","utf8"),ctx);
(async()=>{
 await show();
 await rows.find(r=>r.text.includes("desk.txt")).click();
 assert.deepEqual(saved,pc.get("desk.txt"));assert.ok(!local.has("desk.txt"));
 console.log("OK · tap to save independently of automatic folder sync");
 await ctx.syncNow();
 assert.deepEqual(pc,local);assert.equal(pc.size,2);
 pc.set("desk.txt",Buffer.from("desktop changed"));local.set("mobile.bin",Buffer.from("phone changed"));
 await ctx.syncNow();assert.deepEqual(pc,local);
 pc.set("desk.txt",Buffer.from("pc v3"));local.set("desk.txt",Buffer.from("mobile v3"));
 await ctx.syncNow();await ctx.syncNow();assert.deepEqual(pc,local);assert.equal(pc.size,3);
 assert.ok([...pc.values()].some(b=>b.toString()==="mobile v3"));assert.equal(pc.get("desk.txt").toString(),"pc v3");
 pc.set("new.bin",pc.get("mobile.bin"));pc.delete("mobile.bin");
 await ctx.syncNow();assert.deepEqual(pc,local);assert.equal(pc.size,3);
 local.set("moved.bin",local.get("new.bin"));local.delete("new.bin");
 await ctx.syncNow();assert.deepEqual(pc,local);assert.equal(pc.size,3);
 local.set("resume.bin",Buffer.alloc(500000,9));readOffsets=[];failAt="upload";
 await ctx.syncNow();assert.ok(!pc.has("resume.bin"));
 await ctx.syncNow();assert.deepEqual(pc,local);assert.deepEqual(readOffsets,[0,393216]);
 pc.set("back.bin",Buffer.alloc(500000,7));downloadOffsets=[];failAt="download";
 await ctx.syncNow();assert.ok(!local.has("back.bin"));
 await ctx.syncNow();assert.deepEqual(pc,local);assert.deepEqual(downloadOffsets,[0,393216,393216]);
 folderId="two";local.set("desk.txt",Buffer.from("second folder"));
 await ctx.syncNow();
 assert.ok(storage.has("voxelSync-id-two")&&storage.has("voxelSync-id-one"));
 assert.ok([...pc.values()].some(b=>b.toString()==="second folder"));
 assert.equal(pc.get("desk.txt").toString(),"pc v3");
 console.log("OK · resume both directions · different folder keeps a separate history");
 pc.set("queued.txt",Buffer.from("android"));ticket="first";badCopy=true;
 await ctx.voxelTransferState(ticket);
 assert.equal(confirmations,0);assert.deepEqual(local.get("queued.txt"),pc.get("queued.txt"));
 badCopy=false;await ctx.voxelBackground();
 assert.equal(confirmations,1);
 await ctx.voxelBackground();assert.equal(confirmations,1);
 pc.set("queued.txt",Buffer.from("new"));ticket="second";
 await ctx.voxelTransferState(ticket);
 assert.equal(confirmations,2);assert.deepEqual(local.get("queued.txt"),pc.get("queued.txt"));
 console.log("OK · automatic delivery, failed verification, background retry, receipt");
 console.log("OK · two-way updates, chunking and conflict recovery");
 let requests=0;
 const originalApi=ctx.api;
 ctx.api=async(...args)=>{requests++;return originalApi(...args)};
 ctx.VoxelAndroid.autoSyncAllowed=()=>false;
 pc.set("wifi.txt",Buffer.from("wifi only"));
 for(let i=0;i<300;i++){
   await ctx.voxelBackground();
   await ctx.voxelTransferState("metered"+i);
 }
 await ctx.syncNow();
 assert.equal(requests,0);
 assert.ok(!local.has("wifi.txt"));
 ctx.VoxelAndroid.autoSyncAllowed=()=>true;
 ctx.voxelResume();
 await ctx.voxelTransferState("wifi");
 assert.deepEqual(local.get("wifi.txt"),pc.get("wifi.txt"));
 console.log("OK · metered background + automatic sync: 0 calls · Wi-Fi restored");
})().catch(err=>{console.error(err);process.exitCode=1})
