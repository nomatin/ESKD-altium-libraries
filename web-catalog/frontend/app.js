import {indexCatalog,listRows,parse,link,paramLink,cmp,nfmt,pageOf,titleOf,norm,safeExternal} from './core.js';
import {el,icon,iconButton,opt,assetImg,code,external,state,notice,localAsset,setMediaVersion} from './dom.js';
import {renderDetail} from './detail.js';
const $=s=>document.querySelector(s),view=$('#view'),q=$('#q'),menu=$('#mobile-nav');
const mediaState={graphics:'loading',models:'loading'};const mediaSubscriptions=new Set();
let x,graphics,models,revision,dispose=null,activeRoute,variantFilter=false,refreshToken=0,searchTimer;
const positions=new Map(),num=nfmt;
const crumbs=(pairs)=>el('nav',{class:'crumbs','aria-label':'Хлебные крошки'},pairs.map(([label,href],i)=>[i?icon('right',12):null,href?el('a',{href},label):el('span',{'aria-current':'page'},label)]));
const bLink=(name,url,cls='btn')=>el('a',{href:url,class:cls},name);
const groupWord=(n,w)=>nfmt(n)+' '+w[n%10===1&&n%100!==11?0:n%10>=2&&n%10<=4&&!(n%100>=12&&n%100<=14)?1:2];
const positionsText=n=>groupWord(n,['позиция','позиции','позиций']),seriesText=n=>groupWord(n,['серия','серии','серий']),geoText=n=>groupWord(n,['геометрия','геометрии','геометрий']);
const subsectionText=(label,n)=>el('span',{class:'section-label'},label,el('small',{},num(n)));
const navItem=(url,active,name,ic,count)=>el('a',{href:url,class:'nav-item'+(active?' active':''),'aria-current':active?'page':null},ic?icon(ic,17):null,el('span',{},name),count!=null?el('small',{},num(count)):null);
function buildNav(r){
 const activeCat=r.kind==='category'?r.id:r.kind==='series'?x.series.get(r.id)?.categoryId:r.kind==='component'?x.entries.get(r.id)?.categoryId:null;
 const nav=()=>{const n=el('div',{class:'side-body'},el('div',{class:'nav-title'},'Библиотека'),
 navItem(link('all'),r.kind==='all','Все компоненты','grid',x.entries.size),navItem(link('categories'),r.kind==='categories','Все разделы','folder',x.cats.size),navItem(link('series'),r.kind==='series'&&!r.id,'Все серии','stack',x.series.size),
 el('div',{class:'nav-divider'}),el('div',{class:'nav-title row'},el('span',{},'Разделы'),el('a',{class:'nav-index-link',href:link('categories'),title:'Обзор разделов','aria-label':'Обзор разделов'},icon('arrow',14))));
 for(const cat of x.cats.values()){n.append(navItem(link('category',cat.id),cat.id===activeCat,cat.name,null,cat.count));if(cat.id===activeCat&&cat.series.length){const tree=el('div',{class:'series-tree'});for(const s of cat.series)tree.append(navItem(link('series',s.id),r.kind==='series'&&r.id===s.id,s.name,null));n.append(tree)}}
 return n;};
 $('#desktop-nav').replaceChildren(nav());$('#mobile-nav-list').replaceChildren(nav());
}
function shareButton(r){return el('button',{type:'button',class:'text-action share',onclick:async(e)=>{const b=e.currentTarget;try{await navigator.clipboard.writeText(location.href);b.replaceChildren(icon('check',16),'Скопировано');notice('Ссылка скопирована')}catch{const d=el('dialog',{class:'copy-modal'},el('h2',{},'Ссылка на страницу'),el('input',{type:'text',value:location.href,readOnly:true,'aria-label':'Ссылка на страницу'}),el('button',{class:'btn',type:'button',onclick:()=>d.close()},'Закрыть'));document.body.append(d);d.showModal();d.querySelector('input').select();d.addEventListener('close',()=>d.remove(),{once:true})}}},icon('link',16),'Ссылка')}
const overviewRows=(r)=>r.kind==='categories'||(r.kind==='series'&&!r.id);
function overview(r){const isCat=r.kind==='categories';
 const items=isCat?[...x.cats.values()]:[...x.series.values()];const head=isCat?'Разделы библиотеки':'Серии компонентов';document.title=head+' · ESKD Altium';
 view.append(crumbs([['Библиотека',link('all')],[isCat?'Разделы':'Серии']]),el('div',{class:'page-title'},el('div',{},el('h1',{},head),el('p',{},isCat?num(x.cats.size)+' тематических разделов. Выберите раздел, чтобы увидеть его серии и компоненты.':num(x.series.size)+' серий, сгруппированных по разделам библиотеки.')),shareButton(r)));
 if(isCat){const grid=el('div',{class:'category-grid'});for(const c of items){const entries=x.byCat.get(c.id)||[];const first=entries[0],card=x.cards.get(first?.cardId),f=graphics?.footprints[card?.footprintId];grid.append(el('a',{class:'category-card',href:link('category',c.id)},el('div',{class:'category-art'},f?.svg?assetImg(f.preview||f.svg,''):icon('folder',36)),el('div',{},el('strong',{},c.name),el('span',{},[positionsText(entries.length),seriesText(c.series.length)].join(' · '))),icon('right',16)))}view.append(grid)}
 else{for(const c of x.cats.values()){const section=el('section',{class:'series-index-section'},el('h2',{},el('a',{href:link('category',c.id)},c.name),el('span',{class:'count-tag'},c.series.length))),rows=el('div',{class:'series-cards'});for(const s of c.series)rows.append(el('a',{class:'series-row',href:link('series',s.id)},icon('stack',17),el('span',{},el('strong',{},s.name),el('small',{},positionsText(s.count)+' · '+geoText(s.cardCount))),icon('right',15)));section.append(rows);view.append(section)}}
}
function thumb(thing,key,kind){const f=thing?.[key],src=f?.preview||f?.svg||f?.views?.[0]?.svg;return el('div',{class:'thumb-half '+kind,'data-asset':key,'data-kind':kind},el('span',{class:'thumb-label'},kind==='sch'?'УГО':'PCB'),src?assetImg(src,'') :el('span',{class:'unavailable'},mediaState.graphics==='loading'?'Загрузка…':graphics?'Нет изображения':'Графика недоступна'))}
function tile({card,items,rep},r){const g=el('article',{class:'part-card'}),url=link('component',rep.id);g.append(el('a',{class:'card-hit',href:url},
 el('div',{class:'card-drawings'},thumb(graphics?.symbols,card?.eskdSymbolId,'sch'),thumb(graphics?.footprints,card?.footprintId,'pcb')),
 el('div',{class:'card-info'},el('span',{class:'card-kicker'},x.cats.get(rep.categoryId)?.name||''),el('h2',{class:'part-title',title:titleOf(rep)},titleOf(rep)),el('div',{class:'card-sub'},[rep.manufacturer,rep.package].filter(Boolean).join(' · ')||'Корпус не указан'),
 el('div',{class:'card-id'},code(rep.id),rep.value&&rep.value!==titleOf(rep)?el('span',{title:rep.value},rep.value):null))));
 const multi=items.length>1,all=card?.entryIds?.length??items.length;
 if(multi||all>1){let filter={};if(r.kind==='series')filter.sid=r.id;else if(r.kind==='category')filter.cid=r.id;for(const k of ['m','p','q'])if(r.params.get(k))filter[k]=r.params.get(k);
 g.append(el('a',{class:'variant-link',href:link('geometry',card.id,filter),title:'Позиции с одинаковыми УГО и посадочным местом'},icon('stack',14),positionsText(items.length)+(items.length===all?' с этой геометрией':' в выборке'),icon('right',13)))}
 else g.append(el('div',{class:'single-geometry'},icon('stack',14),'Отдельная геометрия'));
 return g;
}
function table(rows,scope=rows){const cats=new Set(scope.map(e=>e.categoryId));const family=cats.size===1?[...cats][0]:null;
 const extra=family==='resistors'?[['Tolerance','Допуск'],['Power','Мощность']]:family==='capacitors'?[['Tolerance','Допуск'],['Voltage','Напряжение']]:family==='inductors'?[['RatedCurrentA','Ток, А'],['Tolerance','Допуск']]:family==='connectors'?[['ContactCount','Контакты']]:[];
 const all=extra.filter(([k])=>scope.some(e=>e.parameters?.[k]!=null));const cols=['Компонент / ID','Номинал','Корпус',...all.map(([,n])=>n),'Производитель'];
 const t=el('table',{class:'parts-table'},el('caption',{class:'sr'},'Позиции библиотеки'),el('thead',{},el('tr',{},cols.map(h=>el('th',{scope:'col'},h))))), b=el('tbody');for(const e of rows)b.append(el('tr',{},el('td',{},el('a',{href:link('component',e.id)},el('strong',{class:'mono'},titleOf(e)),el('small',{},code(e.id),e.manufacturer?el('span',{class:'mobile-maker'},' · '+e.manufacturer):null))),el('td',{'data-label':'Номинал'},e.value||'—'),el('td',{'data-label':'Корпус'},e.package||'—'),all.map(([k,label])=>el('td',{'data-label':label},e.parameters?.[k]??'—')),el('td',{'data-label':'Производитель'},e.manufacturer||'—')));t.append(b);return el('div',{class:'table-wrap'},t)}
