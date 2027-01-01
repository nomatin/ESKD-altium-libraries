#!/usr/bin/env python3
"""Real touch events in Chromium's mobile emulation: menu, layers and WebGL orbit.
Not a physical Android or iOS device/GPU test. No external requests permitted."""
from argparse import ArgumentParser
import functools,io,json,re,threading
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops,ImageStat
def check(dist,chrome):
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
    serv=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(dist.resolve())));t=threading.Thread(target=serv.serve_forever,daemon=True);t.start();origin=f'http://127.0.0.1:{serv.server_port}';errors=[]
    try:
        with sync_playwright() as pw:
            br=pw.chromium.launch(executable_path=str(chrome),args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            ctx=br.new_context(is_mobile=True,has_touch=True,viewport={'width':390,'height':844},device_scale_factor=1,locale='ru-RU')
            def guard(r):
                if urlsplit(r.request.url).netloc!=urlsplit(origin).netloc:errors.append('external request');return r.abort()
                r.continue_()
            ctx.route('**/*',guard);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('response',lambda r:errors.append('HTTP '+str(r.status)) if r.status>=400 else None)
            page.goto(origin+'/#/all');q=page.get_by_role('button',name=re.compile('Разделы и серии'));q.tap();assert page.get_by_role('dialog').is_visible();page.get_by_role('button',name='Закрыть меню').tap();assert not page.get_by_role('dialog').is_visible()
            page.goto(origin+'/#/component/XS0110?tab=footprint');svg=page.locator('.footprint-view .drawing-stage>svg');svg.wait_for();cu=page.get_by_role('checkbox',name='Слой: Медь · верх');cu.tap();assert not cu.is_checked() and svg.locator('[data-layer=top]').evaluate("(n)=>getComputedStyle(n).display")=='none'
            page.goto(origin+'/#/component/XS0110?tab=3d');page.get_by_role('button',name='Открыть 3D',exact=True).tap();pane=page.locator('.step-viewer[data-state=ready] canvas');pane.wait_for(timeout=90000);pane.scroll_into_view_if_needed();box=pane.bounding_box();x=box['x']+box['width']*.50;y=box['y']+box['height']*.52
            before=Image.open(io.BytesIO(pane.screenshot())).convert('RGB');cdp=ctx.new_cdp_session(page)
            def touch(what,points):cdp.send('Input.dispatchTouchEvent',{'type':what,'touchPoints':[{'x':a,'y':b,'radiusX':5,'radiusY':5,'force':1,'id':i} for i,(a,b) in enumerate(points)],'modifiers':0})
            touch('touchStart',[(x,y)])
            for j in range(1,9):touch('touchMove',[(x+j*7,y+j*2)])
            touch('touchEnd',[]);page.wait_for_timeout(150);after=Image.open(io.BytesIO(pane.screenshot())).convert('RGB')
            delta=sum(ImageStat.Stat(ImageChops.difference(before,after)).mean)/3;assert delta>.5,('one finger orbit did not change image',delta)
            touch('touchStart',[(x-24,y-6),(x+24,y+6)])
            for j in range(1,6):touch('touchMove',[(x-24-j*5,y-6-j),(x+24+j*5,y+6+j)])
            touch('touchEnd',[]);page.wait_for_timeout(150);zoomed=Image.open(io.BytesIO(pane.screenshot())).convert('RGB')
            zd=sum(ImageStat.Stat(ImageChops.difference(after,zoomed)).mean)/3;assert zd>.5,('two finger pinch did not change image',zd)
            assert page.evaluate('document.scrollingElement.scrollWidth <= innerWidth+1');assert not errors,errors;ctx.close();br.close()
            return {'result':'pass','viewport':[390,844],'touchMenu':True,'touchLayerToggle':'copper','actualStep':'USB4216-03-A','oneFingerRotationRgbDelta':round(delta,3),'twoFingerPinchRgbDelta':round(zd,3),'externalOrJavascriptOrHttpErrors':errors,'limits':'Chromium mobile device emulation using real CDP touch events; not a physical phone.'}
    finally:serv.shutdown();serv.server_close();t.join()
if __name__=='__main__':
    a=ArgumentParser(description=__doc__);a.add_argument('--out',type=Path,required=True);a.add_argument('--chromium',type=Path,required=True);x=a.parse_args();print(json.dumps(check(x.out,x.chromium),indent=2))
