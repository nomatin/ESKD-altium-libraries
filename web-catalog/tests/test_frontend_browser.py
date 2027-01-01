#!/usr/bin/env python3
"""Local browser regression: functional navigation, exact nominals, source-scale comparison, layers, data previews.
Usage: python web-catalog/tests/test_frontend_browser.py --browser /path/to/chromium [--artifacts output/]
No external host, credentials or upload. Renders generated dist, never a fixture catalog.
"""
from __future__ import annotations
import argparse, contextlib, json, os, shutil, tempfile, threading, functools
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import quote, urlsplit
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--browser',default=os.getenv('CATALOG_BROWSER') or shutil.which('chromium'));a.add_argument('--dist',type=Path,default=ROOT/'dist');a.add_argument('--artifacts',type=Path);a.add_argument('--include-3d',action='store_true');a.add_argument('--emulation-root',type=Path,help='Test the independent Pages + catalog-assets split instead of dist');args=a.parse_args()
 dist=(args.emulation_root/'ESKD-altium-libraries').resolve() if args.emulation_root else args.dist.resolve();data=json.loads((dist/'data/catalog.json').read_text());entries={e['id']:e for e in data['entries']};cats=data['categories'];models=json.loads((dist/'data/models.json').read_text());graphics=json.loads((dist/'data/graphics.json').read_text());cards={c['id']:c for c in data['cards']};checks=[]
 def check(condition,description):assert condition,description;checks.append(description)
 with tempfile.TemporaryDirectory() as tmp:
  wp=Path(tmp)
  if args.emulation_root: wp=args.emulation_root.resolve()
  else: (wp/'ESKD-altium-libraries').symlink_to(dist,target_is_directory=True)
  class Handler(SimpleHTTPRequestHandler):
   def log_message(self,*a):pass
  handler=functools.partial(Handler,directory=str(wp));http=ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=http.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{http.server_port}/ESKD-altium-libraries/'
  with sync_playwright() as pw:
   br=pw.chromium.launch(executable_path=args.browser,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
   ctx=br.new_context(viewport={'width':1440,'height':900},locale='ru-RU',reduced_motion='reduce')
   p=ctx.new_page();p.set_default_timeout(12000);errors=[];external=[];requests=[]
   p.on('pageerror',lambda e:errors.append(str(e)))
   p.on('request',lambda r:requests.append(r.url))
   def solo(route):
    if route.request.url.startswith((base,base.replace('/ESKD-altium-libraries/','/catalog-assets/'),'blob:','data:','about:')):route.continue_()
    else:external.append(route.request.url);route.abort()
   ctx.route('**/*',solo)
   def old_view():
    return p.query_selector('#view > :first-child')
   def settled(old,hash_before,expected=None):
    # A click completes before the browser's hashchange event and draw().
    # Wait for the changed URL AND prior view detachment; reused CSS selectors
    # (h1, table, viewport) are NOT evidence that the new URL was rendered.
    if expected is not None:p.wait_for_function('(hash)=>location.hash===hash',arg=expected)
    else:p.wait_for_function('(hash)=>location.hash!==hash',arg=hash_before)
    after=p.evaluate('location.hash')
    if old is not None and after!=hash_before:
     p.wait_for_function('(previous)=>!previous.isConnected',arg=old)
    p.wait_for_function("document.querySelector('#view h1') || document.querySelector('#view .state strong')")
   def goto(route):
    target='#/'+route
    old=old_view();before=p.evaluate('location.hash')
    p.goto(base+target,wait_until='domcontentloaded')
    settled(old,before,target)
   def click_route(anchor):
    wanted=anchor.evaluate('(a)=>a.hash')
    old=old_view();before=p.evaluate('location.hash')
    anchor.click();settled(old,before,wanted)
   def select_route(selector,value):
    old=old_view();before=p.evaluate('location.hash')
    selector.select_option(value);settled(old,before)
   def back_route():
    old=old_view();before=p.evaluate('location.hash')
    p.go_back();settled(old,before)
   def screenshot(name):
    if args.artifacts:
     args.artifacts.mkdir(parents=True,exist_ok=True);p.screenshot(path=str(args.artifacts/(name+'.png')),animations='disabled')
   def getnums():
    return p.locator('.result-count').inner_text().replace('\u00a0','').replace('\u202f','').replace(' ','').split('·')[0]
   goto('all');p.wait_for_selector('.part-card img[src*="footprints"]')
   check(p.locator('.part-card').count()==18,'pagination: first 18 real geometry cards');check(getnums().startswith(str(len(entries))),'all entries count');check(p.locator('#desktop-nav .nav-item').count()>=len(cats)+3,'all sections and indexes reachable')
   check(p.locator('.part-card').first.locator('img').count()==2,'native symbol and footprint thumbnails');screenshot('catalog')
   click_route(p.get_by_role('link',name='Все позиции',exact=True));expect(p.locator('.parts-table tbody tr')).to_have_count(35);check(p.locator('.parts-table tbody tr').count()==35,'35 actual entries in positions table');click_route(p.get_by_role('link',name='Страница 2',exact=True).last);check('page=2' in p.url,'second page has durable URL')
   for term,expected in [('4,7кОм',4),('4k7',4),('4.7kOhm',4),('100nF',6),('100 нФ',6),('0,1 мкФ',6),('100n',6),('2×40',3),('2х40',3),('4k7 0805',2),('10k/0805',2)]:
    goto('all?view=table&q='+quote(term));expect(p.locator('.parts-table tbody tr')).to_have_count(expected);check(p.locator('.parts-table tbody tr').count()==expected,'search: '+term)
   goto('all?q=BAT54A');p.wait_for_selector('.part-title');click_route(p.locator('.card-hit').first);p.wait_for_selector('.visual-tabs');check('/component/VD0025' in p.url,'exact BAT54A → correct ID')
   p.locator('.source-details summary').click();hrefs=p.locator('.source-table a').evaluate_all("aa=>aa.map(a=>a.href)");check(all(v.startswith(data['build']['sourceBaseUrl']) for v in hrefs) and len(hrefs)>=3,'all native source files pinned to this commit');check(p.locator('.source-table a').first.inner_text()==entries['VD0025']['source']['eskd']['library'],'displayed native source path matches the database');
   back_route();p.wait_for_selector('.part-title');check(p.locator('#q').input_value()=='BAT54A','back: query restored')
   goto('all?view=table&q=100nF');p.wait_for_selector('.parts-table tbody tr');ids=[v.split('\n')[-1] for v in p.locator('.parts-table td:first-child a').all_inner_texts()];click_route(p.locator('.parts-table td:first-child a').first);click_route(p.get_by_role('link',name='Футпринт',exact=True));click_route(p.locator('.sequence a').last);p.wait_for_selector('.footprint-view');check('/component/'+ids[1] in p.url and 'tab=footprint' in p.url,'browse next filtered result with same viewer tab');click_route(p.locator('.back-results'));p.wait_for_selector('.parts-table');check('100nF' in p.url and p.locator('.parts-table tbody tr').count()==6,'one-click return to exact filtered results')
   goto('categories');check(p.locator('.category-card').count()==len(cats),'sections index complete')
   goto('series');check(p.locator('.series-row').count()==sum(len(c['series']) for c in cats),'series index complete')
   sid=entries['R0005']['seriesId'];goto('series/'+sid);check(p.locator('.parts-table th').all_inner_texts()[-3:-1]==['Допуск','Мощность'],'series default compares tolerance and power')
   p.get_by_text('Фильтры',exact=True).click();select_route(p.get_by_role('combobox',name='Корпус',exact=True),'0805');select_route(p.get_by_role('combobox',name='Сортировка',exact=True),'nominal');p.wait_for_selector('.parts-table');check('p=0805' in p.url and 'sort=nominal' in p.url,'filter+numeric sort share in URL')
   for id in ['VD0026','U0010']:
    goto('component/'+id);p.get_by_text('Масштаб и сдвиг общие',exact=True).wait_for()
    def physical():
     return p.locator('.symbol-pair .drawing-stage>svg').evaluate_all("""svgs=>svgs.map(s=>{const n=s.querySelector('g[id=scene]'),mat=n.getScreenCTM(),r=s.getBoundingClientRect();return [Math.hypot(mat.a,mat.b),mat.e-(r.x+r.width/2),mat.f-(r.y+r.height/2)]})""")
    A,B=physical();check(abs(A[0]-B[0])<1e-5 and abs(A[1]-B[1])<.03 and abs(A[2]-B[2])<.03,'native coordinates aligned horizontally+vertically: '+id)
    p.locator('.symbol-view').first.get_by_role('button',name='Увеличить',exact=True).click();C,D=physical();check(abs(C[0]/A[0]-1.35)<.00001 and abs(C[0]-D[0])<.00001,'linked zoom: '+id)
    p.locator('.symbol-view .drawing-stage').first.press('ArrowDown');P,Q=physical();check(abs(P[2]-Q[2])<.03 and abs(P[2]-C[2])>1,'linked pan: '+id)
    p.get_by_role('button',name='Вписать оба').click();E,F=physical();check(abs(E[0]-A[0])<1e-5,'shared fit restores native scale: '+id);screenshot('symbol-'+id)
    p.get_by_role('checkbox',name='Связать виды').uncheck();p.locator('.symbol-view').first.get_by_role('button',name='Увеличить',exact=True).click();G,H=physical();check(abs(G[0]-H[0])>.0001,'unlinked view independent: '+id)
    click_route(p.get_by_role('link',name='Футпринт',exact=True));p.wait_for_selector('.layer-choice');c=p.get_by_role('checkbox',name='Слой: Медь · верх');c.uncheck();check(not p.locator('.drawing-stage g[data-layer="top"]').is_visible(),'real copper group hides: '+id);c.check();check(p.locator('.drawing-stage g[data-layer="top"]').is_visible(),'real copper group returns: '+id)
    s=p.locator('.scale-bar').inner_text();p.locator('.footprint-view').get_by_role('button',name='Увеличить',exact=True).click();check('мм' in s and p.locator('.scale-bar').is_visible(),'physical scale bar: '+id)
   goto('component/XP0080');p.wait_for_selector('.symbol-pair .drawing-stage svg');modes=p.get_by_role('combobox',name='Режим УГО ЕСКД');check(modes.locator('option').count()>=2,'connector includes all display modes');modes.focus();p.keyboard.press('ArrowDown');check(modes.input_value()=='2' and modes.evaluate('(e)=>e===document.activeElement'),'keyboard keeps native display-mode selector focus');p.keyboard.press('ArrowUp');check(modes.input_value()=='1' and modes.evaluate('(e)=>e===document.activeElement'),'keyboard can reverse display mode without refocusing');modes.select_option(index=1);p.wait_for_function("document.querySelector('.symbol-view .drawing-stage >svg')!==null")
   goto('component/C0003?tab=3d');p.wait_for_selector('.model-stage');check(not any(s in u for u in requests for s in ['.step.gz','viewer3d.js','occt-import-js.wasm']),'no STEP/WASM/module fetch before explicit user action')
   check(p.locator('.file-download').count()>=1,'real original STEP link on preview');href=p.locator('.file-download').first.get_attribute('href');model=models['footprints'][cards[entries['C0003']['cardId']]['footprintId']]['models'][0]
   if model['source']['kind']=='repository-step':
    check(href==model['url'],'repository original URL is the exact manifest URL')
   else:
    check(href.endswith(model['sha256']+'.step.gz'),'embedded model original link is digest-named');check(p.request.head(href).ok,'embedded STEP download actually exists');check('(.gz)' in p.locator('.file-download').first.inner_text(),'compressed STEP is labelled')
    if args.emulation_root:check('/catalog-assets/' in href and '/ESKD-altium-libraries/' not in href,'STEP source file is outside the Pages tree')
   if args.include_3d:
    p.get_by_role('button',name='Открыть 3D',exact=True).click();p.wait_for_selector('.step-viewer[data-state=ready]',timeout=90000);check(p.locator('canvas').count()==1,'live WebGL drawing loaded')
    check(p.get_by_role('toolbar',name='Управление 3D').count()==1,'single 3D control bar');capture=p.get_by_role('button',name='На весь экран');capture.click();p.wait_for_function("document.fullscreenElement!==null || !!document.querySelector('.model-pane.expanded-fallback')");check(True,'interactive 3D fullscreen');capture=p.get_by_role('button',name='Свернуть',exact=True);capture.click();p.wait_for_function("!document.fullscreenElement && !document.querySelector('.model-pane.expanded-fallback')");screenshot('live-3d')
   bare=next(e for e in entries.values() if models['footprints'].get(cards[e['cardId']]['footprintId'],{}).get('representation')=='bare-footprint')
   goto('component/'+bare['id']+'?tab=3d');p.wait_for_selector('.model-stage');check(p.locator('.file-download').count()==0 and 'без компонента' in p.locator('.model-pane').inner_text(),'bare board not advertised as a model')
   native=next(e for e in entries.values() if models['footprints'].get(cards[e['cardId']]['footprintId'],{}).get('representation')=='native-extrusion');goto('component/'+native['id']+'?tab=3d');p.wait_for_selector('.model-stage');check('без STEP' in p.locator('.model-pane').inner_text() and p.locator('.file-download').count()==0,'native 3D body not misrepresented as STEP')
   p.set_viewport_size({'width':390,'height':844});goto('component/VD0025?tab=footprint');p.wait_for_selector('.layer-choice');check(p.evaluate('document.documentElement.scrollWidth===innerWidth'),'390px: no horizontal page overflow');p.get_by_role('button',name='Разделы и серии').click();check(p.locator('#mobile-nav').is_visible(),'mobile dialog reachable');p.keyboard.press('Escape');check(not p.locator('#mobile-nav').is_visible(),'mobile dialog Esc');screenshot('phone-footprint');before=p.url;click_route(p.locator('.sequence a').last);p.wait_for_selector('.footprint-view');check(p.url!=before and 'tab=footprint' in p.url,'390px: next position keeps footprint tab');back_route();p.wait_for_selector('.footprint-view');check(p.url==before,'390px: browser back returns to original component/tab')
   p.set_viewport_size({'width':320,'height':740});goto('series/'+sid);check(p.evaluate('document.documentElement.scrollWidth===innerWidth'),'320px: data table scroll stays in table container')
   goto('component/not-in-source');check(p.get_by_text('Страница не найдена',exact=True).count()>0,'unknown direct ID')
   check(not errors,'no JavaScript exceptions');check(not external,'no external network')
   br.close()
  http.shutdown()
 if args.artifacts:(args.artifacts/'results.json').write_text(json.dumps({'source':data['build']['commit'],'checks':checks,'with3D':args.include_3d,'pagesSplit':bool(args.emulation_root)},ensure_ascii=False,indent=2))
 print(f'PASS: {len(checks)} behavioral checks'+(' with actual STEP/WebGL' if args.include_3d else ''))
if __name__=='__main__':main()
