"use strict";
const prefix=new URL(".",document.querySelector("script[src$='catalog.js']").src).href;
const $=id=>document.getElementById(id);
const fmt=n=>n.toLocaleString("ru-RU");
const bytes=n=>n>=1048576?(n/1048576).toFixed(1)+" МиБ":n>=1024?(n/1024).toFixed(1)+" КиБ":fmt(n)+" Б";
function el(parent,tag,text="",cls=""){
  const node=document.createElement(tag);
  node.className=cls;
  node.textContent=text;
  parent.append(node);
  return node;
}
function btn(parent,title,action){
  const node=el(parent,"button",title);
  node.onclick=action;
  return node;
}
function download(parent,title,href,name){
  btn(parent,title,()=>{
    const raw=atob(catalog.downloads[href]);
    save(Uint8Array.from(raw,c=>c.charCodeAt(0)),"application/octet-stream",name);
  });
}
function save(content,type,name){
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([content],{type}));link.download=name;
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
}
function meshView(card,mesh){
  const canvas=el(card,"canvas");
  canvas.width=900;canvas.height=600;
  canvas.tabIndex=0;
  canvas.setAttribute("aria-label","Поворот стрелками, масштаб кнопками плюс и минус");
  const vertices=mesh.vertices;
  const center=[0,1,2].map(i=>{
    const a=vertices.map(v=>v[i]);
    return (Math.min(...a)+Math.max(...a))/2;
  });
  const points=vertices.map(p=>p.map((x,i)=>x-center[i]));
  const radius=Math.max(...points.map(p=>Math.hypot(...p)))||1;
  let yaw=.56,pitch=-.56,scale=1,wire=true;
  const ctx=canvas.getContext("2d");
  function paint(){
    const a=Math.cos(yaw),b=Math.sin(yaw),c=Math.cos(pitch),d=Math.sin(pitch);
    const v=points.map(([x,y,z])=>{
      const u=x*a+z*b,w=z*a-x*b,h=y*c-w*d,t=y*d+w*c;
      const k=264*scale/radius;
      return [450+k*u,300-k*h,k*t];
    });
    ctx.clearRect(0,0,900,600);
    const faces=mesh.faces.map(([i,j,k])=>[v[i],v[j],v[k],v[i][2]+v[j][2]+v[k][2]]);
    faces.sort((x,y)=>x[3]-y[3]);
    for(const [p,q,r] of faces){
      const u=q.map((x,i)=>x-p[i]),w=r.map((x,i)=>x-p[i]);
      const nx=u[1]*w[2]-u[2]*w[1],ny=u[2]*w[0]-u[0]*w[2],nz=u[0]*w[1]-u[1]*w[0];
      const light=Math.abs((-.35*nx-.5*ny+.77*nz)/(Math.hypot(nx,ny,nz)||1));
      ctx.fillStyle="hsl(168 46% "+(27+light*48)+"%)";
      ctx.beginPath();ctx.moveTo(p[0],p[1]);ctx.lineTo(q[0],q[1]);ctx.lineTo(r[0],r[1]);ctx.closePath();
      ctx.fill();ctx.strokeStyle=wire?"#123c48a8":ctx.fillStyle;ctx.lineWidth=wire?1.6:1;ctx.stroke();
    }
  }
  canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId);
  canvas.onpointermove=e=>{
    if(canvas.hasPointerCapture(e.pointerId)){yaw+=e.movementX*.015;pitch+=e.movementY*.015;paint()}
  };
  function zoom(x){scale=Math.min(4,Math.max(.25,scale*x));paint()}
  canvas.onkeydown=e=>{
    if(!e.key.startsWith("Arrow"))return;
    e.preventDefault();
    yaw+=(e.key==="ArrowLeft"?-.15:e.key==="ArrowRight" ? .15 : 0);
    pitch+=(e.key==="ArrowUp"?-.15:e.key==="ArrowDown" ? .15 : 0);
    paint();
  };
  const controls=el(card,"div","","bar");
  el(controls,"small",fmt(vertices.length)+" вершин · "+fmt(mesh.faces.length)+" треуг.");
  btn(controls,"−",()=>zoom(.8));btn(controls,"+",()=>zoom(1.25));
  btn(controls,"Сетка",()=>{wire=!wire;paint()});
  paint();
}

