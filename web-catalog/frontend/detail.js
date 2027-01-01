import {bindExpandedView} from './expand-view.js';
import {el,icon,code,external,assetImg,state,localAsset,versionedAsset,modelHref,localeValue,notice} from './dom.js';
import {repoPath,safeExternal,nfmt,titleOf} from './core.js';
import {svgPanel} from './svg-view.js';
const detailCache=new Map();
async function detailData(raw,expectedCommit){const url=localAsset(raw);if(!url)throw Error('Missing shard');if(detailCache.has(url))return detailCache.get(url);const p=fetch(url).then(async r=>{if(!r.ok)throw Error('HTTP '+r.status);const j=await r.json();if(j.schemaVersion!==1||!j.commit||j.commit!==expectedCommit)throw Error('Invalid or stale shard');return j.entries});detailCache.set(url,p);try{return await p}catch(e){detailCache.delete(url);throw e}}
const friendly={ID:'ID библиотеки',Type:'Тип',Value:'Номинал',ESKD_value:'Номинал ЕСКД',Tolerance:'Допуск',Voltage:'Напряжение',Power:'Мощность',Package:'Корпус',Manufacturer:'Производитель',MPN:'MPN',ContactCount:'Число контактов',Family:'Семейство',Dielectric:'Диэлектрик',Frequency:'Частота',Description:'Описание',Notes:'Примечание',ResistanceNominalOhm:'Номинальное сопротивление, Ом',CapacitanceNominalF:'Номинальная ёмкость, Ф',DatasheetRevision:'Ревизия даташита'};
const keyname=k=>friendly[k]||k;
const kv=(k,v)=>el('div',{class:'kv'},el('dt',{title:k},keyname(k)),el('dd',{},localeValue(v)));
function renderProps(container,e,data,error){container.replaceChildren();
 const all=data?.parameters??{ID:e.id,MPN:e.mpn,Manufacturer:e.manufacturer,Package:e.package,Value:e.value,...e.parameters};let standard='eskd',needle='';
 const title=el('h2',{},'Параметры записи'),query=el('input',{type:'search',placeholder:'Найти параметр…','aria-label':'Поиск по параметрам',oninput:ev=>{needle=ev.target.value.toLowerCase();render()}}),body=el('div',{class:'property-results'}),standardBox=el('div',{class:'segments',role:'group','aria-label':'Стандарт параметров'});
 const buttons=new Map();for(const [id,n] of [['eskd','ЕСКД'],['iec','IEC']]){const b=el('button',{type:'button',onclick:()=>{standard=id;render()}},n);standardBox.append(b);buttons.set(id,b)}
 const heading=el('div',{class:'section-head'},title,data?standardBox:null);
 container.append(heading);if(error)container.append(el('p',{class:'inline-warning'},'Полная запись недоступна. Ниже только поля поискового индекса.'));
 container.append(query,body);
 function render(){for(const [id,b] of buttons){b.classList.toggle('selected',standard===id);b.setAttribute('aria-pressed',String(standard===id))}
 const p=standard==='iec'?{...all,...data?.iecOverrides}:all;
 const fields=Object.entries(p).filter(([,v])=>v!==null&&v!==undefined&&v!=='');const groups=[['Основные',[]],['Электрические параметры',[]],['Моделирование · SPICE',[]],['Поля Altium и источники',[]]];
 for(const [k,v] of fields){if(needle&&![k,keyname(k),localeValue(v)].join(' ').toLowerCase().includes(needle))continue;const i=/^Sim\b|Spice/i.test(k)?2:/^Library|^Footprint|^ComponentLink|^HelpURL|^Datasheet|^Comment|^Notes/i.test(k)?3:/^(ID|Type|Value|ESKD_value|Package|Manufacturer|MPN|Description|Family)$/.test(k)?0:1;groups[i][1].push([k,v])}
 body.replaceChildren();let visible=0;for(const [i,[name,rows]] of groups.entries()){if(!rows.length)continue;visible+=rows.length;const d=el('details',{class:'param-group',open:!!needle||i<2},el('summary',{},name,el('small',{},rows.length)));d.append(el('dl',{class:'parameter-table'},rows.map(([k,v])=>kv(k,v))));body.append(d)}if(!visible)body.append(state('Нет подходящих параметров','Измените поисковую строку.'))}render();
}
function symbolPane(meta,name,disposers,pair){const box=el('div',{class:'symbol-pane'}),head=el('div',{class:'pane-title'},el('h3',{},name)),target=el('div',{});box.append(head,target);
 const views=(meta?.views||[]).filter(v=>v.svg);if(!views.length){target.append(state('УГО недоступно',meta?.reason||'Нет SVG для этого стандарта.'));return box}
 let current=views[0],controller=null;const selector=el('div',{class:'symbol-selectors'});const choose=(v)=>{current=v;controller?.dispose();controller=svgPanel(v.svg,{label:meta.ref||name,className:'symbol-view',onReady:()=>pair.schedule(),onViewResize:()=>pair.schedule(),onNavigate:c=>pair.sync(c)});pair.register(name,controller);target.replaceChildren(controller.node);update()};
 // Keep the native selects mounted: recreating the active element after ArrowDown
 // loses keyboard focus and the user cannot immediately choose the previous view.
 const modes=el('select',{'aria-label':'Режим УГО '+name,onchange:e=>choose(views.find(v=>String(v.mode)===e.target.value&&v.part===current.part)||views.find(v=>String(v.mode)===e.target.value))});
 const parts=el('select',{'aria-label':'Часть УГО '+name,onchange:e=>choose(views.find(v=>String(v.part)===e.target.value&&v.mode===current.mode))});
 function syncSelect(field,values,selected,prefix){
  if(values.length<2){field.remove();return}
  if(field.parentNode!==selector){if(field===modes)selector.prepend(field);else selector.append(field)}
  const options=Array.from(field.options,o=>o.value),names=values.map(String);
  if(options.length!==names.length||options.some((v,i)=>v!==names[i]))field.replaceChildren(...names.map(v=>el('option',{value:v},prefix+v)));
  field.value=String(selected);
 }
 function update(){syncSelect(modes,[...new Set(views.map(v=>v.mode))],current.mode,'Вид ');syncSelect(parts,[...new Set(views.filter(v=>v.mode===current.mode).map(v=>v.part))],current.part,'Часть ')}
 head.append(selector);choose(current);disposers.push(()=>controller?.dispose());return box;
}
// Both native exports have independent sheet translations. Compare in sheet-local mils,
 // not in each file's cropped rectangle. Switching standards must not rescale a pin.
