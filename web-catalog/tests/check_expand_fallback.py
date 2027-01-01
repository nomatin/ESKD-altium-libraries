#!/usr/bin/env python3
"""Check real 2D/STEP viewers with a WebView-like unavailable/denied native fullscreen.
Operates on a local build, not a component fixture; nothing is uploaded. Requires Playwright.
"""
import argparse, functools, json, os, shutil, tempfile, threading
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright
WEB=Path(__file__).resolve().parents[1]

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',default=os.getenv('CATALOG_BROWSER') or shutil.which('chromium'));p.add_argument('--dist',type=Path,default=WEB/'dist');p.add_argument('--report',type=Path);a=p.parse_args();findings=[]
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);(root/'ESKD-altium-libraries').symlink_to(a.dist.resolve(),target_is_directory=True)
  class H(SimpleHTTPRequestHandler):
   def log_message(self,*a):pass
  srv=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(H,directory=str(root)));threading.Thread(target=srv.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{srv.server_port}/ESKD-altium-libraries/'
  with sync_playwright() as pw:
   br=pw.chromium.launch(executable_path=a.browser,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
   for fault_sim in ['absent','rejected']:
    for w,h in [(390,844),(1440,900)]:
     ctx=br.new_context(viewport={'width':w,'height':h},has_touch=w<600,is_mobile=w<600,locale='ru-RU');ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith((url,'blob:','data:','about:')) else route.abort());ctx.add_init_script("Object.defineProperty(Element.prototype,'requestFullscreen',{configurable:true,value:"+('undefined' if fault_sim=='absent' else "async function(){throw new DOMException('Denied by embed policy','NotAllowedError')}")+"});");page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
     for tab in ['footprint','3d']:
      page.goto(url+'#/component/VD0026?tab='+tab);scope='.footprint-view' if tab=='footprint' else '.model-pane';pane=page.locator(scope)
      if tab=='3d':pane.get_by_role('button',name='Открыть 3D').click();pane.locator('[data-state=ready] canvas').wait_for(timeout=90000)
      init=pane.get_by_role('button',name='На весь экран');init.click();modal=page.get_by_role('dialog');modal.wait_for();assert not page.evaluate('!!document.fullscreenElement');rect=modal.bounding_box();assert rect and all(abs(x-y)<1 for x,y in zip((rect['x'],rect['y'],rect['width'],rect['height']),(0,0,w,h))),(w,tab,rect)
      assert page.locator('#global-search').evaluate("el=>!!el.closest('[inert]')");# background is not accessible without leaving
      for _ in range(10):page.keyboard.press('Tab');assert modal.evaluate('m=>m.contains(document.activeElement)')
      page.keyboard.press('Escape');assert modal.count()==0;assert init.evaluate('e=>document.activeElement===e');assert not page.locator('[inert]').count();init.click();modal.get_by_role('button',name='Свернуть',exact=(tab=='3d')).click();assert modal.count()==0
      # Simulate browser Back/deep navigation while the local expanded state is open.
      init.click();page.evaluate("location.hash='#/all'");page.locator('.part-card').first.wait_for();assert not page.locator('[inert],.expanded-fallback').count();assert page.evaluate("document.documentElement.style.overflow!=='hidden'")
      findings.append({'width':w,'tab':tab,'nativeFullscreen':fault_sim,'expandedInsidePage':True,'keyboardAndButtonExit':True,'navigationCleanup':True})
     assert not errors,errors;ctx.close()
   br.close()
  srv.shutdown()
 if a.report:a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(findings,ensure_ascii=False,indent=2))
 print(f'PASS: {len(findings)} real viewer / viewport / API fallback combinations')
if __name__=='__main__':main()