if(typeof catalog==="undefined"){
  $("results").hidden=true;
  $("card").textContent="Для первой сборки откройте терминал в каталоге PetitPlanetDB и запустите в окружении проекта python -m ppdb.explorer";
}else{

const items=catalog.items, size=48;
const refs=new Map();
function add(i,link){
  if(!refs.has(i))refs.set(i,[]);
  refs.get(i).push(link);
}
for(const [a,field,b] of catalog.edges){add(a,[b,field,"→"]);add(b,[a,field,"←"])}
const files=catalog.integrity?.files||[];
const selectButtons=new Map();
let active="",page=0,matches=[],selected=-1,historyStack=[],auditing=false;
const title=r=>r.name||r.path?.split("/").at(-1)||r.type+" #"+r.id;
const haystack=r=>[title(r),r.id,r.type,r.sha256,r.md5,r.path,r.source,r.properties?.m_ClassName,r.properties?.m_Namespace,
 r.properties?.m_AssemblyName,r.label,r.properties?.m_Text,r.resources?.join(" "),r.text].join(" ").toLowerCase();
const searchIndex=items.map(haystack), fileIndex=files.map(haystack);
const sorter=new Intl.Collator("ru",{numeric:true});
const choices=(parent,names)=>parent.replaceChildren(...names.map(([label,value])=>new Option(label,value)));
function openSource(file,checks=false){
  active=file;auditing=checks;selected=-1;historyStack=[];
  $("search").value="";$("duplicates").checked=false;
  const types=new Set((checks?files:items).filter(r=>!file||r.file===file).map(r=>checks?r.status:r.type));
  choices($("type"),[[checks?"Все статусы":"Все типы",""],...[...types].sort().map(k=>[k,k])]);
  $("order").value="name";
  for(const [key,b] of selectButtons)b.classList.toggle("active",key===(checks?"audit":file));
  const info=catalog.files.find(x=>x.path===file);
  $("info").textContent=checks?"Снимок проверки · "+new Date(catalog.integrity.checked).toLocaleString("ru-RU"):
    info?info.path+" · "+info.format+(info.error?" · "+info.error:" · "+bytes(info.bytes)):
    fmt(items.length)+" объектов · "+catalog.files.length+" файлов";
  if(checks){
    const labels={snapshot:"Снимок",sophon:"Sophon",versions:"Манифест"};
    for(const [key,c] of Object.entries(catalog.integrity.checks)){
      el($("info"),"span",labels[key]+" · "+fmt(c.matched)+" / "+fmt(c.checked));
    }
    el($("info"),"span","Уникальных SHA-256 · "+fmt(catalog.integrity.unique));
  }
  filter();
}
function filter(){
  const q=$("search").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const type=$("type").value,dup=$("duplicates").checked,order=$("order").value;
  const data=auditing?files:items, index=auditing?fileIndex:searchIndex;
  matches=[];
  data.forEach((r,i)=>{
    if(active && r.file!==active || type && (auditing?r.status:r.type)!==type || dup && r.copies<2)return;
    if(q.every(w=>index[i].includes(w)))matches.push(i);
  });
  matches.sort((i,j)=>order==="size"?(data[j].bytes||0)-(data[i].bytes||0):
    sorter.compare(order==="id"?data[i].id||data[i].path:title(data[i]),order==="id"?data[j].id||data[j].path:title(data[j])));
  page=0;historyStack=[];
  selected=matches[0]??-1;
  draw();detail(selected);
}
function draw(){
  const list=$("list"),start=page*size;
  list.scrollTop=0;list.replaceChildren();
  $("count").textContent=matches.length?fmt(start+1)+"–"+fmt(Math.min(start+size,matches.length))+" из "+fmt(matches.length):"Нет совпадений";
  $("prev").disabled=!page;$("next").disabled=start+size>=matches.length;
  for(const i of matches.slice(start,start+size)){
    const r=(auditing?files:items)[i];
    const b=btn(list,"",()=>{historyStack=[];detail(i,true)});
    b.dataset.index=i;b.classList.toggle("active",i===selected);
    const block=el(b,"span");
    el(block,"strong",title(r));
    el(block,"small",auditing?r.path:r.type+" · #"+r.id);
    el(b,"small",bytes(r.bytes||0));
  }
}
function detail(i,scroll=false){
  const card=$("card");
  card.replaceChildren();card.scrollTop=0;
  selected=i;
  for(const b of $("list").children)b.classList.toggle("active",+b.dataset.index===i);
  if(i<0){el(card,"h2","Нет совпадений");el(card,"p","Измените запрос или выберите другой тип.");return}
  const r=(auditing?files:items)[i];
  const actions=el(card,"div","","actions");
  if(historyStack.length)btn(actions,"← Назад",()=>detail(historyStack.pop()));
  el(actions,"small",auditing?"ФАЙЛ":r.type,"badge");
  const linked=(refs.get(i)||[]).map(([to,field,direction])=>({direction,field,source:items[to].source,id:items[to].id}));
  const basename=auditing?"file":r.type+"_"+r.id;
  btn(actions,"JSON ↓",()=>save(JSON.stringify(auditing?r:{...r,links:linked},null,2),"application/json",basename+".json"));
  if(r.preview)download(actions,"PNG ↓",r.preview,basename+".png");
  if(r.payload)download(actions,"TextAsset ↓",r.payload,basename+".bytes");
  if(r.obj)download(actions,"OBJ ↓",r.obj,basename+".obj");
  el(card,"h2",title(r));
  if(r.mesh)meshView(card,r.mesh);
  if(r.preview){
    const img=el(card,"img");img.src=new URL(r.preview,prefix).href;img.alt=title(r);
  }
  if(r.text!==undefined)el(card,"pre",r.text+(r.truncated?"\n… Полное содержимое в TextAsset.":""));
  if(r.label)el(card,"pre",r.label);
  if(r.note)el(card,"p",r.note);
  if(r.partial)el(card,"p","Доступен заголовок MonoBehaviour. Встроенной схемы полей нет.");
  if(r.fieldsError)el(card,"p","Поля не прочитаны · "+r.fieldsError);
  const dl=el(card,"dl");
  const labels={path:"Путь",source:"Источник",unity:"Unity",id:"pathID",classID:"classID",bytes:"Байт",offset:"Смещение",width:"Ширина",height:"Высота",copies:"С тем же SHA",resources:"Ресурсы",sha256:"SHA-256",md5:"MD5",snapshot:"Снимок",sophon:"Sophon",versions:"Манифест",status:"Статус"};
  for(const [k,label] of Object.entries(labels)){
    const v=r[k];if(v===undefined)continue;
    el(dl,"dt",label);el(dl,"dd",typeof v==="boolean"?(v?"Совпало":"Расхождение"):String(v));
  }
  if(r.copies>1)btn(card,"Найти все копии",()=>{
    if(!auditing)openSource("");
    $("type").value="";$("search").value=r.sha256;filter();
  });
  if(r.properties){
    const details=el(card,"details");
    el(details,"summary","Сериализованные поля");el(details,"pre",JSON.stringify(r.properties,null,2));
    details.open=r.type==="MonoScript";
  }
  if(!auditing && linked.length){
    el(card,"h3","Связи · "+fmt(linked.length));
    const links=el(card,"div","","refs");
    let start=0;
    function more(){
      const range=refs.get(i).slice(start,start+30);
      for(const [target,key,dir] of range){
        const x=items[target];
        btn(links,dir+" "+key+" · "+title(x)+" #"+x.id,()=>{historyStack.push(i);detail(target)});
      }
      start+=range.length;
      if(start<linked.length){const b=btn(links,"Показать ещё",()=>{b.remove();more()})}
    }
    more();
  }
  if(r.unresolved)el(card,"pre",JSON.stringify(r.unresolved,null,2));
  if(scroll && innerWidth<=960)card.scrollIntoView();
}
$("csv").onclick=()=>{
  const keys=auditing?["path","status","bytes","sha256","md5","copies"]:["source","id","type","name","bytes","sha256","copies"];
  function cell(x){
    let s=String(x??"");if(/^\s*[=+\-@]/.test(s))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  }
  const lines=matches.map(i=>keys.map(k=>cell((auditing?files:items)[i][k])).join(";"));
  save("\ufeff"+[keys.join(";"),...lines].join("\r\n"),"text/csv","catalog.csv");
};
$("prev").onclick=()=>{page--;draw()};
$("next").onclick=()=>{page++;draw()};
for(const k of ["type","order","duplicates"])$(k).onchange=filter;
let timer,initialMesh=true;
$("type").addEventListener("change",()=>{initialMesh=false});
$("search").oninput=()=>{
  if(initialMesh && $("type").value==="Mesh")$("type").value="";
  initialMesh=false;
  clearTimeout(timer);timer=setTimeout(filter,120);
};
document.onkeydown=e=>{
  if(e.key==="/"&&document.activeElement!==$("search")){e.preventDefault();$("search").focus()}
  if(e.key==="Escape"&&historyStack.length)detail(historyStack.pop());
};
$("version").textContent=catalog.revision?"Ревизия "+catalog.revision:"Локальный каталог";
$("theme").onclick=()=>document.documentElement.classList.toggle("light");
$("all").onclick=()=>openSource("");selectButtons.set("",$("all"));
const folders=new Map();
for(const f of catalog.files){
  const parts=f.path.split("/");
  if(parts[0]==="PetitPlanet_Data")parts.shift();
  const leaf=parts.pop();
  let branch=$("tree"),path="";
  for(const segment of parts){
    path+="/"+segment;
    if(!folders.has(path)){
      const group=el(branch,"details");
      group.open=true;
      el(group,"summary",segment);
      folders.set(path,group);
    }
    branch=folders.get(path);
  }
  const b=btn(branch,leaf,()=>openSource(f.path));
  b.title=f.path;el(b,"small",f.error||fmt(f.objects));selectButtons.set(f.path,b);
}
if(catalog.integrity){
  $("audit").hidden=false;
  $("audit").onclick=()=>openSource("",true);selectButtons.set("audit",$("audit"));
}
openSource("");
if(innerWidth<=960)$("tree").parentNode.open=false;
if(items.some(r=>r.mesh)){
  $("type").value="Mesh";filter();
  const pick=matches.find(i=>items[i].name==="Sphere");
  if(pick!==undefined)detail(pick);
}

}
