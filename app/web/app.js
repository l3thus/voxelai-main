"use strict";
const $=id=>document.getElementById(id);
const paths={
  cloud:"M7 18a5 5 0 1 1 0-10 6 6 0 0 1 11 2 4 4 0 0 1 0 8z",
  terminal:"M3 4h18v16H3z M7 9l3 3-3 3m6 0h4",
  monitor:"M2 4h20v13H2z M12 17v4m-4 0h8",
  mini:"M3 5h18v14H3z M12 11h6v5h-6z",
  grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  bubble:"M3 4h18v13H9l-6 4Z M7 9h10m-10 4h6",
  image:"M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M16 8h.1",
  folder:"M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18",
  files:"M8 3h8l4 4v11H8z M15 3v5h5 M4 6v15h12 M11 12h6 M11 15h4",
  undo:"m9 5-6 6 6 6 M3 11h11q7 0 7 8",
  phone:"M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2 M11 18h2",
  book:"M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5Q16 3 12 6v14",
  settings:"M3 7h5m5 0h8M3 17h9m5 0h4M8 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M12 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
  power:"M12 2v10 M6 5a9 9 0 1 0 12 0",help:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M9 9a3 3 0 1 1 4 3q-1 .4-1 2 M12 17h.01",
  code:"m7 7-5 5 5 5M17 7l5 5-5 5M14 4l-4 16",edit:"M13 5H5q-2 0-2 2v12q0 2 2 2h12q2 0 2-2v-8M9 15l1-4 9-9 3 3-9 9z",
  sun:"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2",
  plus:"M12 4v16 M4 12h16",menu:"M3 5h18M3 12h18M3 19h18",
  send:"M12 20V4 M5 11l7-7 7 7",stop:"M6 6h12v12H6z"
};
function icon(target,name){
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 24 24");
  const path=document.createElementNS(svg.namespaceURI,"path");
  for(const [k,v] of Object.entries({d:paths[name],fill:name==="stop"?"currentColor":"none",stroke:"currentColor","stroke-width":1.8,"stroke-linecap":"round","stroke-linejoin":"round"}))path.setAttribute(k,v);
  svg.append(path);target.replaceChildren(svg);
}
document.querySelectorAll("[data-i]").forEach(el=>icon(el,el.dataset.i));
function node(tag,text="",cls=""){
  const el=document.createElement(tag);el.className=cls;el.textContent=text;return el;
}
const dialog=$("modal"),body=$("body"),field=$("text");
const hash=new URLSearchParams(location.hash.slice(1));
history.replaceState(null,"",location.pathname);
let key=hash.get("key")||sessionStorage.getItem("voxelSession"),state,agent=false,attached="",last="",timer,polling=false,offline=false,transmitting=false;
let showHub=false,expanded=false;
const phone=location.hostname!=="127.0.0.1"||location.pathname.startsWith("/ai");
let pairing=phone?(sessionStorage.getItem("voxelPair")||""):"";
const hosts=new Map();
let hostVersion=0,localInvite;
function stopHosting(){
  for(const entry of hosts.values())entry.close();
  hosts.clear();
}
function ensureHost(h){
  const existing=hosts.get(h.channel);
  if(existing?.pin===h.pin&&(!existing.opened||existing.alive()))return existing.ready;
  // Allow the last encrypted pairing response to leave before retiring the QR peer.
  if(existing)setTimeout(existing.close,3000);
  const transport=makeVoxelLink();
  const entry={pin:h.pin,close:()=>transport.close(),alive:transport.alive};
  hosts.set(h.channel,entry);
  const start=async()=>{
    try{
      await transport.host(h.pin,async(route,payload,auth)=>{
        const reply=await api("relay",{channel:h.channel,route,payload,auth});
        if(route==="pair"&&reply.result?.secret){
          hostVersion++;
          ensureHost({...h,pin:reply.result.secret}).catch(()=>{});
        }
        return reply;
      });
      entry.opened=true;
    }catch(err){
      entry.close();
      if(hosts.get(h.channel)===entry)hosts.delete(h.channel);
      throw err;
    }
  };
  entry.ready=start();
  return entry.ready;
}
function syncHosts(snapshot){
  const box=$("qrBlock");
  let list=Array.isArray(snapshot.hosts)?snapshot.hosts:[];
  // Older PC processes omit hosts. A missing list is not an expiration event.
  if(localInvite){
    const {channel,deadline}=localInvite;
    const reported=list.find(h=>h.channel===channel);
    const expired=Date.now()>=deadline;
    const replaced=typeof snapshot.inviteChannel==="string"&&snapshot.inviteChannel!==channel;
    if(reported?.label||expired||replaced||(!snapshot.hosts&&snapshot.paired===true)){
      localInvite=null;
      if(box?.dataset.channel===channel){
        const paired=reported?.label||(!snapshot.hosts&&snapshot.paired===true);
        const message=paired?(reported?.label?"Eşleşti · "+reported.label:"Eşleşti"):
          replaced&&snapshot.inviteChannel?"Başka bir kod oluşturuldu.":"Kodun süresi doldu.";
        box.replaceChildren(node("p",message),btn(paired?"Cihaz ekle":"Kodu yenile",newQR));
      }
    }else if(!reported)list=[...list,localInvite];
  }
  if(!Array.isArray(snapshot.hosts)){
    if(localInvite)startHost(localInvite);
    return;
  }
  for(const [id,entry] of hosts)if(!list.some(h=>h.channel===id)){
    entry.close();hosts.delete(id);
  }
  for(const h of list)startHost(h);
}
function startHost(h){
  const status=$("qrBlock")?.dataset.channel===h.channel?$("qrStatus"):null;
  ensureHost(h).then(()=>{
    if(status)status.textContent="Tek kullanımlık · 5 dakika";
  }).catch(()=>{
    if(status)status.textContent="Sinyal sunucusuna ulaşılamadı. Aynı kodla yeniden deneniyor…";
  });
}

