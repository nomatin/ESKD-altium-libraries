/** On-demand, local-first STEP viewer. Dimensions are millimetres, +Z above
 * the top copper surface. Camera/UI do not alter native model placement.
 * No global animation loop; one draw per interaction or resize.  */
import * as T from './vendor/step3d/three.module.js';
import {OrbitControls} from './vendor/step3d/OrbitControls.js';

const meshCache=new Map();let cacheBytes=0;const MAX_CACHE=36*1024*1024;
const aborted=()=>new DOMException('Просмотр закрыт','AbortError');
function cacheMesh(id,payload){
 const bytes=payload.meshes.reduce((s,m)=>s+m.position.byteLength+m.index.byteLength+(m.normal?.byteLength||0),0);
 if(bytes>MAX_CACHE)return;
 while(meshCache.size && cacheBytes+bytes>MAX_CACHE){const k=meshCache.keys().next().value;cacheBytes-=meshCache.get(k).bytes;meshCache.delete(k);}
 if(!meshCache.has(id)){meshCache.set(id,{bytes,payload});cacheBytes+=bytes;}
}
async function loadStep(model,url,signal,progress){
 if(signal.aborted)throw aborted();const found=meshCache.get(model.sha256);
 if(found){meshCache.delete(model.sha256);meshCache.set(model.sha256,found);return found.payload;}
 return new Promise((resolve,reject)=>{
  const w=new Worker(new URL('./step-worker.js?v=1',import.meta.url));
  const stop=()=>{w.terminate();signal.removeEventListener('abort',cancel);};
  const cancel=()=>{stop();reject(aborted());};signal.addEventListener('abort',cancel,{once:true});
  w.onerror=e=>{stop();reject(new Error('Ошибка модуля чтения STEP: '+(e.message||'неизвестная ошибка')));};
  w.onmessage=({data})=>{
   if(data.type==='progress'){progress(data.stage);return;}
   if(data.type==='error'){stop();reject(new Error(data.message));return;}
   if(data.type==='ready'){stop();if(data.protocol!==1){reject(new Error('Обновилась версия просмотрщика. Перезагрузите страницу.'));return;}cacheMesh(model.sha256,data);resolve(data);}
  };
  w.postMessage({protocol:1,url:url.href,sha256:model.sha256,byteLength:model.byteLength});
 });
}
async function readBoard(url,signal,meta){
 if(meta?.sha256){if(!/^[a-f0-9]{64}$/.test(meta.sha256))throw new Error('Некорректная контрольная сумма платы');url.searchParams.set('v',meta.sha256.slice(0,20));}
 const r=await fetch(url,{signal,credentials:'omit'});
 if(!r.ok)throw new Error('Плата: HTTP '+r.status);
 async function bounded(stream,limit){
  if(!stream)throw new Error('Пустой ответ платы');
  const rd=stream.getReader(),chunks=[];let n=0;
  try{for(;;){const {done,value}=await rd.read();if(done)break;n+=value.byteLength;if(n>limit){await rd.cancel();throw new Error('Превышен размер геометрии платы');}chunks.push(value);}}
  finally{rd.releaseLock();}
  const buf=new Uint8Array(n);let i=0;for(const c of chunks){buf.set(c,i);i+=c.length;}return buf;
 }
 let a=await bounded(r.body,8*1024*1024);
 if(a[0]===31&&a[1]===139)a=await bounded(new Blob([a]).stream().pipeThrough(new DecompressionStream('gzip')),16*1024*1024);
 if(meta?.sha256){
  const checksum=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
  if(a.length!==meta.byteLength||checksum!==meta.sha256)throw new Error('Геометрия платы не совпадает с текущей ревизией библиотеки');
 }
 const board=JSON.parse(new TextDecoder().decode(a));
 if(board.schemaVersion!==1||board.units!=='mm'||!board.bounds?.every(Number.isFinite))throw new Error('Неподдерживаемая геометрия демонстрационной платы');
 return board;
}
function makeShape(outline,holes=[]){
 const pts=vs=>vs.map(([x,y])=>new T.Vector2(x,y));
 const s=new T.Shape(pts(outline)); s.holes=holes.filter(h=>h.length>=3).map(h=>new T.Path(pts(h)));return s;
}
function addArtwork(group,rings,z,color,reverse=false){
 if(!rings?.length)return;
 const geom=new T.ShapeGeometry(rings.map(r=>makeShape(r.outline,r.holes)));
 const mat=new T.MeshStandardMaterial({color,roughness:.72,metalness:.1,side:T.DoubleSide});
 const mesh=new T.Mesh(geom,mat);mesh.position.z=z;group.add(mesh);
}
function makeBoard(b){
 const group=new T.Group();group.name='Демонстрационная плата';
 const [x0,y0,x1,y1]=b.bounds, h=b.thicknessMm;
 const surface=makeShape([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],b.holes.map(r=>r.outline));
 const substrate=new T.ExtrudeGeometry(surface,{depth:h,bevelEnabled:false,curveSegments:2});
 substrate.translate(0,0,-h);
 const substrateTop=new T.MeshStandardMaterial({color:0x326850,metalness:.05,roughness:.86});
 const laminate=new T.MeshStandardMaterial({color:0x9d845a,metalness:0,roughness:.94});
 group.add(new T.Mesh(substrate,[substrateTop,laminate]));
 addArtwork(group,b.topPads,.012,0xc5ac78);addArtwork(group,b.bottomPads,-h-.012,0xc5ac78);
 addArtwork(group,b.topSilk,.022,0xf2f0de);addArtwork(group,b.bottomSilk,-h-.022,0xf2f0de,true);
 return group;
}
function material(c,opacity=1){
 const color=Array.isArray(c)?new T.Color(...c):new T.Color(c??0x959b9e);
 return new T.MeshStandardMaterial({color,roughness:.66,metalness:.12,side:T.DoubleSide,transparent:opacity<.999,opacity});
}
function fromSTEP(payload,model){
 const group=new T.Group();group.name=model.source.filename;
 const xform=model.transform;group.position.fromArray(xform.offsetMm);
 group.rotation.set(...xform.rotationDeg.map(v=>v*Math.PI/180),xform.order);
 group.scale.fromArray(xform.scale);group.visible=xform.visible!==false;
 for(const p of payload.meshes){
  const geom=new T.BufferGeometry();geom.setAttribute('position',new T.BufferAttribute(p.position,3));
  if(p.normal)geom.setAttribute('normal',new T.BufferAttribute(p.normal,3));geom.setIndex(new T.BufferAttribute(p.index,1));
  if(!p.normal)geom.computeVertexNormals();
  const materials=p.groups.length?p.groups.map(g=>material(g[2],xform.opacity)):[material(p.color,xform.opacity)];
  if(p.groups.length>1)for(let i=0;i<p.groups.length;i++){geom.addGroup(p.groups[i][0],p.groups[i][1],i);}
  const mesh=new T.Mesh(geom,materials.length===1?materials[0]:materials);mesh.name=p.name;group.add(mesh);
 }
 return group;
}
function fromExtrusions(bodies){
 const g=new T.Group();for(const b of bodies){
  const ge=new T.ExtrudeGeometry(makeShape(b.outline,b.holes),{depth:b.topMm-b.bottomMm,bevelEnabled:false});
  ge.translate(0,0,b.bottomMm);const m=material(b.color,b.opacity);if(b.opacity<1)m.depthWrite=false;
  g.add(new T.Mesh(ge,m));
 }return g;
}
function release(scene){const mats=new Set();scene.traverse(o=>{o.geometry?.dispose();for(const m of (Array.isArray(o.material)?o.material:o.material?[o.material]:[]))mats.add(m);});for(const m of mats)m.dispose();}
function btn(txt,title,fn){const b=document.createElement('button');b.type='button';b.textContent=txt;b.title=title;b.setAttribute('aria-label',title);b.addEventListener('click',fn);return b;}
function absolute(src,base){if(!src)throw new Error('В источнике отсутствует ссылка на модель');return new URL(src,base);}

