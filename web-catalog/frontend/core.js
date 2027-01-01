/** Pure catalog and routing operations. No locale-dependent IDs or hidden rows. */
const collator=new Intl.Collator("ru",{numeric:true,sensitivity:"base"});
export const cmp=(a,b)=>collator.compare(String(a??""),String(b??""));
export const nfmt=n=>new Intl.NumberFormat("ru-RU").format(n);
export const norm=s=>String(s??"").normalize("NFKC").toLocaleLowerCase("ru").replace(/ё/g,"е").replace(/[µμ]/g,"u").replace(/(\d)\s*[×хx]\s*(?=\d)/gu,"$1x").replace(/[−–—]/g,"-").trim();
export const titleOf=e=>e.mpn||e.value||e.id;
export function parse(hash="") {
 const [raw,qs=""]=String(hash).replace(/^#\/?/,"").split("?",2);
 let [kind="all",id=""]=raw.split("/");if(!kind)kind="all";if(kind==="section")kind="category";
 try{id=decodeURIComponent(id)}catch{id=""}
 return {kind,id,params:new URLSearchParams(qs)};
}
export function link(kind="all",id="",params={}) {
 const q=params instanceof URLSearchParams?params:new URLSearchParams(Object.entries(params).filter(([,v])=>v!==""&&v!=null));
 return "#/"+encodeURIComponent(kind)+(id?"/"+encodeURIComponent(id):"")+(q.size?"?"+q:"");
}
export function paramLink(r,changes) {
 let p=new URLSearchParams(r.params);for(const [k,v] of Object.entries(changes))if(v==null||v===""||v===false)p.delete(k);else p.set(k,v);
 return link(r.kind,r.id,p);
}
// Distinguish the requested nominal value from numbers in voltage/tolerance/part IDs.
// Prefix case matters for resistances: 1 mΩ is not 1 MΩ. Unitless part numbers stay text.
function factor(prefix="") {
 if(prefix==="M"||prefix==="М")return 1e6;
 const k=prefix.toLowerCase();return ({"":1,p:1e-12,"п":1e-12,n:1e-9,"н":1e-9,u:1e-6,"µ":1e-6,"μ":1e-6,"мк":1e-6,m:1e-3,"м":1e-3,k:1e3,"к":1e3,meg:1e6,"мег":1e6,g:1e9,"г":1e9})[k];
}
function keyQty(type,value){return Number.isFinite(value)&&value>=0?type+":"+Number(value.toPrecision(10)):null;}
function resValue(raw){const s=String(raw??"").trim().replace(",",".");
 let m=s.match(/^(\d+(?:\.\d+)?)\s*(meg|[RrKkMmкКмМ])?$/u);
 if(m){const v=m[2]||"";return Number(m[1])*(/^[rR]$/.test(v)?1:factor(v))}
 m=s.match(/^(\d+)([rRkKкКmMмМ])(\d+)$/u);return m?Number(m[1]+"."+m[3])*(/^[rR]$/.test(m[2])?1:factor(m[2])):null;
}
export function queryParts(q){const quantities=[];let text=String(q??"").normalize('NFC');
 // A common engineering shorthand joins nominal and package: 4k7/0603. Keep all other part-number slashes intact.
 text=text.replace(/^(\d+(?:[.,]\d+)?(?:meg|[rRkKкКmMµunp])\d*|\d+(?:[.,]\d+)?\s*(?:мк|meg|[pnumkMµμпнмкгg])?\s*(?:ohms?|Ω|ом|f|ф|h|гн|hz|гц))\s*\/\s*(\d{4})$/iu,'$1 $2');
 text=text.replace(/(^|\s)(\d{1,3})\s*[xх×]\s*(\d{1,3})(?=$|\s)/giu,(a,sp,row,pins)=>{quantities.push('D:'+Number(row)+'x'+Number(pins));return sp});
 const rx=/(^|\s)(\d+(?:[.,]\d+)?)\s*(мк|meg|мег|[pnumkMµμпнмкгg])?\s*(ohms?|Ω|ом|f|ф|h|гн|hz|гц)(?=$|\s)/giu;
 text=text.replace(rx,(whole,space,val,prefix,unit)=>{const u=unit.toLowerCase();const t=/ohm|[ω]|ом/.test(u)?'R':/^[fф]$/.test(u)?'C':/^(h|гн)$/.test(u)?'L':'F';const v=keyQty(t,Number(val.replace(',','.'))*factor(prefix));if(!v)return whole;quantities.push(v);return space});
 text=text.replace(/(^|\s)(\d+(?:[.,]\d+)?)\s*([pnuµμ])(?=$|\s)/gu,(a,sp,num,pre)=>{quantities.push(keyQty('C',Number(num.replace(',','.'))*factor(pre)));return sp});
 // Common RKM notation as an isolated token; never split an MPN.
 text=text.replace(/(^|\s)(\d+(?:[.,]\d+)?(?:meg|[rRkKкКmM])\d*)(?=$|\s)/gu,(a,sp,num)=>{const v=resValue(num);if(v==null||!Number.isFinite(v))return a;quantities.push(keyQty('R',v));return sp});
 return {tokens:norm(text).split(/\s+/).filter(Boolean),quantities};
}
function sourceQuantities(e) {
 const result=new Set(),p=e.parameters??{};const add=(t,v)=>{if(v==null||v==='')return;const key=keyQty(t,Number(v));if(key)result.add(key)};
 if(e.categoryId==='resistors')add('R',resValue(e.value));
 if(e.categoryId==='connectors'){const m=String(e.value+' '+e.package).match(/(?:^|[^\d.])(\d{1,3})\s*[xх×]\s*(\d{1,3})(?![.\d])/iu);if(m)result.add('D:'+Number(m[1])+'x'+Number(m[2]));}
 if(e.categoryId!=='connectors'){for(const m of norm(e.package).matchAll(/(?:^|[^\d.])(\d{1,3})x(\d{1,3})(?![.\d])/g))result.add('D:'+Number(m[1])+'x'+Number(m[2]))}
 if(p.CapacitanceNominalF!=null)add('C',p.CapacitanceNominalF);
 if(p.InductanceuH!=null)add('L',Number(p.InductanceuH)*1e-6);
 if(p.FrequencyMHz!=null)add('F',Number(p.FrequencyMHz)*1e6);
 return result;
}
export function indexCatalog(c) {
 const entries=new Map(c.entries.map(e=>[e.id,e])), cards=new Map(c.cards.map(g=>[g.id,g])), cats=new Map(),series=new Map(),byCat=new Map(),bySeries=new Map(), searchable=new Map(),quantified=new Map();
 for(const cat of c.categories){cats.set(cat.id,cat);for(const s of cat.series)series.set(s.id,{...s,categoryId:cat.id})}
 for(const e of c.entries) {
  if(!byCat.has(e.categoryId))byCat.set(e.categoryId,[]);byCat.get(e.categoryId).push(e);
  if(!bySeries.has(e.seriesId))bySeries.set(e.seriesId,[]);bySeries.get(e.seriesId).push(e);
  quantified.set(e.id,sourceQuantities(e));searchable.set(e.id,norm([e.id,e.mpn,e.value,e.manufacturer,e.package,e.description,...(e.searchAliases||[]),e.source?.eskd?.ref,e.source?.iec?.ref,e.source?.footprint?.ref,series.get(e.seriesId)?.name,cats.get(e.categoryId)?.name,...Object.values(e.parameters??{})].filter(Boolean).join(" ")));
 }
 return {catalog:c,entries,cards,cats,series,byCat,bySeries,searchable,quantified};
}
export function listRows(x,r) {
 const group=x.cards.get(r.id);
 const scope=r.kind==="category"?(x.byCat.get(r.id)||[]):r.kind==="series"?(x.bySeries.get(r.id)||[]):r.kind==="geometry"?(group?.entryIds??[]).map(id=>x.entries.get(id)).filter(Boolean):x.catalog.entries;
 const query=norm(r.params.get("q")),{tokens,quantities}=queryParts(r.params.get("q"));
 const manufacturer=r.params.get("m")||"",pkg=r.params.get("p")||"";
 const sid=r.kind==="geometry"?r.params.get("sid"):"",cid=r.kind==="geometry"?r.params.get("cid"):"";
 const hits=scope.filter(e=>(!sid||e.seriesId===sid)&&(!cid||e.categoryId===cid)&&tokens.every(t=>x.searchable.get(e.id)?.includes(t))&&quantities.every(t=>x.quantified.get(e.id)?.has(t)));
 const makeOpts=[...new Set(hits.filter(e=>!pkg||e.package===pkg).map(e=>e.manufacturer).filter(Boolean))].sort(cmp);
 const pkgOpts=[...new Set(hits.filter(e=>!manufacturer||e.manufacturer===manufacturer).map(e=>e.package).filter(Boolean))].sort(cmp);
 const rows=hits.filter(e=>(!manufacturer||e.manufacturer===manufacturer)&&(!pkg||e.package===pkg));
 const scalar=(e)=>{const a=[...(x.quantified.get(e.id)||[])].find(v=>/^[RCLF]:/.test(v));return a?{type:a[0],value:Number(a.slice(2))}:e.parameters?.ContactCount!=null?{type:'P',value:Number(e.parameters.ContactCount)}:null};
 let sortType=null;if(scope.length&&r.kind!=='all'){const first=scalar(scope[0]);if(first&&scope.every(e=>scalar(e)?.type===first.type))sortType=first.type}
 const sort=r.params.get("sort");
 if((sort==='nominal'||sort==='nominal-desc')&&sortType)rows.sort((a,b)=>(scalar(a).value-scalar(b).value)*(sort==='nominal-desc'?-1:1)||cmp(a.id,b.id));
 else if(sort==="mpn")rows.sort((a,b)=>cmp(titleOf(a),titleOf(b))||cmp(a.id,b.id));
 else if(sort==="id")rows.sort((a,b)=>cmp(a.id,b.id));
 else if(tokens.length)rows.sort((a,b)=>rank(b,query)-rank(a,query)||cmp(a.mpn,b.mpn)||cmp(a.id,b.id));
 const matches=new Map();
 for(const e of rows){const g=matches.get(e.cardId);if(g)g.push(e);else matches.set(e.cardId,[e]);}
 let groups=[...matches].map(([id,items])=>({card:x.cards.get(id),items,rep:items.find(e=>e.id===x.cards.get(id)?.representativeId)||items[0]}));
 // An overview of the whole library, not 200 successive connector variants.
 // Within every category (and when sorting/searching) preserve source / selected order.
 if(r.kind==="all"&&!query&&!manufacturer&&!pkg&&!r.params.get("sort")){
  const pools=new Map([...x.cats.keys()].map(k=>[k,[]]));for(const g of groups)pools.get(g.rep.categoryId)?.push(g);
  groups=[];const max=Math.max(0,...[...pools.values()].map(v=>v.length));for(let i=0;i<max;i++)for(const p of pools.values())if(p[i])groups.push(p[i]);
 }
 return {rows,groups,makeOpts,pkgOpts,sortType};
}
function rank(e,q) {return norm(e.mpn)===q||norm(e.id)===q?10:norm(e.mpn).startsWith(q)||norm(e.id).startsWith(q)?5:norm(e.value)===q?4:0;}
export function pageOf(raw,n,size) {const pages=Math.max(1,Math.ceil(n/size)),p=Math.max(1,Math.min(pages,Number.parseInt(raw,10)||1));return {p,pages,start:(p-1)*size,end:Math.min(p*size,n)}}
export function repoPath(p){if(typeof p!=="string"||!p||/[\\\x00-\x1f]/.test(p)||/^(?:[a-z][a-z\d+.-]*:|\/|#|\?)/i.test(p)||p.split("/").some(v=>!v||v==="."||v===".."||/%2e|%2f|%5c/i.test(v)))return "";return p.split("/").map(encodeURIComponent).join("/");}
export function safeExternal(raw) {try{const u=new URL(String(raw));return /^https?:$/.test(u.protocol)&&!u.username&&!u.password?u.href:""}catch{return ""}}