function toast(text){
  clearTimeout(timer);
  if(dialog.open){
    body.querySelector(".alert")?.remove();
    const p=node("p",text,"alert");body.prepend(p);p.scrollIntoView({block:"nearest"});return;
  }
  $("toast").textContent=text;$("toast").hidden=false;
  timer=setTimeout(()=>$("toast").hidden=true,4800);
}
function handle(fn){return async e=>{try{await fn(e)}catch(err){toast(err.message)}}}
function on(id,fn){$(id).onclick=handle(fn)}
function btn(text,fn,cls=""){
  const b=node("button",text,cls);b.onclick=handle(fn);return b;
}
function menuOff(){
  document.querySelectorAll(".dock").forEach(d=>d.classList.remove("open"));
  if(document.activeElement?.closest(".dock"))document.activeElement.blur();
  expand(false)
}
function modal(title,...children){
  menuOff();$("title").textContent=title;body.replaceChildren(...children);
  if(!dialog.open)dialog.showModal();
}
function confirmBox(title,text,action,fn){
  modal(title,node("p",text),btn(action,async()=>{await fn();dialog.close();await refresh()},"primary"),btn("Vazgeç",()=>dialog.close()));
}
function locked(){
  owlState(false,"Bağlantı bekleniyor");
  localInvite=null;
  if(phone){try{localStorage.removeItem("voxelDevice")}catch{}}
  sessionStorage.removeItem("voxelSession");sessionStorage.removeItem("voxelPair");key="";
  stopHosting();pairing="";clearDraft();state=null;last="";
  $("conversation").replaceChildren();$("linkState").textContent=phone?"Eşleştirme bekleniyor":"Oturum kapalı";
  $("layout").hidden=true;$("login").hidden=false;dialog.close();
  if(!phone){
    $("loginInfo").textContent="Voxel’i bilgisayarda VOXEL.cmd dosyasına çift tıklayarak aç.";
    $("pin").hidden=$("pair").hidden=true;
  }
}
async function api(path,data={}){
  let res;
  if(state?.project&&["read","files","send","select","upload","undo","new","backup"].includes(path))data={...data,project:state.project};
  if(phone){
    const sentKey=key;
    const answer=await VoxelLink.request(pairing,path,data,key||"");
    if(answer.status===401&&sentKey===key)locked();
    if(answer.status!==200)throw Error(answer.error||"Bilgisayar bağlantısı kurulamadı.");
    return answer.result
  }
  const signal=["connect","state"].includes(path)?globalThis.AbortSignal?.timeout?.(8000):undefined;
  try{res=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+(key||"")},body:JSON.stringify(data),cache:"no-store",signal})}
  catch{throw new Error("Voxel’e ulaşılamadı. Bilgisayarın açık ve bağlı olduğunu kontrol et.")}
  if(res.status===401){locked();throw new Error("Oturum kapandı. Yeniden bağlan.")}
  const out=await res.json();
  if(!res.ok)throw new Error(out.error||"Bağlantıyı kontrol et.");
  return out;
}
async function pair(pin){
  const code=pin.split("#v=").pop().trim();
  $("login").hidden=false;$("pair").disabled=true;$("linkState").textContent="Bilgisayar aranıyor…";
  try{
    const device=window.VoxelAndroid?"Voxel Android":/Android|iPhone|iPad|Windows|Macintosh|Linux/.exec(navigator.userAgent)?.[0]||"Tarayıcı";
    const reply=await VoxelLink.request(code,"pair",{pin:code,remember:true,device},"");
    if(reply.status!==200)throw Error(reply.error||"Kod geçersiz.");
    key=reply.result.key;pairing=reply.result.secret||code;
    if(reply.result.secret){
      try{localStorage.setItem("voxelDevice",JSON.stringify({key,pairing}))}
      catch{toast("Tarayıcı bu cihazı kaydedemedi.")}
    }
    sessionStorage.setItem("voxelSession",key);sessionStorage.setItem("voxelPair",pairing);
    $("pin").value="";$("linkState").textContent="Eşleşti · Bağlanıyor…";$("pair").disabled=false;await refresh()
  }catch(err){$("linkState").textContent="Bağlanamadı";throw err}
  finally{$("pair").disabled=false}
}
$("pinForm").onsubmit=handle(async e=>{e.preventDefault();await pair($("pin").value.trim())});
document.querySelector(".close").onclick=()=>dialog.close();
dialog.addEventListener("click",e=>{const r=dialog.getBoundingClientRect();if(e.target===dialog&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom))dialog.close()});
on("northTab",()=>dock("north"));on("southTab",()=>dock("south"));
function dock(id){
  const open=$(id).classList.contains("open");
  menuOff();if(!open)$(id).classList.add("open");
  else document.activeElement.blur();
}
document.addEventListener("pointerdown",e=>{
  if(!e.target.closest(".dock"))document.querySelectorAll(".dock").forEach(d=>d.classList.remove("open"));
  if(!e.target.closest("#hub"))expand(false);
});
let media="";
function select(name){
  media="";
  attached=name;$("fileChip").hidden=!name;$("fileChip").textContent=name+"   ×";
  dialog.close();field.focus();
}
let modeRequest=0,modePending=false;
function mode(value,notify=true){
  agent=!!value;
  const name=agent?"Coder":"Assistant";
  $("agent").classList.toggle("chosen",agent);$("chat").classList.toggle("chosen",!agent);
  $("modeCaption").textContent=name;
  $("mode").title=name;$("crumb").hidden=!agent;
  $("mode").classList.toggle("coding",agent);
  icon($("modeIcon"),agent?"code":"bubble");
  field.placeholder=agent?"Kodlama görevi yaz…":"Mesaj yaz…";
  if(notify&&state?.mode&&state.mode!==name.toLowerCase()){
    const requested=name.toLowerCase(),seq=++modeRequest;
    modePending=true;
    state.mode=requested;
    api("mode",{mode:requested}).catch(err=>{
      if(seq===modeRequest)toast(err.message);
    }).finally(()=>{
      if(seq===modeRequest){modePending=false;refresh()}
    });
  }
}
on("chat",()=>mode(false));on("agent",()=>mode(true));
function saveBlob(filename,text){
  const url=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
  const a=node("a");a.href=url;a.download=filename.split("/").pop();a.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
async function copy(text){
  if(navigator.clipboard){await navigator.clipboard.writeText(text);toast("Kopyalandı.");return}
  const a=node("textarea");a.value=text;document.body.append(a);a.select();
  const ok=document.execCommand("copy");a.remove();if(ok)toast("Kopyalandı.");else toast("Metni seçip kopyala.");
}
function renderText(target,text){
  const parts=text.split("\x60\x60\x60");
  parts.forEach((part,i)=>{
    if(i%2){
      const code=part.replace(/^[a-zA-Z0-9.+#_-]*\r?\n/,"");
      target.append(node("pre",code),btn("Kodu kopyala",()=>copy(code),"minor"));
    }else{
      for(const token of part.split(/(\*\*[^*\n]+\*\*|\x60[^\x60\n]+\x60)/g)){
        if(token.startsWith("**")&&token.endsWith("**"))target.append(node("strong",token.slice(2,-2)));
        else if(token.startsWith("\x60")&&token.endsWith("\x60"))target.append(node("code",token.slice(1,-1)));
        else target.append(document.createTextNode(token));
      }
    }
  });
}
function renderMsg(m){
  const el=node("div","",m.kind);
  if(m.kind==="step"){
    if(m.detail){const d=node("details");d.append(node("summary",m.text),node("pre",m.detail));el.append(d)}
    else el.textContent="·  "+m.text;
  }else if(m.kind==="assistant"){
    const label=node("div","Voxel","author"),img=node("img");img.src=phone?"/ai/logo.svg":"/logo.svg";img.alt="";label.prepend(img);
    const msg=node("div","","msg");renderText(msg,m.text);
    el.append(label,msg,btn("Kopyala",()=>copy(m.text),"minor"));
    if(!phone&&m.question)el.append(btn("Onayla veya düzelt",()=>example(m.question,m.text),"minor"));
    if(state.media)el.append(btn("PDF kaydet",()=>createMedia("pdf",m.text),"minor"));

  }else{
    if(m.attached)el.append(node("small",m.attached),node("br"));
    el.append(node("div",m.text,"msg"));
  }
  return el;
}
function approve(p){
  $("approval").hidden=!p;
  if(!p)return;
  const run=p.kind!=="write";
  $("approval").classList.toggle("risk",run);
  $("action").textContent=({gemini:"GEMINI KULLANIM ONAYI",receive:"DOSYA AL",rename:"YENİDEN ADLANDIR",run:"PYTHON ÇALIŞTIRMA İZNİ",view:"PENCERE GÖRÜNTÜSÜ",desktop:"MASAÜSTÜ İŞLEMİ",terminal:"TERMİNAL İZNİ"})[p.kind]||"DEĞİŞİKLİK ÖNERİSİ";
  const canvas=$("preview");canvas.hidden=!p.image;
  if(p.image){
    const img=new Image();
    img.onload=()=>{
      canvas.width=img.width;canvas.height=img.height;
      const ctx=canvas.getContext("2d");ctx.drawImage(img,0,0);
      if(p.point){ctx.strokeStyle="#ff4689";ctx.lineWidth=4;ctx.beginPath();
        ctx.arc(p.point[0]*img.width/1000,p.point[1]*img.height/1000,13,0,Math.PI*2);ctx.stroke()}
    };
    img.src=p.image;
  }
  $("filename").textContent=p.name;$("check").textContent=p.info;
  const block=$("diff");block.replaceChildren();
  if(run)block.textContent=p.diff;
  else p.diff.split("\n").forEach(l=>block.append(node("div",l||" ",l.startsWith("+")?"add":l.startsWith("-")?"del":"")));
  $("yes").textContent=({gemini:"Gemini ile özetle",receive:"Kopyala",rename:"Adı değiştir",view:"Pencereyi göster",desktop:"İşlemi uygula",write:"Onayla ve kaydet"})[p.kind]||"Güveniyorum, çalıştır";
  for(const id of ["yes","no"])on(id,async()=>{await api("decide",{id:p.id,allow:id==="yes"});$("approval").hidden=true;await refresh()});
}
function owlState(ready,label){
  const owl=$("owl");
  owl.dataset.state=ready?"ready":"waiting";
  owl.title=label;
  owl.setAttribute("aria-label","Voxel kısayollarını aç · "+label);
}
function render(s){
  const old=state;
  const changed=state?.root!==s.root||state?.project!==s.project;
  const focusChanged=state?.windows?.length!==s.windows?.length;
  state=s;
  $("login").hidden=true;$("layout").hidden=false;
  document.body.classList.toggle("mobile",phone);
  owlState(s.ready&&!s.active,s.active?s.phase:s.status);
  $("threadState").textContent=[s.modelLabel,!s.ready?s.status:s.speed?s.speed.toLocaleString("tr-TR")+" token/sn":s.status==="Hazır"?"":s.status].filter(Boolean).join(" · ");
  $("backupLabel").textContent=s.sync?.error?"Yedek bekliyor":s.sync?.pending?"Yedekleniyor":s.sync?.time?"Yedek · "+s.sync.time:"Yedekler";
  $("mode").disabled=s.active;
  if(!phone){
    const count=(s.hosts||[]).filter(h=>h.label).length;
    $("phoneLabel").textContent=count?"Cihazlar · "+count:"Cihaz ekle";
    syncHosts(s);
  }
  $("root").textContent=$("crumb").textContent=s.root.split(/[\\\/]/).pop();$("root").title=s.root;
  $("send").disabled=(!s.ready&&!s.active)||transmitting||uploading;
  $("send").setAttribute("aria-label",s.active?"Durdur":"Gönder");
  icon($("send"),s.active?"stop":"send");
  for(const id of ["fresh","choose","attach","agent","chat"])$(id).disabled=s.active||uploading;
  $("undo").disabled=s.active||!s.canUndo;
  $("working").hidden=!s.active||!!s.pending;$("phase").textContent=s.phase;
  if(changed){
    clearDraft();
  }
  if(!modePending&&(changed||focusChanged||old?.mode!==s.mode||!!s.mode&&agent!==(s.mode==="coder")))
    mode(s.mode?s.mode==="coder":agent,false);
  if(s.pending||s.active)showHub=false;
  if(!s.messages.length)showHub=false;
  view();
  const mark=JSON.stringify([s.messages,s.pending?.id,s.active]);
  if(mark!==last){

    const area=$("scroll"),list=$("conversation"),top=area.scrollTop;
    const follow=changed||area.scrollHeight-area.clientHeight-top<55;
    const fresh=s.messages.length>0&&(changed||old?.messages.at(-1)?.text!==s.messages.at(-1).text||old?.messages.length!==s.messages.length);
    list.replaceChildren(...s.messages.map(renderMsg));approve(s.pending);
    last=mark;
    if(s.pending&&follow)$("approval").scrollIntoView({block:"start"});
    else if(fresh&&(follow||s.messages.at(-1).kind==="user")){
      const target=list.lastElementChild;
      const y=target.getBoundingClientRect().top-area.getBoundingClientRect().top+area.scrollTop;
      area.scrollTop=Math.min(area.scrollHeight-area.clientHeight,Math.max(0,y-14));
    }else area.scrollTop=top;
  }
}
async function refresh(){
  if(!key||polling||offline||phone&&$("pair").disabled)return;
  polling=true;const current=key,version=hostVersion;
  let next;
  try{next=await api("state")}
  catch(err){
    if(current!==key)return;
    owlState(false,"Bağlantı kesildi");
    $("threadState").textContent="Bağlantı kesildi";
    $("send").disabled=true;
    if(phone&&key){
      if(!state)$("login").hidden=false;
      $("linkState").textContent=$("threadState").textContent="Yeniden bağlanılıyor…";
      $("linkState").title=err.message;
    }}
  finally{polling=false}
  if(current===key&&next&&version===hostVersion){
    try{render(next)}catch(err){console.error(err);toast("Arayüz güncellenemedi. Sayfayı yenile.")}
  }
}
async function send(){
  if(state?.active){await api("stop");return}
  if(!field.value.trim()||transmitting||uploading)return;
  transmitting=true;$("send").disabled=true;
  try{
    resume();await api("send",{text:field.value.trim(),file:attached,media,agent,mode:agent?"coder":"assistant"});media="";
    field.value="";field.style.height="";attached="";$("fileChip").hidden=true;
  }finally{transmitting=false;await refresh()}
}
on("send",send);
field.onkeydown=handle(async e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&!matchMedia("(pointer:coarse)").matches){
  e.preventDefault();if(!state?.active)await send();
}});
field.oninput=()=>{field.style.height="auto";field.style.height=Math.max(38,field.scrollHeight)+"px"};
function draft(msg,work){
  mode(work);field.value=msg;field.oninput();field.focus();
}
on("fix",()=>phone?pickFile():draft(state.demo?"hesap.py içindeki toplama hatasını düzelt ve test_hesap.py dosyasını çalıştır.":"Bu projeyi incele. Ne işe yaradığını ve nereden başlamam gerektiğini sade şekilde açıkla. Dosya değiştirme.",true));
on("make",()=>draft("notlar.txt adında bir dosya oluştur. Python öğrenmek için üç günlük kısa bir plan yaz.",true));
on("plan",()=>draft("Yarın için bir çalışma planı hazırlayalım. Önce kaç saatim olduğunu ve hedefimi sor.",false));
on("fresh",async()=>{menuOff();if(!state.messages.length){clearDraft();select("");mode(false);return}confirmBox("Yeni sohbet","Bu oturumdaki mesajlar temizlenir. Kaydettiğin dosyalar kalır.","Yeni sohbet",async()=>{await api("new");clearDraft();select("");mode(false)})});
on("undo",()=>confirmBox("Geri al","Bu projede son kaydı geri alayım mı? Yeni oluşturduğum bir dosyaysa onu yedek klasörüne taşırım.","Geri al",()=>api("undo")));
const openPlace=target=>api("open",{target});
on("choose",projectList);
async function fileList(){
  const {files}=await api("files");
  const input=node("input"),list=node("div");input.placeholder="Dosya ara…";
  function filter(){
    const match=files.filter(f=>f.toLocaleLowerCase("tr").includes(input.value.toLocaleLowerCase("tr")));
    list.replaceChildren(...match.slice(0,100).map(name=>btn(name,async()=>{
      const {text}=await api("read",{name});
      modal(name,node("pre",text),btn("Mesaja ekle",()=>select(name),"primary"),btn("Kopyasını indir",()=>saveBlob(name,text)),btn("Listeye dön",fileList));
    },"entry")));
    if(!match.length)list.append(node("p","Gösterilecek dosya yok."));
    if(match.length>100)list.append(node("p","İlk 100 sonuç gösteriliyor. Aramayı daralt."));
  }
  input.oninput=filter;filter();
  modal("Proje • "+state.root,btn("Dosyalara dön",()=>mediaList()),node("p","Bu klasörde düzenlenebilen metin ve kod dosyaları · 1 MB’a kadar"),input,list);
}
const assets=(op,data={})=>api("media",{op,...data});
function attachMedia(name){
  select(name);media=name;attached="";
}
function createMedia(op,text="",name=""){
  const captions={pdf:"PDF oluştur",card:"Görsel kart oluştur",video:"Video oluştur",frame:"Kare al",image:"Görseli düzenle"};
  const parts=[],inputs={};
  function add(k,label,value="",multi=false){
    const el=inputs[k]=node(multi?"textarea":"input");el.value=value;
    el.setAttribute("aria-label",label);if(multi)el.rows=6;
    parts.push(node("small",label),el);
  }
  add("title","Başlık ve çıktı adı",name?name.replace(/\.[^.]+$/,"")+" - yeni":"");
  if(!name)add("text","İçerik",text,true);
  if(/\.(mp4|mov|mkv|webm|m4v|avi|3gp)$/i.test(name))add("start","Başlangıç (saniye)","0");
  if(op==="video")add("duration","Süre (saniye)","5");
  if(name){
    add("crop","Kırpma · sol, üst, genişlik, yükseklik (piksel)");
    add("width","Yeni genişlik (isteğe bağlı)");
  }
  const save=btn("Yeni dosya oluştur",async()=>{
    const options={op,name};
    for(const [k,input] of Object.entries(inputs))options[k]=input.value;
    save.disabled=true;save.textContent="İşleniyor…";
    try{
      const r=await assets("create",{options});
      modal("Kaydedildi",node("p",r.name),btn("Klasörü aç",()=>assets("open"),"primary"),btn("Mesaja ekle",()=>attachMedia(r.name)));
    }finally{save.disabled=false;save.textContent="Yeni dosya oluştur"}
  },"primary");
  if(op==="card")parts.unshift(node("p","Başlık ve kısa metinden 1280 × 720 piksel PNG hazırlar."));
  if(op==="video"&&!name)parts.unshift(node("p","Başlık ve metni seçtiğin süre boyunca gösteren sessiz bir MP4 hazırlar."));
  modal(captions[op],...parts,save);
}
function shareMedia(name){
  const targets=(state.hosts||[]).filter(h=>h.label);
  modal("Telefona gönder",node("p",name),...targets.map(h=>btn(h.label,async()=>{
    const r=await assets("send",{name,channel:h.channel});
    dialog.close();toast(r.existing?"Zaten bu cihazın paylaşımında.":"Paylaşıma eklendi • "+r.name);
  })),node("small",targets.length?"Eşitleme için telefonda Voxel açık ve paylaşım klasörü seçili olmalı.":"Önce Cihazlar bölümünden telefonunu eşleştir."));
}
async function mediaList(choose=false){
  const actions=node("div","","row"),list=node("div");
  actions.append(btn("Cihazdan dosya ekle",pickFile,"primary"),btn("Proje • "+state.root,fileList),btn("Klasörü aç",()=>assets("open")));
  const make=node("div","","row");
  make.append(btn("PDF oluştur",()=>createMedia("pdf")));
  const search=node("input");search.placeholder="Dosyalarda ara";
  search.oninput=()=>{for(const row of list.children)row.hidden=!row.textContent.toLocaleLowerCase("tr").includes(search.value.toLocaleLowerCase("tr"))};
  const status=node("small","Ekler yükleniyor…");
  modal(choose?"Mesaja dosya ekle":"Dosyalar",actions,...(choose?[]:[make]),status,search,list);
  const {items,sync}=await assets("manifest");
  status.textContent=sync?"Seçilen ekler Android ile otomatik eşitlenir.":"Bu bilgisayardaki ekler";
  if(!items.length)list.append(node("p","Henüz dosya yok."));
  const seen=new Set();
  for(const {name,hash} of items.sort((a,b)=>a.name.length-b.name.length)){
    if(choose&&hash&&seen.has(hash))continue;
    seen.add(hash);
    const row=node("div","","section"),line=node("div","","row");
    line.append(btn("Mesaja ekle",async()=>attachMedia((await assets("attach",{name})).name)));
    if(!sync)line.append(btn("Telefona gönder",()=>shareMedia(name)));
    const pic=/\.(png|webp|jpe?g|jfif|bmp|gif|tiff?|avif)$/i.test(name),movie=/\.(mp4|webm|mov|mkv|m4v|avi|3gp)$/i.test(name);
    if(!choose&&!name.startsWith("Telefon:")&&(pic||movie))line.append(btn(pic?"Düzenle":"Kare al",()=>createMedia(pic?"image":"frame","",name)),
      btn(pic?"Videoya çevir":"Kes ve kırp",()=>createMedia("video","",name)));
    row.append(node("strong",name),line);list.append(row);
  }
}
on("list",()=>mediaList());
let uploading=false, cancelUpload=false;
function pickFile(){
  if(uploading||transmitting||state?.active)return;
  $("upload").click();
}
on("attach",()=>mediaList(true));
on("fileChip",()=>{
  if(uploading){cancelUpload=true;return}
  select("");
});
$("upload").onchange=handle(async()=>{
  const file=$("upload").files[0];$("upload").value="";
  if(!file||uploading||transmitting||state?.active)return;
  const previous=media||attached,chip=$("fileChip"),owner=key;
  dialog.close();menuOff();
  uploading=true;cancelUpload=false;
  $("attach").disabled=$("send").disabled=true;
  chip.hidden=false;chip.textContent=file.name+" · %0 ×";
  async function transfer(op,data){
    if(owner!==key||cancelUpload)throw Error("Dosya ekleme iptal edildi.");
    return api("attachment",{op,...data});
  }
  try{
    const {id,chunk}=await transfer("uploadStart",{name:file.name,size:file.size});
    for(let offset=0;offset<file.size;){
      const bytes=new Uint8Array(await file.slice(offset,offset+chunk).arrayBuffer());
      let data="";
      for(let i=0;i<bytes.length;i+=24576)data+=btoa(String.fromCharCode(...bytes.subarray(i,i+24576)));
      offset=(await transfer("uploadPart",{id,offset,data})).offset;
      chip.textContent=file.name+" · %"+Math.round(100*offset/file.size)+" ×";
    }
    const {name,existing,hash}=await transfer("uploadEnd",{id});
    if(owner!==key||cancelUpload)throw Error("Dosya ekleme iptal edildi.");
    if(existing){
      chip.hidden=!previous;chip.textContent=previous+"   ×";
      confirmBox("Bu dosya zaten var",existing+" adlı dosyanın içeriği aynı. Mevcut dosyayı mesaja ekleyeyim mi?","Mevcut dosyayı ekle",async()=>{
        const r=await assets("reuse",{name,hash});attachMedia(r.name);
      });
      return;
    }
    attachMedia(name);
    if(name.endsWith(".bin"))toast("Metin okunabilir. Diğer ikili dosyalar için yalnız dosya bilgisi gösterilir.");
  }catch(err){
    chip.hidden=!previous;chip.textContent=previous+"   ×";
    throw err;
  }finally{
    uploading=false;$("attach").disabled=!!state?.active;
    $("send").disabled=!state?.ready&&!state?.active;
  }
});
async function newQR(){
  const box=node("div","Kod oluşturuluyor…","qrBox");box.id="qrBlock";
  modal("Cihaz ekle",box);
  let r;
  try{r=await api("connect")}
  catch(err){
    box.replaceChildren(node("p",err.message),btn("Tekrar dene",newQR,"primary"));
    return;
  }
  hostVersion++;
  if(!box.isConnected||!dialog.open)return;
  if(localInvite){
    hosts.get(localInvite.channel)?.close();
    hosts.delete(localInvite.channel);
  }
  localInvite={channel:r.channel,pin:r.pin,deadline:Date.now()+300000};
  box.dataset.channel=r.channel;
  const qr=node("img","","qr");qr.src=r.image;qr.alt="Voxel eşleştirme kodu";
  const status=node("p","Sinyal sunucusuna bağlanıyor…");status.id="qrStatus";
  status.setAttribute("role","status");
  const code=node("input");code.readOnly=true;code.value=r.pin;code.hidden=true;
  code.setAttribute("aria-label","Tek kullanımlık bağlantı kodu");
  const actions=node("div","","row");
  const toggle=btn("Kodu göster",()=>{
    code.hidden=!code.hidden;toggle.textContent=code.hidden?"Kodu göster":"Kodu gizle";
    if(!code.hidden)code.select();
  });
  actions.append(toggle,btn("Kopyala",()=>copy(r.pin)),btn("Yenile",newQR));
  box.replaceChildren(qr,status,node("p","Web için QR’ı tara. Android uygulamasında kodu gir."),code,actions);
  if(!Array.isArray(state.hosts))box.append(node("p","Eski PC sürümü açık. Kalıcı eşleştirme için Voxel’den çıkıp VOXEL.cmd ile yeniden aç."));
  startHost(r);
}
async function disconnect(channel){
  await api("disconnect",{channel});dialog.close();await refresh();
}
on("connect",()=>{
  if(!state.hosts?.some(h=>h.label))return newQR();
  const items=[btn("Cihaz ekle",newQR,"primary"),btn("Sağ tık menüsünü kur",async()=>{await api("installMenu");toast("Menü kuruldu.")})];
  if(state.lastDelivery)items.push(node("p","Son gönderim • "+state.lastDelivery));
  for(const h of state.hosts||[]){
    if(!h.label)continue;
    const row=node("div","","row");
    row.append(node("span",h.label),btn("Klasör",()=>api("shareFolder",{channel:h.channel})),
      state.hosts[0]===h?node("small","Varsayılan"):btn("Varsayılan yap",async()=>{await api("prefer",{channel:h.channel});dialog.close();await refresh()}),
      btn("Kaldır",()=>disconnect(h.channel)));
    if(h.label.startsWith("Voxel Android · ")){
      row.append(btn(h.pcAccess?"PC erişimini kapat":"PC erişimi ver",()=>confirmBox(h.label,
        h.pcAccess?"Terminal, pencere ve ek proje erişimi kapatılacak.":"Bu uygulama tüm projelere erişebilir ve Windows hesabınla komut çalıştırabilir. Yalnız kendi telefonuna izin ver.",
        h.pcAccess?"Erişimi kapat":"İzin ver",()=>api("deviceAccess",{channel:h.channel,allow:!h.pcAccess}))));
    }
    items.push(row);
  }
  modal("Cihazlar",...items);
});
function example(q="",a=""){
  const input=node("textarea"),out=node("textarea");input.rows=3;out.rows=7;
  input.placeholder="Soru";out.placeholder="Kontrol ettiğin ideal cevap";input.value=q;out.value=a;
  modal("Eğitim örneği",node("p","Hataları düzelt, kişisel bilgileri ve anahtarları çıkar. Örnek yalnız bilgisayara kaydedilir. Model henüz eğitilmez."),input,out,
    btn("Örneği sakla",async()=>{await api("example",{question:input.value,answer:out.value});dialog.close();toast("veri/ornekler.jsonl dosyasına eklendi.")},"primary"));
}
on("learn",()=>modal("Bilgi ve eğitim",node("p","Bilgi klasörüne kendi .txt ve .md notlarını ekle. Voxel ilgili notları gerektiğinde kullanır."),
    btn("Bilgi klasörünü aç",()=>openPlace("notes"),"primary"),
    node("p","Kontrol ettiğin doğru soru ve cevapları kaydet. Benzer sorularda Voxel en yakın örneği kullanabilir. Sohbetler kendiliğinden eğitim verisi olmaz."),
    btn("Eğitim verilerini yönet",()=>trainingList()),btn("Örnek ekle",()=>example()),btn("Eğitim kılavuzu",()=>openPlace("train")),btn("Veri ve yedekler",()=>openPlace("data"))));
async function trainingList(scope="project",start=0,project=state.project){
  const manual=scope==="manual",exercise=scope==="exercise";
  const call=opts=>api("training",{manual,exercise,start,project,...opts});
  const page=await call({});
  const pools={project:"Otomatik",manual:"Elle onaylananlar",exercise:"Alıştırmalar"};
  const tabs=node("div","","training-tabs");
  for(const [key,label] of Object.entries(pools)){
    const tab=btn(label,()=>trainingList(key,0,project),key===scope?"primary":"");
    tab.setAttribute("aria-pressed",String(key===scope));tabs.append(tab);
  }
  const parts=[tabs,node("p",(exercise?"Doğrulanmış alıştırmalar":manual?"Tüm projeler":state.root)+" · "+page.total+" örnek · "+(page.excluded||0)+" eğitim dışında"),
    node("p","Kanıt puanı · Geçen test 75, hata sonrası geçen test 90, kullanıcı onayı 100. Puan doğruluk yüzdesi değildir.")];
  if(exercise)parts.push(node("p","Bu örnekler yerel testlerle doğrulandı. Kişisel görevlerden ayrı tutulur. Paketlemek için EGITIM_9B.cmd --alistirma kullan."));
  for(const {id,messages:[q,a],meta} of page.items){
    const detail=node("details"),out=node("textarea");
    out.rows=7;out.value=a.content;out.maxLength=14000;
    const refreshList=()=>trainingList(scope,page.start,project);
    const mark=meta.excluded==="undo"?"Geri alındı":meta.excluded?"Eğitim dışında":(meta.score??(manual?100:75));
    detail.append(node("summary",mark+" · "+q.content.slice(0,72)),
      node("p",[meta.runner,meta.files&&meta.files+" dosya",meta.checks?"İlk sürümde "+meta.failedBefore+" hata, düzeltilmiş sürümde "+meta.checks+" kontrol geçti":meta.error,meta.review==="corrected"?"Elle değişti, tekrar sınanmadı":meta.review&&"Kullanıcı onaylı"].filter(Boolean).join(" · ")),
      node("pre",q.content),out,
      btn(meta.excluded?"Düzelt ve eğitime ekle":"Doğru yanıtı kaydet",async()=>{await call({id,action:"correct",answer:out.value});await refreshList()}),
      btn(meta.excluded?"Tekrar ekle":"Eğitimden çıkar",async()=>{await call({id,action:meta.excluded?"restore":"exclude"});await refreshList()}),
      btn("Sil",()=>modal("Örneği sil",node("p","Dışa aktarılan kopyalar korunur."),
        btn("Sil",async()=>{await call({id,action:"delete"});await refreshList()},"primary"),btn("Vazgeç",refreshList))));
    parts.push(detail);
  }
  if(page.start)parts.push(btn("Önceki",()=>trainingList(scope,page.start-10,project)));
  if(page.start+10<page.total)parts.push(btn("Sonraki",()=>trainingList(scope,page.start+10,project)));
  modal("Eğitim verileri",...parts);
}
async function projectLessons(){
  const project=state.project;
  const {enabled,count,training,examples}=await api("lessons",{project});
  const capture=btn(training?"Otomatik kaydı kapat":"Otomatik kaydı aç",async()=>{
    await api("lessons",{project,training:!training});
    await projectLessons();
  });
  const erase=btn("Otomatik örnekleri sil",()=>confirmBox("Otomatik örnekleri sil","Bu projenin otomatik örnekleri silinecek. Daha önce dışa aktarılan kopyalar kalacak.","Sil",async()=>{
    await api("lessons",{project,erase:true});
    await projectLessons();
  }));
  erase.disabled=!examples;
  const toggle=btn(enabled?"İpuçlarını kapat":"İpuçlarını aç",async()=>{
    await api("lessons",{project,enabled:!enabled});
    await projectLessons();
  });
  const clear=btn("İpuçlarını sil",()=>confirmBox("İpuçlarını sil","Bu projenin tüm düzeltme ipuçları silinecek.","Sil",async()=>{
    await api("lessons",{project,clear:true});
    toast("Projenin düzeltme ipuçları silindi.");
  }));
  clear.disabled=!count;
  modal("Görev hafızası",node("p",state.root),
    node("p",(enabled?"Açık":"Kapalı")+" · "+count+" yerel ipucu"),
    node("p","Bir Python testi tek bir kaynak dosya düzeltildikten sonra geçerse Voxel, aynı hata tekrarlandığında o dosyayı incelemeyi önerir. Yalnızca bu bilgisayarda dosya ve hata eşleştirmeleri saklanır. Konuşmalar, kod ve komut çıktıları bu hafızaya kaydedilmez."),
    toggle,clear,
    node("p","Otomatik eğitim verisi · "+(training?"Açık":"Kapalı")+" · "+examples+" örnek"),
    node("p","Desteklenen Python, JavaScript, C# ve Unity testleri geçince isteğin ve kod sürümleri bu bilgisayara kaydedilir. Gizli bilgi içeren projelerde açma. EGITIM_VERISI.cmd bu örnekleri de alır."),
    capture,btn("Örnekleri incele",()=>trainingList()),erase);
}
async function preferences(){
  const input=node("textarea");input.maxLength=1200;input.rows=6;input.placeholder="Örneğin, Türkçe ve kısa cevap ver. Python kullanırken önce bir örnek göster.";
  input.value=(await api("prefs")).text;
  modal("Tercihler",node("p","Voxel’in bilgisayardaki her yeni görevde hatırlamasını istediğin şeyleri yaz. Şifre veya kişisel anahtar ekleme."),input,
    btn("Kaydet",async()=>{await api("prefs",{text:input.value});dialog.close();toast("Tercihler kaydedildi.")},"primary"));
}
on("exit",()=>confirmBox("Voxel’den çık","Model durur ve telefon bağlantısı kapanır. Kaydedilmiş dosyalar korunur.","Voxel’i kapat",async()=>{
  await api("quit");offline=true;locked();$("loginInfo").textContent="Voxel kapandı. Bu sekmeyi kapatabilirsin.";
}));


function view(){
  const home=!state?.messages?.length||showHub;
  $("welcome").hidden=!home;$("thread").hidden=home;
}
let collapse;
function expand(value){
  clearTimeout(collapse);expanded=value;
  $("hub").classList.toggle("expanded",value);
  $("owl").setAttribute("aria-expanded",String(value));
  for(const wing of [$("leftWing"),$("rightWing")])wing.inert=!value;
}
function hub(){
  if(state.active)return toast("Önce açık görevi bitir veya durdur.");
  menuOff();showHub=true;view();expand(true);
}
function resume(){
  showHub=false;menuOff();view();
}
on("back",hub);on("home",hub);
on("owl",e=>{
  if(!expanded)expand(true);
  else if(state.messages.length)resume();
  else if(e.detail===0||e.pointerType==="touch")expand(false);
  else field.focus();
});
$("hub").onpointerenter=e=>{if(e.pointerType==="mouse")expand(true)};
$("hub").onpointerleave=e=>{if(e.pointerType==="mouse")collapse=setTimeout(()=>expand(false),330)};
$("hub").onkeydown=e=>{if(e.key==="ArrowLeft"||e.key==="ArrowRight"){
  e.preventDefault();expand(true);$(e.key==="ArrowLeft"?"leftWing":"rightWing").firstChild.focus();
}};
document.addEventListener("pointermove",e=>{
  if($("welcome").hidden)return;
  document.body.classList.toggle("lookLeft",e.clientX<innerWidth*.41);
  document.body.classList.toggle("lookRight",e.clientX>innerWidth*.59);
});
on("mode",()=>mode(!agent));
document.addEventListener("keydown",e=>{
  if(dialog.open||$("layout").hidden)return;
  if(e.key==="Escape"){resume();document.activeElement.blur()}
  if(e.key==="k"&&e.ctrlKey){e.preventDefault();hub()}
  if(e.key==="/"&&!e.ctrlKey&&e.target!==field){e.preventDefault();field.focus()}
});
const commands={
  choose:["Projeler","folder"],list:["Dosyalar","files"],fresh:["Yeni sohbet","plus"],
  chat:["Assistant","bubble"],agent:["Coder","code"],picture:["Dosya ekle","plus"],
  undo:["Geri al","undo"],backups:["Yedekler","cloud"],custom:["Özelleştir","grid"],
  settings:["Ayarlar","settings"],plan:["Plan yap","sun"],make:["Dosya oluştur","edit"],
  fix:[phone?"Dosya ekle":"Projeyi incele","code"],prompt:["Kendi görevim","edit"]
};
if(!phone)Object.assign(commands,{terminal:["Terminal","terminal"],desktop:["Masaüstü","monitor"],
  mini:["Mini Voxel","mini"],learn:["Eğitim","book"],connect:["Telefon","phone"]});
const storeId=phone?"voxelMenuPhone":"voxelMenuPC";
const defaults=["choose","list",phone?"picture":"terminal",phone?"undo":"desktop","chat","custom"].map(id=>({id}));
function menuConfig(){
  try{
    const v=JSON.parse(localStorage.getItem(storeId));
    if(v?.length===6&&v.every(x=>Object.hasOwn(commands,x.id)))return v;
  }catch{}
  return defaults;
}
function drawMenu(){
  $("leftWing").replaceChildren();$("rightWing").replaceChildren();
  menuConfig().forEach(({id,label,prompt},index)=>{
    const [caption,symbol]=commands[id];
    const button=btn("",()=>{
      resume();
      if(id==="picture")return pickFile();
      if(id==="prompt")return draft(prompt,true);
      if($(id).disabled)return toast(id==="undo"?"Geri alınabilecek bir kayıt yok.":"Önce etkin görevi tamamla.");
      $(id).click();
      if(id==="chat"||id==="agent")field.focus();
    });
    icon(button,symbol);button.append(node("span",label||caption));
    $(index<3?"leftWing":"rightWing").append(button)
  });
}
on("custom",()=>{
  const rows=[],config=menuConfig();
  config.forEach((v,i)=>{
    const row=node("div","","section"),label=node("label",(i<3?"Sol ":"Sağ ")+(i%3+1)),select=node("select");
    for(const [id,[name]] of Object.entries(commands))select.add(new Option(name,id));
    select.value=v.id;label.append(select);
    const name=node("input"),prompt=node("textarea");
    name.placeholder="Özel başlık (isteğe bağlı)";name.maxLength=15;name.value=v.label||"";
    prompt.placeholder="Mesaj kutusuna gelecek görevi yaz";prompt.maxLength=2500;prompt.value=v.prompt||"";
    select.onchange=()=>{prompt.hidden=select.value!=="prompt";name.value=""};
    prompt.hidden=v.id!=="prompt";row.append(label,name,prompt);rows.push({row,select,name,prompt});
  });
  modal("Baykuş kısayolları",node("p","Altı tuşu bu cihaz için düzenle. Kendi görevim seçeneği sık kullandığın mesajı hazırlar."),
    ...rows.map(r=>r.row),btn("Kaydet",()=>{
      const values=rows.map(r=>({id:r.select.value,label:r.name.value.trim(),prompt:r.prompt.value.trim()}));
      if(values.some(v=>v.id==="prompt"&&!v.prompt))throw Error("Kendi görevin için bir mesaj yaz.");
      localStorage.setItem(storeId,JSON.stringify(values));drawMenu();dialog.close();hub()
    },"primary"),btn("Varsayılana dön",()=>{localStorage.removeItem(storeId);drawMenu();dialog.close();hub()}));
});
drawMenu();expand(false);

function option(text,checked=false){
  const label=node("label"),box=node("input");box.type="checkbox";box.checked=checked;
  label.append(box,node("span",text));return {box,label};
}
function syncText(item){
  if(!item.backup)return "Yedekleme kapalı";
  const s=item.sync;
  if(s.pending)return "Yedekleniyor…";
  const out=s.time?[s.time,"Belgeler · "+s.count+" dosya"]:["Yedek bekleniyor"];
  if(s.cloud!=null)out.push("Drive klasörü · "+s.cloud);
  if(s.skip)out.push(s.skip+" atlandı");
  if(s.conflict)out.push(s.conflict+" ayrı kopya");
  if(s.error)out.push(s.error);
  return out.join("   /   ");
}
function clearDraft(){
  media="";
  field.value="";field.oninput();attached="";$("fileChip").hidden=true;
}
async function projectList(){
  const {items,current}=await api("projects"),parts=[];
  parts.push(node("p","Proje değişince sohbet temizlenir. Voxel seçtiğin projedeki asıl dosyalarla çalışır."));
  for(const p of items){
    const row=node("div","","section");
    row.append(btn((current===p.id?"✓  ":"")+p.name,async()=>{
      if(current!==p.id){
        await api("select",{id:p.id});clearDraft();await refresh()
      }
      dialog.close();resume();mode(true)
    },current===p.id?"primary":"entry"));
    if(!phone)row.append(node("small",p.path));
    if(p.id!=="telefon"){
      row.append(node("small",syncText(p)));
      if(!phone){
        const share=option("Telefonda aç",p.phone),backup=option("Belgeler’e yedekle",p.backup);
        const cloud=option("Bu projenin uygun dosyalarını Drive’ım → Voxel Projeler’e de yükle",p.drive);
        cloud.box.disabled=!p.backup;
        const save=btn("Bu izinleri kaydet",async()=>{
          await api("projectSettings",{id:p.id,phone:share.box.checked,backup:backup.box.checked,drive:cloud.box.checked});
          await projectList();await refresh();
        });
        save.hidden=true;
        share.box.onchange=backup.box.onchange=cloud.box.onchange=()=>{
          save.hidden=false;cloud.box.disabled=!backup.box.checked;
          if(!backup.box.checked)cloud.box.checked=false;
        };
        row.append(share.label,backup.label,cloud.label,save);
      }
    }
    parts.push(row);
  }
  if(!phone){
    const share=option("Telefondan gör ve düzenle",true),backup=option("Belgeler’e otomatik yedekle",true);
    const add=btn("Bilgisayardan proje ekle…",async()=>{
      add.disabled=true;
      try{
        await api("folder",{target:"select",share:share.box.checked,backup:backup.box.checked});
        await refresh();dialog.close();resume();mode(true)
      }finally{add.disabled=false}
    },"primary");
    parts.push(node("h3","Yeni proje"),node("p","Yalnızca paylaşmak istediğin proje klasörünü seç. Gizli dosyaları önceden .voxelignore listesine ekle. İzinleri kapatmak eski yedekleri silmez."),
      share.label,backup.label,add,btn("Aktif klasörü aç",()=>openPlace("work")),btn("VS Code ile aç",()=>openPlace("code")));
  }
  modal("Projeler",...parts);
}
on("backups",async()=>{
  const {items,current}=await api("projects"),parts=[];
  for(const p of items.filter(i=>i.id!=="telefon")){
    const row=node("div","","section");row.append(node("strong",p.name),node("small",syncText(p)));
    if(!phone&&p.id===current&&p.backup)row.append(btn("Şimdi yedekle",async()=>{
      await api("backup");dialog.close();toast("Yedekleme sıraya alındı.")
    }));
    parts.push(row)
  }
  if(!phone)parts.push(btn("Belgeler’de aç",()=>openPlace("backups")));
  if(items.some(p=>p.drive))parts.push(btn("Google Drive’da aç",()=>phone?window.open("https://drive.google.com/drive/folders/1ppKdbM0Bd4auHpe1gAXrnif6PFV2SKwb","_blank","noopener,noreferrer"):openPlace("cloud"),"primary"));
  parts.push(btn("Durumu yenile",()=>$("backups").click()),btn("Projeleri yönet",projectList));
  modal("Proje yedekleri",node("p","Voxel değişiklik yaptığında ve açılışta uygun dosyaları kopyalar. Varsayılan konum Belgeler → Voxel Projeler. Drive’a yüklemek için proje ayarlarından ayrıca izin vermen gerekir. Yedekte düzenlediğin dosyanın yanına ayrı kopya konur. Silinenler yedekte kalır."),...parts);
});

on("terminal",()=>{
  const command=node("textarea");command.rows=4;command.placeholder="Örneğin git status";
  modal("PowerShell",node("p","Başlangıç klasörü "+state.root),node("p","Gönderdiğin komut Windows hesabının yetkileriyle çalışır. Proje dışını da değiştirebilir."),
    command,btn("Komutu hazırla",()=>{
      if(!command.value.trim())throw Error("Bir komut gir.");
      dialog.close();draft("/ps "+command.value.trim(),true)
    },"primary"),
    btn("Git durumunu göster",()=>{command.value="git status --short"}),
    btn("Testleri Voxel’e buldur",()=>{dialog.close();draft("Projeyi incele ve uygun testleri çalıştır. Sonucu Türkçe açıkla.",true)}));
});
on("desktop",async()=>{
  const {items,selected}=await api("windows");
  const choices=items.map(item=>({...option(item.title,selected.includes(item.id)),id:item.id}));
  async function allow(ids){
    await api("access",{ids});await refresh();dialog.close();field.focus();
    toast(ids.length?"Pencereler seçildi. Görevi yaz.":"Pencere erişimi kapatıldı.");
  }
  modal("Masaüstü denetimi",node("p","En fazla altı açık pencere seç. Seçilen pencerelerde görüntüleme ve giriş işlemleri otomatik yapılır. Hassas bilgileri gizle. İşlem öncesinde Esc tuşunu basılı tutarak iptal edebilirsin."),
    ...(!state.vision?[node("p","Görsel model henüz hazır değil.")]:[]),
    ...choices.map(c=>c.label),btn("Seçimi uygula",()=>allow(choices.filter(c=>c.box.checked).map(c=>c.id)),"primary"),
    btn("Erişimi kapat",()=>allow([])),btn("Listeyi yenile",()=>$("desktop").click()));
});
on("mini",async()=>{menuOff();await api("mini")});
on("settings",()=>{
  const parts=[node("p","Voxel · Qwen3.5 9B · Q4_K_M · "+state.status),
    node("p",(state.ctx||"—")+" token bağlam · "+(state.vision?"Görsel okuma açık":"Yalnızca metin")+(state.speed?" · Son hız "+state.speed+" token/sn":"")),
    btn("Baykuşu özelleştir",()=>$("custom").click())];
  if(!phone)parts.push(btn("Voxel’in hatırlayacakları",preferences),btn("Görev hafızası",projectLessons),btn("Bilgi ve eğitim",()=>$("learn").click()),node("p",state.hotkey?"Ctrl + Alt + V ile mini pencereyi açabilirsin.":"Mini pencereyi alt menüden açabilirsin."));
  if(phone)parts.push(btn("Bu cihazdan çık",()=>{locked();dialog.close()}));
  parts.push(btn("Projeleri yönet",projectList));
  modal("Ayarlar",...parts)
});
on("help",()=>phone?modal("Telefon kılavuzu",node("p","Üst oka dokun, mevcut klasörün adına bas ve bilgisayardan paylaştığın projeyi seç. Dosyalar’dan kodu açıp mesaja ekleyebilirsin. Kaydetmeden önce değişiklikleri incele."),node("p","Terminal, fare ve klavye yalnız bilgisayarda kullanılabilir. Bilgisayar açık, Voxel çalışır ve bilgisayardaki eşleştirme sekmesi açık olmalı."),btn("Proje seç",projectList,"primary")):openPlace("help"));

;
(async()=>{
  if(phone){
    try{
      const saved=JSON.parse(localStorage.getItem("voxelDevice"));
      if(saved?.pairing&&saved.key){pairing=saved.pairing;key=saved.key}
    }catch{}
  }
  if(phone&&hash.has("v")&&hash.get("v")!==pairing){
    try{await pair(hash.get("v"))}catch(err){toast(err.message)}
  }else if(key&&(!phone||pairing)){
    if(phone){$("login").hidden=false;$("linkState").textContent="Yeniden bağlanılıyor…"}
    sessionStorage.setItem("voxelSession",key);await refresh()
  }else locked();
  const loop=async()=>{await refresh();setTimeout(loop,state?.active?600:1900)};
  setTimeout(loop,800);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh()});
  window.addEventListener("online",()=>{stopHosting();refresh()});
  window.addEventListener("pageshow",e=>{if(e.persisted)refresh()});
  if(!phone&&state&&hash.has("phone"))await handle(newQR)();
})();
