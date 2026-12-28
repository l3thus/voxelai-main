/* Voxel • Yalnız eşleştirildiğinde çalışır. QR sırrı sinyal kimliğinden ayrıdır. */
"use strict";
function makeVoxelLink(){
  const enc=new TextEncoder(),dec=new TextDecoder(),limit=7200000;
  const encode=bytes=>{
    let s="";
    for(let i=0;i<bytes.length;i+=24576)s+=btoa(String.fromCharCode(...bytes.subarray(i,i+24576)));
    return s;
  };
  const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
  const error=()=>new Error("Bilgisayar bağlantısı kurulamadı. Voxel sekmesini açık tut ve ağı kontrol et.");
  const pending=new Map();
  let peer,gen=0,current,opening,secret="",cancelOpen,signalTimer;
  function close(){
    gen++;current=null;opening=null;secret="";
    clearTimeout(signalTimer);
    cancelOpen?.();cancelOpen=null;
    for(const item of pending.values())item.reject(error());
    pending.clear();
    const old=peer;peer=null;
    old?.destroy();
  }
  async function credentials(pin){
    if(!/^[\w-]{43}$/.test(pin))throw Error("Bilgisayardaki QR kodunu tara veya tam bağlantı kodunu yapıştır.");
    const bytes=decode(pin.replaceAll("-","+").replaceAll("_","/")+"=");
    const digest=await crypto.subtle.digest("SHA-256",enc.encode("voxel-v1/"+pin));
    const name="vx"+Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,"0")).join("");
    return {name,key:await crypto.subtle.importKey("raw",bytes,"AES-GCM",false,["encrypt","decrypt"])};
  }
  function openPeer(id,epoch,accept){
    return new Promise((resolve,reject)=>{
      const client=peer=new Peer(id,{host:"0.peerjs.com",port:443,secure:true,debug:0});
      const valid=()=>gen===epoch&&client===peer;
      const fail=()=>{if(valid())close()};
      let opened=false;
      cancelOpen=()=>reject(error());
      signalTimer=setTimeout(fail,12000);
      client.on("open",()=>{
        if(!valid())return;
        opened=true;clearTimeout(signalTimer);cancelOpen=null;resolve(client);
      });
      client.on("connection",c=>accept&&valid()?accept(c):c.close());
      client.on("error",err=>{
        if(!opened||err?.type==="unavailable-id")fail();
      });
      client.on("close",fail);
      client.on("disconnected",()=>{
        if(!valid())return;
        if(!opened)return fail();
        clearTimeout(signalTimer);
        signalTimer=setTimeout(()=>{
          if(!valid())return;
          if(client.destroyed)return fail();
          // reconnect() can return without ever producing another open event.
          signalTimer=setTimeout(fail,9000);
          try{if(client.disconnected)client.reconnect()}catch{fail()}
        },1200);
      });
    });
  }
  function transport(c,key,host,receive,ready){
    let tag="",buffer="",seq=0,next=0,read=Promise.resolve(),write=Promise.resolve();
    let iceTimer;
    c.on("error",()=>c.close());
    c.on("close",()=>clearTimeout(iceTimer));
    c.on("iceStateChanged",state=>{
      clearTimeout(iceTimer);
      if(state==="disconnected")iceTimer=setTimeout(()=>c.close(),4500);
      if(state==="failed"||state==="closed")c.close();
    });
    const packet=(iv,fromHost,n)=>({name:"AES-GCM",iv,additionalData:enc.encode(tag+"/"+Number(fromHost)+"/"+n)});
    function send(obj){
      write=write.then(async()=>{
        const iv=crypto.getRandomValues(new Uint8Array(12));
        const cipher=await crypto.subtle.encrypt(packet(iv,host,seq++),key,enc.encode(JSON.stringify(obj)));
        const data=encode(iv)+encode(new Uint8Array(cipher));
        if(data.length>limit)throw error();
        for(let j=0;j<data.length;j+=12000){
          if(!c.open)throw error();
          c.send((j+12000<data.length?"+":".")+data.slice(j,j+12000));
        }
      });
      return write;
    }
    let started=false;
    const start=()=>{
      if(started||!host)return;
      started=true;tag=crypto.randomUUID();c.send("!"+tag)
    };
    c.on("open",start);
    c.on("data",part=>{
      if(typeof part!=="string"||part.length>12001){c.close();return}
      if(!host&&!tag&&/^![a-f0-9-]{36}$/.test(part)){
        tag=part.slice(1);ready(send);return
      }
      if(!tag||!["+", "."].includes(part[0])||buffer.length+part.length>limit+1){c.close();return}
      buffer+=part.slice(1);
      if(part[0]==="+")return;
      const data=buffer;buffer="";
      read=read.then(async()=>{
        const clear=await crypto.subtle.decrypt(packet(decode(data.slice(0,16)),!host,next++),key,decode(data.slice(16)));
        await receive(JSON.parse(dec.decode(clear)),send)
      }).catch(()=>c.close());
    });
    if(c.open)start()
  }
  async function host(pin,dispatch){
    close();const epoch=gen,{name,key}=await credentials(pin);
    if(epoch!==gen)throw error();
    const peers=new Set();
    await openPeer(name,epoch,c=>{
      if(peers.size>=6||epoch!==gen){c.close();return}
      peers.add(c);
      const expire=()=>{peers.delete(c);c.close()};
      const timeout=setTimeout(expire,22000);
      c.on("close",()=>{peers.delete(c);clearTimeout(timeout)});
      transport(c,key,true,async(request,send)=>{
        if(gen!==epoch||typeof request.id!=="string")throw error();
        clearTimeout(timeout);
        let result;
        try{result=await dispatch(request.route,request.payload,request.auth)}
        catch{result={status:503,error:"Voxel’e erişilemiyor."}}
        if(gen===epoch)await send({id:request.id,...result});
      });
    })
  }
  async function connect(pin){
    if(current?.c.open&&secret===pin)return current;
    if(opening&&secret===pin)return opening;
    close();secret=pin;
    const epoch=gen;
    opening=(async()=>{
      const {name,key}=await credentials(pin);
      if(epoch!==gen)throw error();
      const client=await openPeer("vm"+crypto.randomUUID().replaceAll("-",""),epoch);
      if(epoch!==gen)throw error();
      return new Promise((resolve,reject)=>{
        const c=client.connect(name,{reliable:true,serialization:"raw"});
        const fail=()=>{if(epoch===gen)close()};
        const timeout=setTimeout(fail,14000);
        cancelOpen=()=>{clearTimeout(timeout);reject(error())};
        client.on("error",()=>{if(!current)fail()});
        c.on("error",fail);
        c.on("close",fail);
        transport(c,key,false,async answer=>{
          if(epoch===gen)pending.get(answer.id)?.resolve(answer);
        },send=>{
          clearTimeout(timeout);
          if(epoch===gen){cancelOpen=null;current={c,send};resolve(current)}
        })
      });
    })();
    try{return await opening}catch(err){if(gen===epoch)close();throw err}
  }
  async function request(pin,route,payload,auth){
    const connection=await connect(pin);
    if(connection!==current||!connection.c.open)throw error();
    const id=crypto.randomUUID();
    let t;
    try{
      return await new Promise((resolve,reject)=>{
        const transfer=["manifest","uploadEnd","download","attachment"].includes(route);
        pending.set(id,{resolve,reject,transfer});
        const expire=()=>{
          if(connection!==current||!pending.has(id))return;
          // A large file can still be hashing on the computer.
          if(route==="state"&&[...pending.values()].some(p=>p.transfer)){
            t=setTimeout(expire,9000);return;
          }
          close();
        };
        t=setTimeout(expire,transfer?180000:route==="state"?9000:22000);
        connection.send({id,route,payload,auth}).catch(err=>{reject(err);if(connection===current)close()});
      });
    }finally{clearTimeout(t);pending.delete(id)}
  }
  return {host,request,close,alive:()=>!!peer&&!peer.destroyed};
}
const VoxelLink=makeVoxelLink();
