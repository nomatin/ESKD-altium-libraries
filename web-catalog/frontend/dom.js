import {repoPath,safeExternal} from './core.js';
const SV="http://www.w3.org/2000/svg";
export function el(tag,props={},...children) {
 const node=document.createElement(tag);for(const [k,v] of Object.entries(props)){if(v==null||v===false)continue;if(k==="class")node.className=v;else if(k.startsWith("on")&&typeof v==="function")node.addEventListener(k.slice(2),v);else if(k==="text")node.textContent=v;else if(k in node&&!k.startsWith("aria")&&!k.includes("-")){try{node[k]=v}catch{node.setAttribute(k,v)}}else node.setAttribute(k,v===true?"":String(v));}
 for(const c of children.flat(Infinity))if(c!=null&&c!==false&&c!=="")node.append(c instanceof Node?c:String(c));return node;
}
export function localAsset(raw){const p=repoPath(raw);return p?new URL(p,new URL(".",document.baseURI)).href:"";}
// Mutable, reference-addressed media may be cached by Pages/CDNs. Scope each URL
// to the successfully validated manifest that refers to it; STEP/shards are immutable.
const mediaVersions=new Map();
export function setMediaVersion(kind,sourceCommit,assetVersion){
 if(!['graphics','models'].includes(kind))throw new Error('Unsupported media namespace');
 if(!/^[a-f0-9]{40,64}$/i.test(sourceCommit||''))return;
 const digest=/^[a-f0-9]{64}$/i.test(assetVersion||'')?assetVersion.toLowerCase():'';
 mediaVersions.set(kind,sourceCommit.toLowerCase()+(digest?'.'+digest:''));
}
export function versionedAsset(raw,boardHash){
 const url=localAsset(raw);if(!url)return '';
 const match=/^assets\/(symbols|footprints|previews|boards)\//.exec(raw);if(!match)return url;
 const ns=match[1]==='symbols'||match[1]==='footprints'?'graphics':'models';
 const sha=match[1]==='boards'&&/^[a-f0-9]{64}$/i.test(boardHash||'')?boardHash.toLowerCase():'';
 const version=sha||mediaVersions.get(ns);
 if(!version)return url;
 const u=new URL(url);u.searchParams.set('v',version);return u.href;
}
// Generated STEP assets may sit beside the Pages site. Only accept the exact digest-named
// payload referenced by this record; never generically enable parent-directory traversal.
export function modelHref(model){const direct=model?.source?.kind==='repository-step'?safeExternal(model.url):'';if(direct)return direct;const raw=String(model?.localUrl||''),sha=String(model?.sha256||'');if(!/^[a-f0-9]{64}$/.test(sha)||!raw)return '';const expected=sha+'.step.gz';
 if(raw==='../catalog-assets/'+expected)return new URL(raw,document.baseURI).href;
 if(raw==='assets/models/'+expected)return localAsset(raw);
 const absolute=safeExternal(raw);if(!absolute)return '';const u=new URL(absolute);return u.protocol==='https:'&&u.pathname.split('/').pop()===expected&&!u.search&&!u.hash?u.href:'';
}
export function external(text,href,className="text-link"){const u=safeExternal(href);return u?el("a",{class:className,href:u,target:"_blank",rel:"noopener noreferrer"},text,icon("external",13)):null}
export function assetImg(raw,alt,props={}){const url=versionedAsset(raw);if(!url)return el("span",{class:"unavailable"},"Нет изображения");
 return el("img",{src:url,alt,loading:"lazy",decoding:"async",...props,onerror:e=>{e.currentTarget.replaceWith(el("span",{class:"unavailable"},"Изображение недоступно"))}});
}
export function opt(value,label,selected=false){return el("option",{value,selected},label)}
export function textButton(label,action,classes="btn"){return el("button",{type:"button",class:classes,onclick:action},label)}
export function state(title,desc,action){return el("div",{class:"state"},el("strong",{},title),desc?el("p",{},desc):null,action)}
const paths={
 grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",list:"M3 5h18 M3 12h18 M3 19h18",stack:"m3 8 9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5",folder:"M3 6h6l2 2h10v11H3z",series:"M4 5h10v12H4z M14 8h4v11H8 M18 11h3v11H11",
 link:"M10 13.5a4 4 0 0 0 5.7 0l3.3-3.3a4 4 0 0 0-5.7-5.7l-2 2 M14 10.5a4 4 0 0 0-5.7 0L5 13.8a4 4 0 0 0 5.7 5.7l2-2",external:"M14 4h6v6 M20 4l-9 9 M10 6H5v13h13v-5",arrow:"M5 12h14 m-6-6 6 6-6 6",left:"M15 5l-7 7 7 7",right:"m9 5 7 7-7 7",down:"m6 9 6 6 6-6",fork:"M6 17V6 M6 13h7c3 0 4-2 4-5 M4 4h4v4H4z M15 4h4v4h-4z M4 16h4v4H4z",
 filter:"M3 7h8m4 0h6M3 17h3m4 0h11 M11 4v6m-5 4v6",fit:"M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6",plus:"M12 5v14 M5 12h14",minus:"M5 12h14",cube:"m3 7 9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10",symbol:"M2 12h5m10 0h5 M7 7h10v10H7z",board:"M5 5h14v14H5z M2 8h3m-3 4h3m-3 4h3m14-8h3m-3 4h3m-3 4h3",file:"M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8m-8 4h6",eye:"M2 12q10-14 20 0-10 14-20 0z M12 10a2 2 0 1 1 0 4 2 2 0 0 1 0-4z",dots:"M5 12h1m5 0h1m5 0h1",close:"M6 6l12 12 M18 6 6 18",reset:"M4 9a9 9 0 1 1-.2 6 M4 3v6h6",search:"M16 16l5 5 M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0z",menu:"M3 6h18 M3 12h18 M3 18h18",expand:"M14 3h7v7m0-7-8 8 M10 21H3v-7m0 7 8-8",check:"m4 12 5 6L20 6",tag:"M3 3h9l9 9-9 9-9-9z M7 7h1",
 };
export function icon(name,size=18){const svg=document.createElementNS(SV,"svg"),p=document.createElementNS(SV,"path");for(const [k,v] of Object.entries({viewBox:"0 0 24 24",width:size,height:size,fill:"none",stroke:"currentColor","stroke-width":1.65,"stroke-linecap":"round","stroke-linejoin":"round","aria-hidden":"true",class:"icon"}))svg.setAttribute(k,v);p.setAttribute("d",paths[name]||paths.dots);svg.append(p);return svg}
export function iconButton(name,label,onclick){return el("button",{type:"button",class:"icon-btn","aria-label":label,title:label,onclick},icon(name));}
export const fact=(label,value)=>el("div",{class:"fact"},el("dt",{},label),el("dd",{},value||"Не указано"));
export const code=text=>el("span",{class:"mono"},text);
export const localeValue=v=>v==null?"":(typeof v==="object"?Array.isArray(v)?v.join(", "):JSON.stringify(v):String(v));
export function notice(text){const n=document.getElementById("announce");n.textContent="";setTimeout(()=>{n.textContent=text},20)}