/** @returns {Promise<{dispose:Function,reset:Function,setBoardVisible:Function,stats:object}>} */
export async function mountViewer(container,modelInfo,footprintInfo,options={}){
 if(!container||!modelInfo)throw new TypeError('Не задан контейнер/модель');
 const abort=new AbortController(),signal=abort.signal,base=options.assetBase||document.baseURI;
 const pane=document.createElement('div');pane.className='step-viewer';pane.dataset.state='loading';
 const stage=document.createElement('div');stage.className='step-viewport';
 const overlay=document.createElement('div');overlay.className='step-overlay';overlay.setAttribute('role','status');overlay.textContent='Подготовка 3D…';
 pane.append(stage,overlay);container.replaceChildren(pane);
 // Inline dimensioning is a fallback for integrators that don't include this viewer's stylesheet.
 pane.style.cssText='position:relative;display:flex;flex-direction:column;width:100%;height:100%;min-height:240px;';
 stage.style.cssText='position:relative;flex:1;min-height:200px;overflow:hidden;';
 overlay.style.cssText='position:absolute;inset:0;display:grid;place-content:center;background:rgba(248,249,245,.87);font:500 14px/1.4 system-ui;color:#304536;padding:24px;text-align:center;';
 let renderer,controls,scene,observer,disposed=false,raf=0,canvas,toolbar;
 const cleanup=()=>{
  if(disposed)return;disposed=true;abort.abort();options.signal?.removeEventListener('abort',cleanup);observer?.disconnect();if(raf)cancelAnimationFrame(raf);
  controls?.dispose();if(scene)release(scene);
  if(renderer){renderer.dispose();renderer.forceContextLoss();}pane.remove();
 };
 options.signal?.addEventListener('abort',cleanup,{once:true});
 if(options.signal?.aborted){cleanup();throw aborted();}
 let stepGroup,boardGroup,camera;const stats={triangles:0,stepCount:0,representation:modelInfo.representation};
 const render=()=>{if(!disposed&&renderer&&camera)renderer.render(scene,camera);};
 const requestRender=()=>{if(!raf)raf=requestAnimationFrame(()=>{raf=0;render();});};
 function resize(){
  if(!renderer||!camera)return;
  const w=Math.max(2,stage.clientWidth),h=Math.max(2,stage.clientHeight);
  const a=w/h;camera.left=-a*camera.userData.half;camera.right=a*camera.userData.half;camera.top=camera.userData.half;camera.bottom=-camera.userData.half;
  camera.updateProjectionMatrix();renderer.setSize(w,h,false);requestRender();
 }
 function fit(){
  if(!camera||!controls||!stepGroup)return;
  const box=new T.Box3();if(boardGroup?.visible)box.expandByObject(boardGroup);if(stepGroup.children.length)box.expandByObject(stepGroup);
  if(box.isEmpty())return;
  const c=box.getCenter(new T.Vector3()),dims=box.getSize(new T.Vector3()),length=Math.max(dims.length(),.2);
  // Keep a long row approximately horizontal: the view follows the long axis rather than cropping its ends.
  const dir=(dims.y>1.6*dims.x?new T.Vector3(1,-.46,.86):new T.Vector3(.6,-1,.88)).normalize();
  camera.up.set(0,0,1);camera.position.copy(c).addScaledVector(dir,length*1.9);camera.lookAt(c);camera.updateMatrixWorld(true);
  const w=stage.clientWidth||1,h=stage.clientHeight||1,a=w/h;let hx=0,hy=0;
  // Project actual transformed bounds to avoid excessive empty space or clipping in a tall phone viewport.
  for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const v=new T.Vector3(x,y,z).applyMatrix4(camera.matrixWorldInverse);hx=Math.max(hx,Math.abs(v.x));hy=Math.max(hy,Math.abs(v.y));
  }
  camera.userData.half=Math.max(hy,hx/a,.03)*1.10;camera.zoom=1;camera.near=Math.max(length*.0005,.0001);camera.far=length*20;
  controls.target.copy(c);controls.update();resize();render();
 }
 try{
  try{renderer=new T.WebGLRenderer({antialias:true,alpha:true,powerPreference:'low-power',preserveDrawingBuffer:!!options.capture});}
  catch{throw new Error('Браузер не предоставляет WebGL 2. Предпросмотр и исходный STEP остаются доступны.');}
  renderer.setClearColor(0,0);renderer.setPixelRatio(options.pixelRatio||Math.min(devicePixelRatio||1,2));renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=.88;
  canvas=renderer.domElement;canvas.style.cssText='display:block;width:100%;height:100%;touch-action:none;';canvas.tabIndex=0;
  canvas.setAttribute('aria-label','Интерактивная 3D-модель. Стрелки: вращение, плюс и минус: масштаб, Home: вернуть вид.');stage.append(canvas);
  scene=new T.Scene();scene.add(new T.HemisphereLight(0xfffcf4,0xa7beb8,1.35));
  const light=new T.DirectionalLight(0xfffbef,2.0);light.position.set(-5,-7,11);scene.add(light);
  const fill=new T.DirectionalLight(0xe4f2ff,.8);fill.position.set(6,5,4);scene.add(fill);
  camera=new T.OrthographicCamera(-1,1,1,-1,.001,400);camera.userData.half=10;camera.up.set(0,0,1);
  controls=new OrbitControls(camera,canvas);controls.enableDamping=false;controls.minZoom=.12;controls.maxZoom=26;controls.addEventListener('change',requestRender);
  stepGroup=new T.Group();scene.add(stepGroup);
  const boardP=modelInfo.board?.url?readBoard(absolute(modelInfo.board.url,base),signal,modelInfo.board):Promise.resolve(null);
  const mps=(modelInfo.models||[]).map(async m=>{
   const url=absolute(options.preferRemote?(m.url||m.localUrl):(m.localUrl||m.url),base);
   const payload=await loadStep(m,url,signal,msg=>{overlay.textContent=msg+'…';});return [m,payload];
  });
  const [bData,models]=await Promise.all([boardP,Promise.all(mps)]);
  if(signal.aborted)throw aborted();
  if(bData){boardGroup=makeBoard(bData);scene.add(boardGroup);}
  for(const [m,payload] of models){stepGroup.add(fromSTEP(payload,m));stats.triangles+=payload.triangles;stats.stepCount++;}
  if(modelInfo.nativeBodies?.length)stepGroup.add(fromExtrusions(modelInfo.nativeBodies));
  if(!boardGroup&&!stepGroup.children.length)throw new Error('В библиотеке нет отображаемой 3D-геометрии');
  function zoom(factor){camera.zoom=Math.max(.12,Math.min(26,camera.zoom*factor));camera.updateProjectionMatrix();requestRender();}
  function rotate(dx,dy){
   const offset=camera.position.clone().sub(controls.target), spherical=new T.Spherical();
   const q=new T.Quaternion().setFromUnitVectors(camera.up,new T.Vector3(0,1,0));
   spherical.setFromVector3(offset.applyQuaternion(q));spherical.theta+=dx;spherical.phi=Math.min(Math.PI-.02,Math.max(.02,spherical.phi+dy));
   offset.setFromSpherical(spherical).applyQuaternion(q.invert());camera.position.copy(controls.target).add(offset);controls.update();render();
  }
  canvas.addEventListener('keydown',e=>{const f={ArrowLeft:()=>rotate(.22,0),ArrowRight:()=>rotate(-.22,0),ArrowUp:()=>rotate(0,-.17),ArrowDown:()=>rotate(0,.17),'+':()=>zoom(1.2),'=':()=>zoom(1.2),'-':()=>zoom(1/1.2),Home:fit}[e.key];if(f){e.preventDefault();f();}},{signal});
  let boardBtn;
  const setBoardVisible=visible=>{if(!boardGroup)return;boardGroup.visible=!!visible;if(boardBtn){
   const on=boardGroup.visible;boardBtn.setAttribute('aria-pressed',String(on));boardBtn.textContent=on?'✓ Плата':'Плата: выкл.';
   boardBtn.style.background=on?'#e4f1e7':'#fff';boardBtn.style.borderColor=on?'#78a68a':'#cbd4cb';boardBtn.style.color=on?'#21593b':'#314638';
  }requestRender();};
  if(!options.capture){
    toolbar=document.createElement('div');toolbar.className='step-tools';toolbar.setAttribute('role','toolbar');toolbar.setAttribute('aria-label','Управление 3D');
    toolbar.style.cssText='display:flex;justify-content:center;align-items:center;gap:6px;flex-wrap:wrap;padding:5px 0;';
    toolbar.append(btn('−','Отдалить',()=>zoom(1/1.25)),btn('+','Приблизить',()=>zoom(1.25)),btn('↺ Вид','Вернуть исходный вид',fit));
    if(boardGroup&&stepGroup.children.length){boardBtn=btn('Плата','Показать или скрыть демонстрационную плату',()=>setBoardVisible(!boardGroup.visible));boardBtn.setAttribute('aria-pressed','true');toolbar.append(boardBtn);}
    for(const el of toolbar.children){el.style.cssText='min-height:36px;min-width:36px;padding:3px 9px;border:1px solid #cbd4cb;color:#314638;background:#fff;border-radius:4px;cursor:pointer;font:500 13px/1.3 system-ui;';}
    pane.append(toolbar);if(boardBtn)setBoardVisible(true);
  }
  observer=new ResizeObserver(resize);observer.observe(stage);overlay.remove();pane.dataset.state='ready';fit();render();
  return {dispose:cleanup,reset:fit,setBoardVisible,stats,canvas,render};
 }catch(err){
   if(signal.aborted){cleanup();throw aborted();}
   const message=err?.message||'Не удалось открыть 3D';cleanup();
   // Reject *after* releasing workers/WebGL/listeners. Keep an accessible fallback
   // even when an integrator chooses not to replace the host with its own poster.
   const notice=document.createElement('p');notice.setAttribute('role','alert');notice.textContent=message;container.replaceChildren(notice);
   throw err;
 }
}
