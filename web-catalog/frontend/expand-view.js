/** Native fullscreen when available, otherwise a modal view inside this page only.
 * Do not move the drawing/canvas: its resize, pointer and disposal owners stay intact.
 */
export function bindExpandedView(pane, button, {name, changed}) {
  let local=false, pending=false, disposed=false, oldOverflow='', prevAttrs=null;
  const blocked=[];
  const notify=()=>{if(!disposed)changed(document.fullscreenElement===pane||local)};
  const attrs=['role','aria-modal','aria-label'];
  const closeLocal=(restoreFocus=true)=>{
    if(!local)return;
    local=false;pane.classList.remove('expanded-fallback');document.documentElement.style.overflow=oldOverflow;
    for(const node of blocked)node.removeAttribute('inert');blocked.length=0;
    for(const key of attrs){const old=prevAttrs[key];if(old===null)pane.removeAttribute(key);else pane.setAttribute(key,old)}
    document.removeEventListener('keydown',keys,true);notify();
    if(restoreFocus&&button.isConnected)button.focus({preventScroll:true});
  };
  const keys=e=>{
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeLocal();return}
    if(e.key!=='Tab')return;
    const list=Array.from(pane.querySelectorAll('button:not(:disabled),a[href],input:not(:disabled),select:not(:disabled),summary,[tabindex]:not([tabindex="-1"])')).filter(n=>n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden');
    if(!list.length){e.preventDefault();return}
    const first=list[0],last=list.at(-1),active=document.activeElement;
    if((e.shiftKey&&active===first)||(!e.shiftKey&&active===last)||!pane.contains(active)){e.preventDefault();(e.shiftKey?last:first).focus({preventScroll:true})}
  };
  const openLocal=()=>{
    if(disposed||!pane.isConnected||local)return;
    local=true;oldOverflow=document.documentElement.style.overflow;document.documentElement.style.overflow='hidden';
    prevAttrs=Object.fromEntries(attrs.map(k=>[k,pane.getAttribute(k)]));pane.setAttribute('role','dialog');pane.setAttribute('aria-modal','true');pane.setAttribute('aria-label',name);
    // Inert only siblings along the pane's ancestor path, never an ancestor of the pane.
    for(let n=pane;n?.parentElement&&n!==document.body;n=n.parentElement){for(const s of n.parentElement.children){if(s!==n&&!s.hasAttribute('inert')){s.setAttribute('inert','');blocked.push(s)}}}
    pane.classList.add('expanded-fallback');document.addEventListener('keydown',keys,true);notify();button.focus({preventScroll:true});
  };
  const toggle=async()=>{
    if(local){closeLocal();return}
    if(disposed||pending)return;
    pending=true;
    try{
      if(document.fullscreenElement===pane){await document.exitFullscreen();return}
      if(document.fullscreenElement)return;
      if(pane.requestFullscreen&&document.fullscreenEnabled!==false){try{await pane.requestFullscreen();return}catch{/* Host may disallow native fullscreen. */}}
      openLocal();
    }finally{pending=false}
  };
  button.addEventListener('click',toggle);document.addEventListener('fullscreenchange',notify);
  return ()=>{disposed=true;button.removeEventListener('click',toggle);document.removeEventListener('fullscreenchange',notify);closeLocal(false)};
}
