const vm=require('node:vm'),assert=require('node:assert/strict'),fs=require('node:fs');
const read=p=>fs.readFileSync(p,'utf8');
const noop=()=>{};
function element(){
  return {addEventListener:noop,classList:{toggle:noop,remove:noop,add:noop},replaceChildren(...args){this.lastElementChild=args.at(-1)},
    setAttribute:noop,focus:noop,close:noop,showModal:noop,append(...els){this.children=els},prepend:noop,style:{},dataset:{},
    scrollHeight:900,clientHeight:300,scrollTop:600,getBoundingClientRect:()=>({top:25})};
}
function storage(){
 const m=new Map();
 return {getItem:k=>m.get(k),setItem:(k,v)=>m.set(k,v),removeItem:k=>m.delete(k)}
}
async function page(phone,hash,localStorage=storage()){
 const base=phone?'veri/site/ai/':'app/web/';
 const controls=new Map([...read(base+'index.html').matchAll(/id="(\w+)"/g)].map(m=>[m[1],element()]));
 const doc={getElementById:id=>controls.get(id),addEventListener:noop,createElementNS:element,
  createElement:element,querySelectorAll:()=>[],body:element(),querySelector:element,createTextNode:element};
 const model={ready:true,status:'Hazır',root:'Test',mode:'assistant',messages:[],windows:[],hosts:[]};
 const routes=[];
 const request=async(pin,route,data,key)=>{
   routes.push(route);
   if(route==='pair')return {status:200,result:{key:'saved',secret:'permanent'}};
   assert.equal(key,'saved');assert.equal(pin,'permanent');
   return {status:200,result:model}
 };
 const c=vm.createContext({document:doc,history:{replaceState:noop},location:{hostname:phone?'example.org':'127.0.0.1',pathname:phone?'/ai/':'/',hash},
   URLSearchParams,localStorage,sessionStorage:storage(),VoxelLink:{request,close:noop},navigator:{userAgent:'Android'},
   setInterval:noop,clearTimeout:noop,setTimeout:noop,matchMedia:()=>({matches:false}),addEventListener:noop,
   fetch:async url=>({status:200,ok:true,json:async()=>url==='/api/training'?
     {items:[{id:"a",messages:[{content:"Soru"},{content:"Kod"}],meta:{score:90}}],start:0,total:1}:model})});
 c.window=c;
 const run=s=>vm.runInContext(s,c);
 await run(read(base+'app.js'));
 if(!phone){
   await run("trainingList()");
   assert.equal(controls.get('title').textContent,"Eğitim verileri");
   const detail=controls.get('body').lastElementChild;
   assert.equal(detail.children[0].textContent,"90 · Soru");
   assert.equal(detail.children[3].value,"Kod");
   assert.equal(detail.children[5].textContent,"Eğitimden çıkar");
   assert.equal(detail.children[6].textContent,"Sil");
 }
 if(phone)run(read(base+'aktar.js'));
 assert.ok(!controls.has('status')&&!read(base+'index.html').includes('class="dot"'));
 assert.equal(controls.get('owl').dataset.state,'ready');
 assert.equal(controls.get('threadState').textContent,'');
 run('render({...state,ready:false})');assert.equal(controls.get('owl').dataset.state,'waiting');
 run('render({...state,ready:true})');assert.equal(controls.get('owl').dataset.state,'ready');
 assert.equal(controls.get('modeCaption').textContent,'Assistant');
 run('mode(true)');assert.equal(controls.get('modeCaption').textContent,'Coder');
 run('render({...state,messages:[{kind:"user",text:"hi"},{kind:"assistant",text:"Hello"}]})');
 assert.ok(controls.get('scroll').scrollTop<=600);
 if(phone){
   let timer,closed=0;
   c.setTimeout=(fn,ms)=>{timer={fn,ms}};
   c.VoxelAndroid={autoSyncAllowed:()=>false,transport:()=>"cellular"};
   c.VoxelLink.close=()=>{closed++};
   run("lastInput=Date.now()-61000;schedulePoll(1)");
   const count=routes.length;
   await timer.fn();
   assert.equal(closed,1);
   assert.equal(timer.ms,30000);
   await timer.fn();
   assert.equal(routes.length,count);
   run("userActive()");
   assert.equal(run("sleeping"),false);
 }
 return routes;
}
(async()=>{
 await page(false,'#key=test');
 const saved=storage();
 assert.deepEqual(await page(true,'#v=invitation',saved),['pair','state','mode']);
 assert.deepEqual(await page(true,'',saved),['state','mode']);
 await page(true,'#v=different',storage());
 console.log("OK · PC, mobile QR, persistent reconnect, modes and messages");
})().catch(e=>{console.error(e);process.exitCode=1})
