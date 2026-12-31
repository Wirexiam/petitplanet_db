"use strict";
const $ = id => document.getElementById(id);
const fmt = n => n.toLocaleString("ru-RU");
const node = (tag, text, parent, cls="") => {
  const x = document.createElement(tag);
  x.textContent = text;
  if (cls) x.className = cls;
  parent.append(x);
  return x;
};
function button(parent, text, action) {
  const b = node("button", text, parent);
  b.onclick = action;
  return b;
}
const rows = key => DATA[key][2];
const cols = key => DATA[key][1];
const label = key => DATA[key][0];
const value = (key,row,col) => row[cols(key).indexOf(col)];
const id = (key,row) => value(key,row,"source")+"#"+value(key,row,"path_id");
const names = Object.fromEntries(rows("categories").map(([k,v])=>[k,v]));
const statuses = Object.fromEntries(rows("statuses"));
const groups = rows("categories").filter(r=>!r[2]);
const children = group => rows("categories").filter(r=>r[2]===group);
const meta = Object.fromEntries(rows("build"));
const byObject = {};
for (const key of ["objects","scripts","texts","textures","sprites","images","persona"])
  byObject[key]=new Map(rows(key).map(row=>[id(key,row),row]));
const tags = new Map(), links = new Map();
function add(map,k,item) {
  if (!map.has(k)) map.set(k,[]);
  map.get(k).push(item);
}
for (const [s,p,k,f,v] of rows("tags")) add(tags,s+"#"+p,[k,f,v]);
for (const [path,k,v] of rows("video_tags")) add(tags,path,[k,"name",v]);
const relations = {sprite:["Спрайт интерфейса","Изображение интерфейса"],component:["Компонент","В составе"],owner:["Владелец","Компонент"],script:["Скрипт","Экземпляр"],parent:["Родитель","Потомок"],texture:["Текстура","Спрайт"]};
for (const [s,p,k,t,q] of rows("edges")) {
  add(links,s+"#"+p,[relations[k][0],t+"#"+q]);
  add(links,t+"#"+q,[relations[k][1],s+"#"+p]);
}
const menus={home:"Обзор",catalog:"Системы",images:"Галерея",videos:"Видео",research:"Исследователь"};
const facets={transcriptions:"model",localization_audit:"category",localization_scripts:"namespace",package_languages:"folder",localized_lines:"locale",official_strings:"locale",machine_translations:"locale",subtitle_ocr:"locale",structures:"kind",ui_labels:"component",content_evidence:"kind",voice_readings:"agreement",sprite_flags:"word",audio_headers:"header",persona_mentions:"module",objects:"type",media:"kind",texts:"format",translations:"locale",textures:"source",images:"kind",files:"extension",scripts:"assembly",edges:"relation",videos:"tutorial",bindings:"source",startup:"assembly"};
const hints={
  transcriptions:"Два варианта распознавания каждой записи. Это машинный текст. Для выборки без повторов откройте «Совпадения распознавания».",
  text_layers:"В ASR каждая модель учитывается отдельно. Официальные строки считаются по коллекции, языку и ID.",
  official_strings:"Письменные данные из локальных игровых таблиц. Пустая выборка означает отсутствие подтверждённых строк.",
  localized_lines:"Связи по ключам. Если исходная строка отсутствует, текст остаётся пустым.",
  localization_audit:"Количество записей зависит от формата. Для закрытых контейнеров проверен только заголовок.",
  localization_scripts:"Совпадение имени класса даёт направление поиска. Прямые ссылки указаны отдельно.",
  package_languages:"ID языка действует внутри пакета. Внешние записи с меткой sfx могут находиться в языковой папке.",
  item_claims:"Числа из речи. В покрытие входят совпадения двух разных записей. Реальные параметры игры требуют проверки.",
  speech_lines:"Две локальные модели дали одинаковые слова. Пунктуация и написание имён могут отличаться от оригинала.",
  voice_readings:"Машинная расшифровка английской речи. 1 — совпадение по критериям отбора, 0 — нужна дополнительная проверка.",
  content_evidence:"Рабочие имена из аудио. Только self означает, что говорящий представился. Упоминание имени не определяет автора.",
  coverage:"Накопительные показатели. Реплики из озвучки считаются по уникальным текстам двух моделей. Технические строки исключены.",
  dialogue_lines:"Только явно размеченные таблицы реплик из TextAsset. У озвучки есть отдельный раздел.",
  ui_labels:"Надписи интерфейса и SDK. В игровые реплики не включены.",
  catalog:"Метки основаны на идентификаторах. Откройте запись, чтобы увидеть совпадения и источник.",
  videos:"Параметры из заголовков USM. Принадлежность к обучающим роликам определена по папке Tutorial.",
  images:"Локальные превью до 512 пикселей. В карточке доступны исходные размеры и ссылки Unity.",
  translations:"Служебные строки SDK и справочники кодов стран. В игровые реплики не включены.",
  dictionary:"Сопоставление ключей интерфейса SDK с русским словарём.",
  media:"Записи Wwise и блоки CRID. Количество блоков отличается от числа файлов.",
  changes:"Сравнение соседних ревизий по SHA-256. Для сравнения нужны две сборки.",
  scripts:"MonoScript описывает класс. Число ссылок учитывает прямые привязки MonoBehaviour.",
  notes:"Здесь собраны гипотезы и открытые вопросы для проверки в игре."
};
const origins={packages:"StreamingAssets/res_package_catalog.json",versions:"StreamingAssets/res_versions.json",dictionary:"Словари SDK · sdk_ui",changes:"fingerprints",releases:"config.ini + res_revision.json",categories:"ppdb/domain.py",statuses:"ppdb/domain.py"};
const scopeKey = (key,row) => key==="videos" ? row[2] : id(key,row);
function source(key,row) {
  if (origins[key]) return origins[key];
  return value(key,row,"path_id")!==undefined ? id(key,row) :
    value(key,row,"source") || value(key,row,"path") || origins[key] || label(key);
}
function status(key,row) {
  if (mode==="catalog" && ["videos","scripts"].includes(key))
    return tags.get(scopeKey(key,row))?.[0][0]==="other" ? "fact":"mention";
  return value(key,row,"status") || "fact";
}
function options(el,first,pairs) {
  el.replaceChildren(new Option(first,""));
  for (const [k,v] of pairs) el.add(new Option(v,k));
}
let mode="home", results=[], page=0, timer;
const limit=30, stack=[];
const categories = (key,row) => tags.get(scopeKey(key,row)) || [];
function setTheme(dark) {
  document.documentElement.dataset.theme=dark?"dark":"light";
  $("theme").textContent=dark?"☀":"☾";
  try {localStorage.setItem("pp.theme",dark?"dark":"light")} catch {}
}
let theme;
try {theme=localStorage.getItem("pp.theme")} catch {}
setTheme(theme?theme==="dark":matchMedia("(prefers-color-scheme: dark)").matches);
$("theme").onclick=()=>setTheme(document.documentElement.dataset.theme!=="dark");
$("absent").hidden=true;
$("version").textContent="Windows  /  "+meta.version+"  ·  Ревизия "+meta.revision;
for (const [key,title] of Object.entries(menus)) button($("tabs"),title,()=>openSection(key)).id="tab-"+key;
options($("status"),"Любая достоверность",Object.entries(statuses));
options($("group"),"Все категории",groups);
for (const [k,v] of [["files","Файлы клиента"],["objects","Объекты Unity"],["scripts","Описания скриптов"],["edges","Связи объектов"]]) {
  const b=button($("metrics"),"",()=>openSection("research",k));
  node("strong",fmt(rows(k).length),b);
  node("small",v,b);
}
for (const row of rows("persona").slice().sort((a,b)=>a[0].localeCompare(b[0]))) {
  const b=button($("modules"),"",()=>detail("persona",row));
  node("span",row[0].slice(0,1),b);
  node("strong",row[0],b);
}
for (const [key,title] of groups) {
  const sub=children(key), keys=new Set(sub.map(r=>r[0]));
  let n=0;
  for (const list of tags.values()) if (list.some(r=>keys.has(r[0]))) n++;
  const b=button($("categories"),"",()=>openSection("catalog","",key));
  node("span",fmt(n),node("strong",title,b));
  node("small",sub.map(r=>r[1]).join(" · "),b);
}
function openSection(next,section="",group="",keep=false) {
  clearTimeout(timer);
  mode=next;
  if (!keep) {$("q").value="";$("status").value=""}
  $("home").hidden=mode!=="home";
  $("results").hidden=!$("home").hidden;
  for (const b of $("tabs").children) b.classList.toggle("on",b.id==="tab-"+mode);
  $("q").placeholder=mode==="home"||mode==="search"?"Поиск по всей базе":"Поиск в разделе";
  if (mode==="home") {window.scrollTo(0,0);return}
  $("title").textContent=menus[mode]||"Глобальный поиск";
  $("group").hidden=mode!=="catalog";
  $("group").value=group;
  setSub();
  const data=mode==="catalog"?["scripts","videos"]:Object.keys(DATA);
  options($("section"),"Все наборы",data.map(k=>[k,label(k)+" · "+fmt(rows(k).length)]));
  $("section").hidden=["images","videos"].includes(mode);
  $("section").value=section||($("section").hidden?mode:mode==="research"?"scripts":"");
  setFacet();
  run();
  if (!keep) window.scrollTo(0,0);
}
function setSub() {
  const g=$("group").value;
  $("sub").hidden=!g;
  options($("sub"),"Все подкатегории",children(g));
}
function setFacet() {
  const key=$("section").value,field=facets[key];
  $("facet").hidden=!field;
  if (!field) {options($("facet"),"",[]);return}
  const items=[...new Set(rows(key).map(r=>value(key,r,field)))].sort();
  options($("facet"),field==="tutorial"?"Все ролики":"Все значения · "+field,items.map(x=>[x,field==="tutorial"?(x?"Обучающие":"Остальные"):x]));
}
function run() {
  const section=$("section").value, group=$("group").value, sub=$("sub").value;
  const keys=section?[section]:mode==="catalog"?["scripts","videos"]:Object.keys(DATA);
  const scope=new Set(sub?[sub]:children(group).map(r=>r[0]));
  const q=$("q").value.toLowerCase().trim(), filter=$("status").value, facet=$("facet").value;
  const words=q.split(/\s+/).filter(Boolean);
  results=[];page=0;
  for (const key of keys) {
    for (const row of rows(key)) {
      if (filter && status(key,row)!==filter) continue;
      if (facet && String(value(key,row,facets[key]))!==facet) continue;
      if (group && !categories(key,row).some(([k])=>scope.has(k))) continue;
      if (q) {
        const extra=["scripts","videos"].includes(key)?categories(key,row).map(r=>names[r[0]]).join(" "):"";
        const text=(row.join(" ")+" "+extra+" "+label(key)).toLowerCase();
        if (!words.every(w=>text.includes(w))) continue;
      }
      results.push([key,row]);
    }
  }
  $("hint").textContent=hints[mode]||hints[section]||"Выберите запись для просмотра полей и источников.";
  show();
}
function picture(parent,row) {
  const img=node("img","",parent);
  img.alt=row[0];img.loading="lazy";img.src=row[2];
}
function show() {
  const list=$("list"), start=page*limit, gallery=$("section").value==="images";
  list.replaceChildren();list.className=gallery?"gallery":"";
  for (const [key,row] of results.slice(start,start+limit)) {
    const b=button(list,"",()=>detail(key,row));
    if (gallery) picture(b,row);
    else b.className="row";
    const title=key==="tags"?names[row[2]]:key==="edges"?relations[row[2]][0]:row[0];
    node("strong",String(title||"—").slice(0,140),b);
    if (gallery) {node("small",row[1]+" · "+row[3]+" × "+row[4],b);continue}
    const subtitle=mode==="catalog"?categories(key,row).map(r=>names[r[0]]).join(" · "):
      !$("section").value?label(key):key==="media"?row[1]:key==="notes"?row[1]:key==="tags"?row[4]:row[1];
    node("small",String(subtitle??"—").slice(0,140),b);
    node("small",source(key,row),b);
    const st=status(key,row);
    node("span",statuses[st],b,"badge "+st);
  }
  if (!results.length) node("p","Нет совпадений",list,"empty");
  $("prev").disabled=!page;$("next").disabled=start+limit>=results.length;
  $("json").disabled=$("csv").disabled=!results.length;
  $("count").textContent=(results.length?fmt(start+1):0)+"–"+fmt(Math.min(start+limit,results.length))+" / "+fmt(results.length);
}
function detail(key,row,remember=true) {
  const dialog=$("detail"),card=$("card");
  if (!dialog.open) stack.length=0;
  card.querySelector("audio")?.pause();
  if (remember) stack.push([key,row]);
  $("back").hidden=stack.length<2;
  card.replaceChildren();
  const uid=scopeKey(key,row), obj=byObject.objects.get(uid);
  const st=status(key,row);
  node("div",label(key),card,"eyebrow");
  node("h2",key==="tags"?names[row[2]]:row[0],card).id="caption";
  node("span",statuses[st],card,"badge "+st);
  node("p","Источник · "+source(key,row),card,"muted");
  const img=byObject.images.get(uid);
  if (img) picture(card,img);
  if (["scripts","persona","videos","tags","video_tags"].includes(key))
    node("p","Названия и метки не устанавливают правила, награды или доступность механики.",card,"muted");
  const items=tags.get(uid);
  if (items) {
    node("h3","Как определены темы",card);
    for (const [k,f,v] of items) node("div",names[k]+" · "+f+" → "+(v||"—"),card);
  }
  const related=node("div","",card,"links");
  for (const k of Object.keys(byObject)) {
    const r=byObject[k].get(uid);
    if (r && k!==key) button(related,label(k)+" · "+r[0],()=>detail(k,r));
  }
  for (const r of rows("notes")) if (id("notes",r)===uid && row!==r) button(related,r[1],()=>detail("notes",r));
  if (byObject.persona.has(uid)) {
    const module=byObject.persona.get(uid)[0];
    node("h3","Похожие идентификаторы",card);
    node("p","Совпадение имени не доказывает прямую связь. Для Gem связь с Gemstone остаётся гипотезой.",card,"muted");
    const mentions=node("div","",card,"links");
    for (const r of rows("persona_mentions").filter(r=>r[0]===module))
      button(mentions,r[1],()=>detail("persona_mentions",r));
  }
  if (key==="persona_mentions") {
    const module=rows("persona").find(r=>r[0]===row[0]);
    if(module)button(related,module[0],()=>detail("persona",module));
  }
  if (key==="media"||key==="audio_headers") {
    const other=key==="media"?"audio_headers":"media";
    const match=rows(other).find(r=>r.slice(0,5).every((v,i)=>v===row[i]));
    if(match)button(related,label(other),()=>detail(other,match));
  }
  if (["voice_readings","speech_lines","content_evidence","item_claims","transcriptions","machine_translations"].includes(key)) {
    const path=value(key,row,"path"),offset=value(key,row,"offset");
    const reviewed=rows("content_evidence").some(r=>r[4]===path && r[5]===offset);
    const recording=rows("voice_readings").find(r=>r[6]===path && r[8]===offset);
    if (reviewed && recording && meta.listening_samples==="1") {
      const player=node("audio","",card);
      player.controls=true;
      player.preload="none";
      player.src="generated/speech/"+recording[10]+".wav";
    }
    for (const k of ["voice_readings","content_evidence","item_claims","media"]) {
      if(k===key) continue;
      for(const r of rows(k)) if(value(k,r,"path")===path && value(k,r,"offset")===offset)
        button(related,label(k)+" · "+(value(k,r,"id")||r[0]),()=>detail(k,r));
    }
  }
  if (key==="resource_refs") {
    const ref=byObject.objects.get(row[2]+"#"+row[3]);
    if(ref)button(related,"Зависимость · "+ref[0],()=>detail("objects",ref));
  }
  if(obj) for (const k of ["resource_paths","ui_labels","sprite_flags","structures"])
    for(const r of rows(k)) if (id(k,r)===uid && row!==r) button(related,label(k)+" · "+String(r[0]).slice(0,55),()=>detail(k,r));
  const file=rows("files").find(r=>r[2]===uid || r[2]==="PetitPlanet_Data/"+value(key,row,"source") || r[2]===value(key,row,"path"));
  if (file && key!=="files")button(related,"Файл · "+file[0],()=>detail("files",file));
  if (key==="files"||key==="video_tags"||key==="media") {
    const v=rows("videos").find(r=>r[2]===value(key,row,"path"));
    if(v)button(related,v[0],()=>detail("videos",v));
  }
  if (key==="dictionary") for(const r of rows("translations").filter(r=>r[0]===row[0]&&r[5]==="sdk_ui"))
    button(related,r[1],()=>detail("translations",r));
  if (key==="scripts") {
    const asm=rows("assemblies").find(r=>r[0].replace(/\.dll$/i,"")===row[4].replace(/\.dll$/i,""));
    if(asm)button(related,asm[0],()=>detail("assemblies",asm));
  }
  if (obj && links.has(uid)) {
    node("h3","Связанные объекты",card);
    const box=node("div","",card,"links");
    const seen=new Set();
    for (const [kind,target] of links.get(uid)) {
      if(seen.has(target)) continue;
      seen.add(target);
      const k=byObject.scripts.has(target)?"scripts":"objects";
      const r=byObject[k].get(target);
      button(box,kind+" · "+r[0]+" #"+value(k,r,"path_id"),()=>detail(k,r));
    }
  }
  node("h3","Исходные поля",card);
  const dl=node("dl","",card);
  cols(key).forEach((col,i)=>{node("dt",col,dl);node("dd",row[i]??"—",dl)});
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
function download(format) {
  const records=results.map(([key,row])=>({section:key,evidence:status(key,row),origin:source(key,row),
    ...Object.fromEntries(cols(key).map((c,i)=>[c,row[i]]))}));
  let text;
  if (format==="json") text=JSON.stringify(records,null,2);
  else {
    const fields=[...new Set(records.flatMap(Object.keys))];
    const cell=x=>'"'+String(x??"").replace(/^(\s*[=+@-])/,"'$1").replaceAll('"','""')+'"';
    text="\ufeff"+fields.join(";")+"\r\n"+records.map(r=>fields.map(k=>cell(r[k])).join(";")).join("\r\n");
  }
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([text],{type:format==="csv"?"text/csv;charset=utf-8":"application/json"}));
  a.download=($("section").value||"results")+"."+format;
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
$("theme").setAttribute("aria-label","Сменить тему");
$("back").onclick=()=>{stack.pop();detail(...stack.at(-1),false)};
$("detail").onclose=()=>$("card").querySelector("audio")?.pause();
$("close").onclick=()=>$("detail").close();
$("prev").onclick=()=>{page--;show();window.scrollTo(0,0)};
$("next").onclick=()=>{page++;show();window.scrollTo(0,0)};
$("section").onchange=()=>{setFacet();run()};
$("group").onchange=()=>{setSub();run()};
$("sub").onchange=$("facet").onchange=run;
$("status").onchange=()=>mode==="home"?openSection("search","","",true):run();
$("brand").onclick=()=>openSection("home");
$("questions").onclick=()=>openSection("research","notes");
$("tutorial").onclick=()=>{openSection("videos");$("facet").value="1";run()};
$("reset").onclick=()=>openSection(mode);
$("json").onclick=()=>download("json");
$("csv").onclick=()=>download("csv");
$("q").oninput=()=>{
  clearTimeout(timer);
  timer=setTimeout(()=>mode==="home"?openSection("search","","",true):run(),170);
};
document.onkeydown=e=>{
  if(e.key==="/" && document.activeElement!==$("q") && !$("detail").open){
    e.preventDefault();$("q").focus();
  }
};
openSection("home");