function pagination({p,pages,start,end},total,r){if(!total)return null;const a=el('nav',{class:'pager','aria-label':'Страницы результатов'},el('span',{},num(start+1)+'–'+num(end)+' из '+num(total)));if(pages===1)return a;const controls=el('div',{class:'pager-controls'}),pagesToShow=[...new Set([1,p-1,p,p+1,pages].filter(x=>x>=1&&x<=pages))].sort((a,b)=>a-b);
 function pl(i,label){return el('a',{href:paramLink(r,{page:i===1?null:i}),class:'page-num'+(i===p?' current':''),'aria-current':i===p?'page':null,'aria-label':'Страница '+i},label)}
 if(p>1)controls.append(pl(p-1,icon('left',16)));for(const [i,n] of pagesToShow.entries()){if(i&&n-pagesToShow[i-1]>1)controls.append(el('span',{class:'page-gap'},'…'));controls.append(pl(n,num(n)))}if(p<pages)controls.append(pl(p+1,icon('right',16)));a.append(controls);return a;
}
function filterSelect(name,key,options,r,allLabel){const sel=el('select',{'aria-label':name,onchange:e=>navigate(paramLink(r,{[key]:e.target.value,page:null}))},opt('',allLabel));const v=r.params.get(key);if(v&&!options.includes(v))options=[v,...options];for(const k of options)sel.append(opt(k,k,k===v));return el('label',{class:'filter-select'},el('span',{},name),sel)}
function listing(r){const cat=x.cats.get(r.id),ser=x.series.get(r.id),geom=x.cards.get(r.id);
 if(r.kind==='category'&&!cat||r.kind==='series'&&!ser||r.kind==='geometry'&&!geom)return missing();
 const currentCat=cat||x.cats.get(ser?.categoryId),qval=r.params.get('q');
 const label=r.kind==='category'?cat.name:r.kind==='series'?ser.name:r.kind==='geometry'?'Варианты компонента':qval?'Результаты поиска':'Каталог компонентов';
 const trail=[['Библиотека',link('all')]];if(r.kind==='series'&&currentCat)trail.push([currentCat.name,link('category',currentCat.id)]);trail.push([r.kind==='all'&&!qval?'Все компоненты':label]);
 const data=listRows(x,r);const asTable=r.kind==='geometry'||r.params.get('view')==='table'||(r.kind==='series'&&r.params.get('view')!=='geometry');
 const queryCount=positionsText(data.rows.length)+' · '+geoText(data.groups.length);
 const summary=r.kind==='geometry'?'Общие УГО ЕСКД, УГО IEC и посадочное место. Номиналы и параметры показаны для каждой позиции.':r.kind==='series'?currentCat?.name:r.kind==='category'?seriesText(cat.series.length)+' в разделе':qval?'По запросу «'+qval+'»':'УГО, посадочные места и 3D-модели из библиотеки Altium.';
 document.title=label+' · ESKD Altium';
 view.append(crumbs(trail),el('div',{class:'page-title'},el('div',{},el('h1',{},label),el('p',{},summary)),shareButton(r)));
 if(cat&&cat.series.length){const chips=el('details',{class:'group-list',open:cat.series.length<=3},el('summary',{},icon('stack',16),'Серии раздела',el('span',{class:'count-tag'},cat.series.length)));chips.append(el('div',{class:'series-chips'},cat.series.map(s=>el('a',{href:link('series',s.id)},s.name,el('small',{},num(s.count))))));view.append(chips)}
 const showMore=Boolean(r.params.get('m')||r.params.get('p')||r.params.get('sort'))||variantFilter;
 const selectGroup=el('details',{class:'filters',open:showMore,ontoggle:e=>{if(e.currentTarget.isConnected)variantFilter=e.currentTarget.open}},el('summary',{},icon('filter',16),'Фильтры',r.params.get('m')||r.params.get('p')?el('span',{class:'filter-dot'},[r.params.get('m'),r.params.get('p')].filter(Boolean).length):null));selectGroup.append(el('div',{class:'filters-body'},filterSelect('Производитель','m',data.makeOpts,r,'Все производители'),filterSelect('Корпус','p',data.pkgOpts,r,'Все корпуса'),el('label',{class:'filter-select'},el('span',{},'Сортировка'),el('select',{'aria-label':'Сортировка',onchange:e=>navigate(paramLink(r,{sort:e.target.value,page:null}))},opt('','Порядок библиотеки',!r.params.get('sort')),opt('mpn','По MPN',r.params.get('sort')==='mpn'),opt('id','По ID',r.params.get('sort')==='id'),data.sortType?opt('nominal',data.sortType==='P'?'Число контактов ↑':'По номиналу ↑',r.params.get('sort')==='nominal'):null,data.sortType?opt('nominal-desc',data.sortType==='P'?'Число контактов ↓':'По номиналу ↓',r.params.get('sort')==='nominal-desc'):null)),bLink('Сбросить',paramLink(r,{m:null,p:null,sort:null,page:null}),'text-action')));
 const actions=el('div',{class:'listing-toolbar'},el('div',{class:'result-count','aria-live':'polite'},queryCount));if(r.kind!=='geometry'){const switcher=el('div',{class:'segments',role:'group','aria-label':'Представление каталога'},el('a',{href:paramLink(r,{view:r.kind==='series'?'geometry':null,page:null}),class:!asTable?'selected':'','aria-current':!asTable?'true':null,title:'Карточка для каждой уникальной геометрии'},icon('grid',15),'Геометрии'),el('a',{href:paramLink(r,{view:r.kind==='series'?null:'table',page:null}),class:asTable?'selected':'','aria-current':asTable?'true':null,title:'Все позиции по отдельности'},icon('list',15),'Все позиции'));actions.append(switcher)}
 view.append(actions,selectGroup);
 if(qval||r.params.get('m')||r.params.get('p')||r.params.get('sid')||r.params.get('cid')){const chips=el('div',{class:'active-filters'});for(const k of ['q','m','p','sid','cid']){const v=r.params.get(k);if(v)chips.append(el('a',{href:paramLink(r,{[k]:null,page:null}),title:'Убрать фильтр'},k==='sid'?x.series.get(v)?.name||v:k==='cid'?x.cats.get(v)?.name||v:v,icon('close',12)))}view.append(chips)}
 const items=asTable?data.rows:data.groups,page=pageOf(r.params.get('page'),items.length,asTable?35:18),visible=items.slice(page.start,page.end);
 if(!visible.length){view.append(state('Ничего не найдено','Попробуйте часть маркировки или снимите фильтры.',bLink('Сбросить фильтры',link(r.kind,r.id))));notice('Совпадений нет');return;}
 view.append(asTable?table(visible,data.rows):el('div',{class:'part-grid'},visible.map(g=>tile(g,r))),pagination(page,items.length,r));notice(queryCount);
}
function missing(){document.title='Страница не найдена · ESKD Altium';view.append(state('Страница не найдена','Такой записи нет в этой ревизии библиотеки.',bLink('Ко всем компонентам',link('all'))))}
function navigate(url,replace=false){if(url===location.hash)return;positions.set(location.hash,window.scrollY);if(replace){history.replaceState(null,'',url);draw({keepTop:true})}else location.hash=url}
// Preserve a same-tab list's filters/sort/geometry mode without growing or polluting shared URLs.
let pendingContext=null;document.addEventListener('click',ev=>{if(ev.defaultPrevented||ev.button!==0||ev.metaKey||ev.ctrlKey||ev.shiftKey||ev.altKey)return;const a=ev.target.closest?.('a[href^="#/component/"]');if(!a)return;const here=parse(location.hash);
 const scope=here.kind==='component'?history.state?.catalogContext:!overviewRows(here)&&['all','category','series','geometry'].includes(here.kind)?(location.hash||'#/all'):null;
 if(scope)pendingContext={to:a.hash,scope};
});
function browsingContext(e){const hash=history.state?.catalogContext;if(typeof hash!=='string'||hash.length>3200)return null;const r=parse(hash);if(!['all','category','series','geometry'].includes(r.kind)||overviewRows(r))return null;
 const data=listRows(x,r),tableMode=r.kind==='geometry'||r.params.get('view')==='table'||(r.kind==='series'&&r.params.get('view')!=='geometry');
 const members=tableMode?data.rows:data.groups.map(g=>g.rep);return members.some(v=>v.id===e.id)?{members,href:hash,label:r.kind==='series'&&!r.params.size?'в серии':'в выборке'}:null;
}
let lastKindId='',lastRenderedHash='';
function draw({keepTop=false,manifests=false}={}){if(!x)return;const r=parse(location.hash),hash=location.hash;const k=r.kind+'/'+r.id,changed=k!==lastKindId;const activeEl=document.activeElement;const restoreMenuFocus=menu.open;const wasSearch=activeEl===q;const oldScroll=window.scrollY;
 if(!manifests&&hash!==lastRenderedHash&&lastRenderedHash)positions.set(lastRenderedHash,oldScroll);
 const newToken=++refreshToken;dispose?.();dispose=null;activeRoute=r;view.replaceChildren();if(changed||!lastKindId)buildNav(r);if(menu.open)menu.close();if(q.value!==(r.params.get('q')||'')&&(!wasSearch||!keepTop))q.value=r.params.get('q')||'';
 const searchHint=r.kind==='category'?'Найти в этом разделе…':r.kind==='series'&&r.id?'Найти в этой серии…':r.kind==='geometry'?'Найти среди вариантов…':'Поиск по MPN, ID, серии, номиналу…';q.placeholder=searchHint;q.setAttribute('aria-label',searchHint);
 if(r.kind==='component'){const e=x.entries.get(r.id);if(!e)missing();else{document.title=titleOf(e)+' · ESKD Altium';dispose=renderDetail({x,e,r,browse:browsingContext(e),getMedia:()=>({graphics,models,mediaState}),mediaSubscriptions,view,crumbs,shareButton,table,positionsText,bLink,link,paramLink,navigate,live:()=>newToken===refreshToken});}}
 else if(overviewRows(r))overview(r);else if(['all','category','series','geometry'].includes(r.kind))listing(r);else missing();
 lastKindId=k;lastRenderedHash=hash;$('#footer').replaceChildren(el('span',{},'ESKD / Altium'),el('span',{},'Ревизия ',code(revision)));
 if(!manifests){if(wasSearch)q.focus({preventScroll:true});else if(changed&&!restoreMenuFocus)$('#content').focus({preventScroll:true});const top=keepTop?oldScroll:positions.get(hash)??0;requestAnimationFrame(()=>window.scrollTo(0,top))}}