function comparedSymbols(a,b,disposers){const cs=new Map();let frame=0,dead=false,linked=true;const check=el('input',{type:'checkbox',checked:true}),status=el('span',{role:'status'});const full=()=>[...cs.values()].some(c=>c.node.matches(':fullscreen,.expanded-fallback'));
 const refit=()=>{if(dead)return;const controls=[...cs.values()];if(controls.length!==2)return;const info=controls.map(c=>c.info());if(info.some(v=>!v)){check.disabled=true;status.textContent='Подготовка сравнения';return}check.disabled=false;
 if(!linked||full()){for(const c of controls)c.setWorld(null,true);status.textContent=full()?'Отдельный вид':'Независимые виды';return}
 const left=Math.min(...info.map(v=>v.native.x)),top=Math.min(...info.map(v=>v.native.y)),right=Math.max(...info.map(v=>v.native.x+v.native.w)),bottom=Math.max(...info.map(v=>v.native.y+v.native.h));
 const px=Math.min(...info.flatMap(v=>[v.width/(right-left),v.height/(bottom-top)]));const world={cx:(left+right)/2,cy:(top+bottom)/2,px};for(const c of controls)c.setWorld(world,true);status.textContent='Масштаб и сдвиг общие';};
 const schedule=()=>{if(frame||dead)return;frame=requestAnimationFrame(()=>{frame=0;refit()})};
 const pair={register:(name,c)=>cs.set(name,c),schedule,sync:c=>{if(!linked||full()||dead)return;const v=c.info();if(!v)return;for(const peer of cs.values())if(peer!==c)peer.setWorld(v)}};
 const result=el('div',{class:'compared-symbols'},el('div',{class:'symbol-pair'},symbolPane(a,'ЕСКД',disposers,pair),symbolPane(b,'IEC',disposers,pair)));
 if(a?.views?.length&&b?.views?.length){check.addEventListener('change',()=>{linked=check.checked;refit()});result.append(el('div',{class:'compare-bar'},el('label',{},check,icon('link',14),'Связать виды'),status,el('button',{class:'text-action',type:'button',onclick:refit},icon('fit',14),'Вписать оба')))}
 document.addEventListener('fullscreenchange',schedule);disposers.push(()=>{dead=true;cancelAnimationFrame(frame);document.removeEventListener('fullscreenchange',schedule);cs.clear()});return result;
}
function footprintPane(meta,disposers){if(!meta?.svg)return state('Посадочное место недоступно',meta?.reason||'Чертёж не входит в эту сборку.');
 const dimensions=Number.isFinite(meta.widthMm)&&Number.isFinite(meta.heightMm)?[meta.widthMm,meta.heightMm].map(v=>new Intl.NumberFormat('ru',{maximumFractionDigits:3}).format(v)).join(' × ')+' мм':null;
 const header=el('div',{class:'pane-title'},el('h3',{},meta.ref||'Вид сверху'),dimensions?el('span',{class:'dimension',title:'Габарит всей отображаемой графики, не габарит корпуса'},'Габарит графики: '+dimensions):null);
 const ctrl=svgPanel(meta.svg,{label:'Вид сверху',layers:meta.layers||[],className:'footprint-view',physical:true});disposers.push(()=>ctrl.dispose());const note=meta.layers?.some(l=>l.role==='solder_mask'||l.role==='paste')?el('p',{class:'asset-note'},'Маска и паста показаны как апертуры. Для площадок в режиме Rule без правил платы принят отступ 0.'):null;return el('div',{class:'footprint-pane'},header,ctrl.node,note);
}
function modelPane(meta,fp,disposers,live){const box=el('div',{class:'model-pane'});if(!meta)return state('3D-модель недоступна','Для этого посадочного места нет записи в 3D-манифесте.');
 const mesh=meta.models?.length>0,native=meta.nativeBodies?.length>0,bare=meta.representation==='bare-footprint',ready=meta.status==='ready'||native||bare;
 const phrase=native&&!mesh?'Объёмное тело Altium · без STEP':bare?'Образец платы без компонента':mesh?'Компонент на образце платы':'3D-модель не добавлена';
 box.append(el('div',{class:'pane-title'},el('h3',{},phrase)));
 const stage=el('div',{class:'model-stage'});box.append(stage);
 let ctrl=null,attached=true,loading=false,ac=new AbortController();disposers.push(()=>{attached=false;ac.abort();ctrl?.dispose?.()});
 const prompt=el('div',{class:'model-prompt'}),button=el('button',{type:'button',class:'btn btn-primary',onclick:mount},icon('cube',17),bare?'Открыть образец платы':'Открыть 3D');
 function poster(error){stage.replaceChildren();if(meta.preview)stage.append(assetImg(meta.preview,'Предпросмотр: '+phrase,{class:'model-poster'}));prompt.replaceChildren();if(error)prompt.append(el('p',{class:'inline-warning'},error));if(ready)prompt.append(button);else prompt.append(el('p',{},meta.reason||phrase));stage.append(prompt)}
 async function mount(){if(loading||!live())return;loading=true;button.disabled=true;const mountPoint=el('div',{class:'model-canvas',role:'region','aria-label':'Интерактивная 3D-модель'});stage.replaceChildren(mountPoint,el('p',{class:'model-loading',role:'status'},'Загружаем 3D-модель…'));
 try{const mod=await import('./viewer3d.js');if(!attached||!live())return;const boardUrl=meta.board?.url?versionedAsset(meta.board.url,meta.board.sha256):'';
 if(meta.board?.url&&!boardUrl)throw Error('Некорректный путь к геометрии платы');
 const viewerMeta=meta.board?{...meta,board:{...meta.board,url:boardUrl}}:meta;
 ctrl=await mod.mountViewer(mountPoint,viewerMeta,fp,{signal:ac.signal,assetBase:document.baseURI});if(!attached||!live()){ctrl?.dispose?.();return}stage.querySelector('.model-loading')?.remove();
 const full=el('button',{class:'btn',type:'button'},icon('expand',15),'На весь экран');
 disposers.push(bindExpandedView(box,full,{name:'Трёхмерная модель',changed:expanded=>full.replaceChildren(icon('expand',15),expanded?'Свернуть':'На весь экран')}));
 box.append(el('div',{class:'model-gestures'},el('span',{},'Потяните, чтобы вращать. Колесо или щипок меняют масштаб.'),full));
 }catch(e){if(attached&&live()&&e?.name!=='AbortError'){const message=String(e?.message||'');poster(/WebGL/i.test(message)?'WebGL 2 недоступен в этом браузере. Предпросмотр и исходник остаются доступны.':/SHA|digest|хеш|hash|целостност|checksum/i.test(message)?'Файл не прошёл проверку целостности. Геометрия не отображена.':/HTTP|fetch|network/i.test(message)?'Не удалось загрузить файл модели. Проверьте подключение и повторите.':'Не удалось прочитать геометрию модели. Можно открыть исходник STEP отдельно.');notice('Не удалось открыть 3D-модель')}}finally{loading=false;button.disabled=false}}
 poster();if(meta.note||meta.reason)box.append(el('p',{class:'asset-note'},meta.note||meta.reason));const named=new Set();for(const model of meta.models||[]){const candidate=modelHref(model);if(candidate&&!named.has(candidate)){named.add(candidate);box.append(el('a',{class:'file-download',href:candidate,target:'_blank',rel:'noopener noreferrer'},icon('file',16),(/\.gz$/.test(candidate)?'Исходник STEP (.gz)':'Исходник STEP'),named.size>1?' '+named.size:'',icon('external',12)))}}
 return box;
}
export function renderDetail(ctx){const {x,e,r,browse,getMedia,mediaSubscriptions,view,crumbs,shareButton,positionsText,bLink,link,paramLink,live}=ctx,card=x.cards.get(e.cardId),s=x.series.get(e.seriesId),cat=x.cats.get(e.categoryId),disposers=[];
 const source=x.catalog.build.sourceBaseUrl,geoTotal=card?.entryIds?.length??1;
 const members=browse?.members||x.bySeries.get(e.seriesId)||[],ordinal=members.findIndex(v=>v.id===e.id);let sequence=null;
 if(members.length>1&&ordinal>=0){const prev=members[ordinal-1],next=members[ordinal+1],state=r.params.get('tab')?{tab:r.params.get('tab')}:{};
 const go=(dest,dir)=>dest?el('a',{class:'seq-btn',href:link('component',dest.id,state),'aria-label':(dir==='left'?'Предыдущая':'Следующая')+' позиция серии: '+titleOf(dest)+' · '+dest.id,title:titleOf(dest)+' · '+dest.id},icon(dir,15)):el('span',{class:'seq-btn disabled','aria-disabled':'true'},icon(dir,15));
 sequence=el('nav',{class:'sequence','aria-label':'Листать позиции серии'},go(prev,'left'),el('span',{},nfmt(ordinal+1)+' / '+nfmt(members.length),el('small',{},browse?.label||'в серии')),go(next,'right'));
 }
 view.append(crumbs([['Библиотека',link('all')],[cat?.name||'Раздел',link('category',e.categoryId)],[s?.name||'Серия',link('series',e.seriesId)],[e.id]]),
 el('div',{class:'component-head'},el('div',{},el('div',{class:'meta-line'},el('span',{class:'component-id mono'},e.id),e.manufacturer?el('span',{},e.manufacturer):null,e.package?el('span',{},e.package):null),el('h1',{class:'mpn-title'},titleOf(e)),e.description?el('p',{},e.description):null),el('div',{class:'component-tools'},shareButton(r),sequence,browse?el('a',{class:'back-results',href:browse.href},icon('left',12),'К выборке'):null)));
 const areas=el('div',{class:'component-areas'}),visual=el('section',{class:'visual-block','aria-label':'Геометрия компонента'}),panel=el('div',{class:'visual-content'}),inspector=el('aside',{class:'inspector','aria-label':'Краткие характеристики'});areas.append(visual,inspector);view.append(areas);
 const requested=r.params.get('tab'),tab=['footprint','3d'].includes(requested)?requested:'symbols',tabs=el('nav',{class:'visual-tabs','aria-label':'Вид компонента'});for(const [k,name,ic] of [['symbols','УГО','symbol'],['footprint','Футпринт','board'],['3d','3D-модель','cube']])tabs.append(el('a',{href:paramLink(r,{tab:k==='symbols'?null:k}),class:k===tab?'active':'','aria-current':k===tab?'page':null},icon(ic,17),name));visual.append(tabs,panel);
 const renderMedia=()=>{const {graphics,models,mediaState}=getMedia(),fp=graphics?.footprints[card?.footprintId],model=models?.footprints[card?.footprintId],status=mediaState[tab==='3d'?'models':'graphics'];
 if(status!=='ready'){const reasons={loading:'Загружаем файлы просмотра…',failed:'Манифест не входит в эту сборку или не загрузился.',stale:'Манифест другой ревизии. Чтобы не смешивать версии, просмотр отключён.'};panel.replaceChildren(state(status==='loading'?'Подготовка просмотра':'Просмотр недоступен',reasons[status]));return}
 if(tab==='symbols')panel.replaceChildren(comparedSymbols(graphics?.symbols[card?.eskdSymbolId],graphics?.symbols[card?.iecSymbolId],disposers));
 if(tab==='footprint')panel.replaceChildren(footprintPane(fp,disposers));
 if(tab==='3d')panel.replaceChildren(modelPane(model,fp,disposers,live));
 };renderMedia();
 const refresh=kind=>{if(kind===(tab==='3d'?'models':'graphics')&&live())renderMedia()};mediaSubscriptions.add(refresh);disposers.push(()=>mediaSubscriptions.delete(refresh));
 const basic=Object.entries(e.parameters||{}).filter(([k])=>friendly[k]&&k!=='Family'&&k!=='CapacitanceNominalF'&&k!=='ResistanceNominalOhm').slice(0,4);inspector.append(el('div',{class:'nav-title'},'Карточка позиции'),el('dl',{class:'key-facts'},kv('ID',e.id),e.value&&e.value!==e.mpn?kv('Value',e.value):null,e.package?kv('Package',e.package):null,e.manufacturer?kv('Manufacturer',e.manufacturer):null,basic.map(([k,v])=>kv(k,v))));
 if(e.datasheet?.url)inspector.append(external('Даташит',e.datasheet.url,'btn data-btn'));else inspector.append(el('small',{class:'asset-note'},'Даташит не указан'));
 if(e.datasheet?.externalUrl&&e.datasheet.url!==e.datasheet.externalUrl)inspector.append(external('Внешний даташит',e.datasheet.externalUrl));
 if(geoTotal>1)inspector.append(el('a',{class:'related',href:link('geometry',card.id)},icon('stack',16),positionsText(geoTotal)+' с этой геометрией',icon('right',13)));
 const p=el('section',{class:'properties'},el('h2',{},'Параметры записи'),el('p',{},'Загрузка полных параметров…'));view.append(p);detailData(e.detailsUrl,x.catalog.build.commit).then(data=>{if(live()){const ref=data[e.id]?.parameters,unit=String(ref?.TemperatureReference||'').match(/°[CF]/u)?.[0];if(unit&&ref.OperatingTemperatureMin!=null&&ref.OperatingTemperatureMax!=null){const row=kv('Рабочая температура',String(ref.OperatingTemperatureMin)+'…'+String(ref.OperatingTemperatureMax)+' '+unit);row.title=ref.TemperatureReference;inspector.querySelector('.key-facts')?.append(row)}if(ref?.Notes&&(tab==='footprint'||tab==='3d')){const note=el('details',{class:'geometry-notes'},el('summary',{},'Примечания записи'),el('p',{},String(ref.Notes)));visual.append(note)}renderProps(p,e,data[e.id],!data[e.id])}}).catch(()=>{if(live())renderProps(p,e,null,true)});
 const d=el('details',{class:'source-details'},el('summary',{},icon('fork',16),'Исходники этой ревизии'));const dl=el('dl',{class:'source-table'});for(const [k,n] of [['eskd','УГО ЕСКД'],['iec','УГО IEC'],['footprint','Футпринт']]){const info=e.source?.[k];if(!info)continue;const path=repoPath(info.library);dl.append(el('div',{},el('dt',{},n),el('dd',{},el('strong',{class:'mono'},info.ref),path&&safeExternal(source)?external(info.library,source+path):el('span',{},info.library))))}d.append(dl);view.append(d);
 return ()=>{for(const fn of disposers)fn()};
}

