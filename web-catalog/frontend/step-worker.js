/* Dedicated, same-origin STEP -> triangle translation. No third-party service. */
/* global occtimportjs */
'use strict';
let importer;
const MAX_FILE=96*1024*1024;
const asMessage = (stage) => self.postMessage({type:'progress',stage});
function finite(a){ return Array.isArray(a)&&a.every(Number.isFinite); }
async function bounded(stream,limit,label){
 if(!stream)throw new Error('Пустой ответ '+label);
 const reader=stream.getReader(), chunks=[];let total=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;
  if(total>limit){await reader.cancel();throw new Error('Превышен размер '+label);}chunks.push(value);}}
 finally{reader.releaseLock();}
 const bytes=new Uint8Array(total);let at=0;for(const c of chunks){bytes.set(c,at);at+=c.length;}return bytes;
}
async function readFile(url, expected, length) {
  if(!Number.isSafeInteger(length)||length<=0||length>MAX_FILE||!/^[a-f0-9]{64}$/.test(expected))throw new Error('Некорректный размер или SHA-256 в описании STEP');
  const r = await fetch(url,{credentials:'omit',referrerPolicy:'no-referrer'});
  if(!r.ok) throw new Error('STEP: HTTP '+r.status);
  if(Number(r.headers.get('Content-Length')||0)>MAX_FILE)throw new Error('Слишком большой файл модели');
  let buf=await bounded(r.body,Math.min(MAX_FILE,length+65536),'исходного STEP');
  if(buf[0]===31&&buf[1]===139) {
    if(typeof DecompressionStream!=='function') throw new Error('Браузер не поддерживает распаковку gzip');
    buf=await bounded(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip')),length,'распакованного STEP');
  }
  if(buf.length!==length||buf.length>MAX_FILE) throw new Error('Не совпадает размер исходного STEP');
  if(!self.crypto?.subtle) throw new Error('Для проверки SHA-256 откройте каталог через HTTPS или localhost');
  const hash=Array.from(new Uint8Array(await self.crypto.subtle.digest('SHA-256',buf)),x=>x.toString(16).padStart(2,'0')).join('');
  if(hash!==expected)throw new Error('SHA-256 не совпадает с библиотекой: загрузка модели остановлена');
  return buf;
}
self.onmessage=async({data})=>{
 try{
  if(data.protocol!==1)throw new Error('Обновилась версия просмотрщика. Перезагрузите страницу.');
  asMessage('Загрузка STEP');
  const bytes=await readFile(data.url,data.sha256,data.byteLength);
  asMessage('Подготовка геометрии');
  if(!importer){
    importScripts('./vendor/step3d/occt-import-js.js');
    const wasmURL=new URL('./vendor/step3d/occt-import-js.wasm.gz',self.location.href);
    // Lossless packaging cuts first-open transfer from 7.60 to 3.09 MB even
    // on plain static hosts without Content-Encoding support for wasm.
    const wasm=await readFile(wasmURL,'33391fc9d94ea5c869a6718488bf0a9a464222bac9bdc764dfe1690cef281952',7604031);
    importer=occtimportjs({wasmBinary:wasm,locateFile:n=>new URL('./vendor/step3d/'+n,self.location.href).href,print:()=>{},printErr:()=>{}});
  }
  const occt=await importer;
  const r=occt.ReadStepFile(bytes,{linearUnit:'millimeter',linearDeflectionType:'absolute_value',linearDeflection:.018,angularDeflection:.38});
  if(!r.success||!r.meshes?.length) throw new Error('OCCT не смог прочитать поверхности STEP');
  const meshes=[],transfer=[]; let tri=0;
  for(const src of r.meshes){
   const pa=src.attributes?.position?.array, ia=src.index?.array;
   if(!pa?.length||!ia?.length)continue;
   if(pa.length%3||ia.length%3||!finite(pa)||!ia.every(i=>Number.isSafeInteger(i)&&i>=0&&i<pa.length/3))throw new Error('Некорректная геометрия STEP');
   const pos=Float32Array.from(pa); const ind=pa.length/3<=65535?Uint16Array.from(ia):Uint32Array.from(ia);const na=src.attributes.normal?.array;
   const norm=na?.length===pa.length&&finite(na)?Float32Array.from(na):null;
   // Many CAD parts assign the same color to thousands of B-Rep faces.
   // Batch triangles per color in the worker, not one GPU draw call per face.
   // Index reordering leaves positions, winding and normals untouched.
   const faces=(src.brep_faces||[]).filter(f=>finite(f.color)&&f.color.length===3&&Number.isInteger(f.first)&&Number.isInteger(f.last)&&f.first>=0&&f.last>=f.first&&f.last<ia.length/3);
   let drawIndex=ind;const groups=[];
   if(faces.length){
    const byColor=new Map();let at=0;
    function area(first,end,col){
     if(end<=first)return;const key=col?.join(',')||'default';
     if(!byColor.has(key))byColor.set(key,{color:col??null,ranges:[],length:0});
     const bucket=byColor.get(key);bucket.ranges.push([first*3,end*3]);bucket.length+=(end-first)*3;
    }
    for(const f of faces){if(f.first<at)continue;area(at,f.first,src.color);area(f.first,f.last+1,f.color);at=f.last+1;}area(at,ind.length/3,src.color);
    if(byColor.size){
     drawIndex=new ind.constructor(ind.length);let ix=0;
     for(const b of byColor.values()){const start=ix;for(const [a,z] of b.ranges){drawIndex.set(ind.subarray(a,z),ix);ix+=z-a;}groups.push([start,b.length,b.color]);}
     if(ix!==ind.length)throw new Error('Неполная разбивка цветов STEP');
    }
   }
   meshes.push({position:pos,index:drawIndex,normal:norm,color:src.color||null,groups,name:src.name||''});
   transfer.push(pos.buffer,drawIndex.buffer);if(norm)transfer.push(norm.buffer);tri+=ia.length/3;
  }
  if(!meshes.length)throw new Error('В STEP нет отображаемых треугольников');
  self.postMessage({type:'ready',protocol:1,id:data.sha256,meshes,triangles:tri},transfer);
 }catch(e){self.postMessage({type:'error',message:String(e?.message||e)});}
};