async function json(url){const res=await fetch(url,{cache:'no-cache'});if(!res.ok)throw Error('HTTP '+res.status);const obj=await res.json();if(obj.schemaVersion!==1)throw Error('Неподдерживаемая версия каталога');return obj}
async function boot(){
 try{
  // Metadata cannot delay the actual catalog: search and parameters work even if 3D is offline.
  const c=await json('data/catalog.json');x=indexCatalog(c);revision=String(c.build.commit||'').slice(0,7);const src=safeExternal(c.build.sourceBaseUrl?.replace('/blob/','/tree/'));$('#revision').replaceChildren(src?el('a',{href:src,target:'_blank',rel:'noopener noreferrer',title:'Исходная ревизия на GitHub'},icon('fork',16),'Ревизия ',code(revision),icon('external',12)):code(revision));draw();
  const sourceCommit=c.build.commit;
  const manifestUrl=kind=>new URL('data/'+kind+'.json?v='+encodeURIComponent(sourceCommit),document.baseURI).href;
  const loadManifest=async kind=>{try{
   const res=await fetch(manifestUrl(kind),{cache:'no-cache'});if(!res.ok)throw Error('HTTP '+res.status);const raw=await res.arrayBuffer();const data=JSON.parse(new TextDecoder().decode(raw));if(data.schemaVersion!==1)throw Error('Invalid manifest');
   let digest=data.assetVersion??data.build?.assetVersion;
   // Optional aggregate asset digest supplied by the builder covers renderer-only changes.
   // Legacy manifests still get their own immutable namespace, including their actual metadata.
   if(!/^[a-f0-9]{64}$/i.test(digest||'')&&globalThis.crypto?.subtle){const bytes=await crypto.subtle.digest('SHA-256',raw);digest=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('')}
   return {data,digest};
  }catch{return {error:true}}};
  const accept=(kind,obj)=>{const data=obj.data,rev=kind==='graphics'?data?.sourceCommit:data?.build?.commit;
   if(!data)mediaState[kind]='failed';else if(!rev||rev!==c.build.commit)mediaState[kind]='stale';else{setMediaVersion(kind,rev,obj.digest);mediaState[kind]='ready';if(kind==='graphics')graphics=data;else models=data}
   if(kind==='graphics'){for(const t of view.querySelectorAll('.thumb-half[data-asset]')){const k=t.dataset.kind;t.replaceWith(thumb(k==='sch'?graphics?.symbols:graphics?.footprints,t.dataset.asset,k))}
    if(activeRoute?.kind==='categories')draw({manifests:true});}
   for(const fn of mediaSubscriptions)fn(kind);
  };loadManifest('graphics').then(o=>accept('graphics',o));loadManifest('models').then(o=>accept('models',o));
 }catch(e){view.replaceChildren(state('Не удалось загрузить каталог','Проверьте, что сайт открыт через HTTP и рядом есть папка data.',el('button',{type:'button',class:'btn',onclick:()=>location.reload()},'Повторить')))}}
$('#mobile-nav-open').addEventListener('click',()=>menu.showModal());$('#mobile-nav-close').addEventListener('click',()=>menu.close());menu.addEventListener('click',e=>{if(e.target===menu)menu.close();if(e.target.closest('a'))menu.close()});$('#skip').addEventListener('click',e=>{e.preventDefault();$('#content').focus()});
function submitSearch(replace){clearTimeout(searchTimer);let cur=parse(location.hash);if(!['all','series','category','geometry'].includes(cur.kind)||overviewRows(cur))cur=parse('#/all');const v=q.value.trim();navigate(paramLink(cur,{q:v||null,page:null}),replace)}
q.addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>submitSearch(Boolean(activeRoute?.params.get('q'))),180)});
$('#global-search').addEventListener('submit',e=>{e.preventDefault();submitSearch(false)});
document.addEventListener('keydown',e=>{if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)&&!menu.open){e.preventDefault();q.focus();q.select()}});
addEventListener('hashchange',()=>{clearTimeout(searchTimer);if(pendingContext?.to===location.hash)history.replaceState({...history.state,catalogContext:pendingContext.scope},'');pendingContext=null;draw()});boot();

