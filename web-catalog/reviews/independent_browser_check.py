#!/usr/bin/env python3
"""Real Chromium browser QA; no internet access, data substitutions, or publication.
Serves an existing complete dist under a Pages-style prefix on loopback. Failures
are reported by independent scenario, and screenshots (optional) record actual UI."""
import argparse, contextlib, functools, io, json, os, re, threading
from collections import Counter
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops,ImageStat
PREFIX='/ESKD-altium-libraries/'
def run(site,chrome,shots,timeout=12_000):
    data=json.loads((site/'data/catalog.json').read_text());g=json.loads((site/'data/graphics.json').read_text());models=json.loads((site/'data/models.json').read_text())
    entries={e['id']:e for e in data['entries']};cards={e['id']:e for e in data['cards']}
    class Static(SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            if not self.path.startswith(PREFIX):self.send_error(404);return
            self.path='/'+self.path[len(PREFIX):];return super().do_GET()
    server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Static,directory=str(site.resolve())));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'+PREFIX
    good=[];bad=[];limits=[];facts={};requests=[]; errors=[];blocked=[]
    if shots:shots.mkdir(exist_ok=True,parents=True)
    def snap(p,name):
        if shots:p.screenshot(path=str(shots/(name+'.png')))
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(chrome),args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            ctx=browser.new_context(viewport={'width':1440,'height':1000},locale='ru-RU');ctx.set_default_timeout(timeout)
            def guard(r):
                if urlsplit(r.request.url).netloc!=urlsplit(base).netloc:blocked.append(r.request.url.split('?')[0]);return r.abort()
                r.continue_()
            ctx.route('**/*',guard);page=ctx.new_page();page.on('pageerror',lambda e: errors.append(str(e)))
            page.on('request',lambda r:requests.append(r.url));page.on('response',lambda r:errors.append(str(r.status)+' '+urlsplit(r.url).path) if r.status>=400 else None)
            go=lambda route:page.goto(base+route)
            def test(name,fn):
                try:fn();good.append(name)
                except Exception as exc:bad.append([name,(str(exc).strip() or type(exc).__name__)[:420]])
            def heading(txt):page.get_by_role('heading',name=txt,exact=True).first.wait_for()
            def has(locator):locator.first.wait_for()
            def home():
                go('#/all');heading('Каталог компонентов');has(page.locator('article.part-card img'));page.wait_for_load_state('networkidle')
                assert page.locator('article.part-card').count()>0
                assert not any(re.search(r'(?:\.step(?:\.gz)?|\.wasm|/boards/|/previews/)',u) for u in requests),'Model payload on initial load'
                facts['firstViewNetworkRequests']=len(set(requests))
                facts['firstViewTransferBytes']=page.evaluate("performance.getEntriesByType('resource').reduce((s,e)=>s+e.transferSize,0)")
                snap(page,'review-desktop')
            test('Initial Pages subpath, actual photos, no STEP/WASM eager load',home)
            def exact():
                go('#/all');page.locator('#q').fill('VD0025');page.locator('#global-search').press('Enter')
                a=page.get_by_role('link',name=re.compile(r'BAT54A.*VD0025'));has(a);href=page.url
                a.click();heading('BAT54A'); assert page.locator('.component-id').inner_text()=='VD0025'
                page.go_back();has(page.get_by_role('link',name=re.compile('BAT54A')));assert page.url==href
            test('Exact variant, forward and Back to search result',exact)
            def aliases():
                go('#/all?q=Schottky_CA_123');has(page.locator('article.part-card'));assert 'BAT54A' in page.locator('article.part-card').first.inner_text()
                go('#/all?q=Capacitor');has(page.locator('article.part-card'));assert 'Конденсаторы' in page.locator('article.part-card').first.inner_text()
            test('Find by both English IEC and native SchLib ref',aliases)
            def grouping():
                go('#/categories');heading('Разделы библиотеки');a=page.locator('.category-card');assert a.count()==14;assert 'Разъёмы' in a.last.inner_text()
                go('#/series');heading('Серии компонентов');assert page.locator('.series-row').count()==sum(len(s['series']) for s in data['categories'])
                card=next(x for x in cards.values() if len(x['seriesIds'])>1)
                sid=next(s for s in card['seriesIds'] if s!=card['seriesId']);group=[i for i in card['entryIds'] if entries[i]['seriesId']==sid]
                go('#/geometry/'+card['id']+'?sid='+sid);heading('Варианты компонента')
                displayed=[a.split('/')[-1] for a in page.locator('.parts-table tbody a').evaluate_all("(xs)=>xs.map(x=>x.getAttribute('href'))")]
                assert displayed and all(i in group for i in displayed),f'variants leaking between two series: {displayed[:3]}'
            test('All sections/series and cross-series geometry variant scope',grouping)
            def pagination_all():
                expected_ids=set(entries);expected_geometry=set(cards);totals={}
                # Follow the public pager, don't assume a page size. Preserve
                # duplicate MPN parts as distinct physical IDs; one visible card
                # per actual triple of ESKD/IEC/footprint sources.
                for root,selector,target in [('#/all?view=table','.parts-table tbody a',expected_ids),('#/all','article.part-card a.card-hit',expected_geometry)]:
                    go(root);heading('Каталог компонентов');has(page.locator(selector))
                    seen=[];steps=0
                    while True:
                        current=page.locator('.pager-controls a[aria-current=page]');num=int(current.inner_text());assert num==steps+1
                        ids=page.locator(selector).evaluate_all("(as)=>as.map(a=>a.getAttribute('href').split('/').pop())")
                        assert ids and all(i in entries for i in ids),'unknown or inaccessible item'
                        seen.extend(ids if root.endswith('table') else [entries[i]['cardId'] for i in ids]);steps+=1
                        nextlink=page.locator('.pager-controls a').last; label=nextlink.get_attribute('aria-label')
                        if label!='Страница '+str(num+1):break
                        nextlink.click();page.wait_for_function("(n)=>document.querySelector('.pager-controls a[aria-current=page]')?.textContent===String(n)",arg=num+1)
                    assert len(seen)==len(target) and set(seen)==target,(steps,len(seen),len(set(seen)),len(target))
                    totals['table' if root.endswith('table') else 'geometries']={'reachableItems':len(seen),'pagesTraversed':steps}
                facts['catalogNavigationCoverage']=totals
            test('Every actual ID and unique geometry is reachable from catalog pagination',pagination_all)
            def drawings():
                go('#/component/VD0025');heading('BAT54A');page.locator('.drawing-stage svg[role=img]').first.wait_for();has(page.locator('.symbol-pair .symbol-pane').nth(1).locator('svg[role=img]'))
                assert set(page.locator('.symbol-pair h3').all_text_contents())=={'ЕСКД','IEC'}
                go('#/component/XS0110?tab=footprint');heading(entries['XS0110']['mpn']);svg=page.locator('.footprint-view .drawing-stage>svg');has(svg)
                label=page.get_by_role('checkbox',name='Слой: Медь · верх'); assert label.is_checked()
                b0=svg.get_attribute('viewBox');label.uncheck();assert svg.locator('[data-layer=top]').evaluate("(n)=>getComputedStyle(n).display")=='none'
                label.check();assert svg.locator('[data-layer=top]').evaluate("(n)=>getComputedStyle(n).display")!='none'
                stage=page.locator('.footprint-view .drawing-stage');stage.focus();stage.press('+');assert b0!=svg.get_attribute('viewBox')
                stage.press('Home');assert b0==svg.get_attribute('viewBox')
                snap(page,'review-footprint')
            test('Separate ESKD/IEC, inspected footprint layers, keyboard zoom/reset',drawings)
            def linked():
                go('#/component/VD0025');heading('BAT54A')
                sel='.symbol-pair .drawing-stage>svg';svgs=page.locator(sel);has(svgs.nth(1))
                has(page.get_by_text('Масштаб и сдвиг общие',exact=True))
                pair=lambda:svgs.evaluate_all("(ss)=>ss.map(s=>[s.getAttribute('viewBox'),s.getScreenCTM().a])")
                old=pair();left=page.locator('.symbol-pair .drawing-stage').first;left.focus();left.press('+');changed=pair()
                assert all(a[0]!=b[0] for a,b in zip(old,changed)) and abs(changed[0][1]-changed[1][1])<.0001,'both native views must zoom by the same real scale'
                left.press('ArrowRight');panned=pair();assert all(a[0]!=b[0] for a,b in zip(changed,panned))
                page.get_by_label('Связать виды').uncheck();solo=pair();left.press('+');switched=pair();assert switched[0][0]!=solo[0][0] and switched[1][0]==solo[1][0],'independent zoom should leave right SVG alone'
                page.get_by_label('Связать виды').check();page.get_by_role('button',name='Вписать оба').click();refit=pair();assert all(abs(a[1]-b[1])<.0001 for a,b in zip(refit,old))
            test('Dual symbol native coordinates: linked pan/zoom, unlinked mode, refit',linked)
            def seq():
                go('#/component/VD0025?tab=footprint');heading('BAT54A');has(page.locator('.footprint-view .drawing-stage>svg'))
                nextlink=page.get_by_role('link',name=re.compile('^Следующая позиция серии'));has(nextlink);href=nextlink.get_attribute('href')
                assert 'tab=footprint' in href;nextlink.click();has(page.locator('.footprint-view .drawing-stage>svg'))
                assert page.locator('.component-id').inner_text()!='VD0025' and page.url.endswith(href)
                prev=page.get_by_role('link',name=re.compile('^Предыдущая позиция серии'));assert 'VD0025' in prev.get_attribute('href');prev.click();heading('BAT54A')
                go('#/component/VD0025?tab=3d');cta=page.get_by_role('button',name='Открыть 3D',exact=True);has(cta);n=len([u for u in requests if '.step.gz' in u])
                nextlink.click();has(cta);assert len([u for u in requests if '.step.gz' in u])==n and not page.locator('.step-viewer').count(),'3D browsing must not eagerly consume a second STEP'
            test('Browse next/previous series part and preserve footprint/3D preview tabs',seq)
            def holes():
                go('#/component/XS0102?tab=footprint');svg=page.locator('.footprint-view .drawing-stage>svg');has(svg)
                ch=page.locator('.layer-choice input');assert ch.count()>=5
                for checkbox in ch.all():checkbox.set_checked(checkbox.get_attribute('aria-label')=='Слой: Отверстия')
                state=svg.evaluate("""s=>{const gs=[...s.querySelectorAll('[data-layer]')],d=gs.find(g=>g.dataset.layer==='drills'),id=d.getAttribute('clip-path').slice(5,-1);return {visible:gs.filter(g=>getComputedStyle(g).display!=='none').map(g=>g.dataset.layer),shapes:d.children.length,clip:s.querySelector('#'+id).children.length,labels:[...s.querySelectorAll('title')].filter(n=>n.textContent.includes('Площадка')&&n.textContent.includes('мм')).length}}""")
                assert state['visible']==['drills'] and state['shapes']==state['clip'] and state['shapes']>1 and state['labels']>=10,state
                facts['isolatedDrillShapesUSB4085']=state['shapes'];facts['padTooltipsUSB4085']=state['labels']
            test('Separate drill-only film, native clipped holes, pin-coordinate tooltips',holes)
            def props():
                go('#/component/C0003');heading(entries['C0003']['mpn']);s=page.locator('.properties');key=s.get_by_role('searchbox');has(key);key.fill('Description')
                assert 'Конденсатор' in s.inner_text()
                s.get_by_role('button',name='IEC').click();assert 'Capacitor' in s.inner_text()
                go('#/component/TP0001');assert page.locator('.component-id').inner_text()=='TP0001';assert page.locator('.inspector').get_by_text('Даташит не указан').count()
            test('Real per-standard properties and honest missing MPN/datasheet',props)
            def browser_states():
                go('#/component/no-such-id');has(page.get_by_text('Страница не найдена',exact=True))
                go('#/all?q=zzzzzz-abcd-000000');has(page.get_by_text('Ничего не найдено',exact=True))
                go('#/series/nonexistent');has(page.get_by_text('Страница не найдена',exact=True))
            test('Missing IDs, empty search and unknown series',browser_states)
            def mobile():
                page.set_viewport_size({'width':390,'height':844});go('#/all');heading('Каталог компонентов')
                assert page.evaluate('document.scrollingElement.scrollWidth <= innerWidth+1'),'horizontal overflow'
                page.get_by_role('button',name=re.compile('Разделы и серии')).click();dlg=page.get_by_role('dialog');assert dlg.is_visible();dlg.press('Escape');assert not dlg.is_visible()
                go('#/component/XS0110?tab=footprint');has(page.locator('.footprint-view .drawing-stage>svg'));assert page.evaluate('document.scrollingElement.scrollWidth <= innerWidth+1')
                snap(page,'review-mobile')
            test('390px layout, mobile Escape and footprint does not overflow',mobile)
            def real3d():
                page.set_viewport_size({'width':1440,'height':1000})
                go('#/component/XS0110?tab=3d');heading(entries['XS0110']['mpn']);page.get_by_role('button',name='Открыть 3D',exact=True).click()
                pane=page.locator('.step-viewer[data-state=ready]');pane.wait_for(timeout=90_000)
                canvas=pane.locator('canvas');assert canvas.is_visible(); bb=canvas.bounding_box();x=bb['x']+bb['width']*.52;y=bb['y']+bb['height']*.5
                before=Image.open(io.BytesIO(canvas.screenshot())).convert('RGB');page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+72,y+29,steps=6);page.mouse.up()
                page.wait_for_timeout(120);after=Image.open(io.BytesIO(canvas.screenshot())).convert('RGB')
                delta=sum(ImageStat.Stat(ImageChops.difference(before,after)).mean)/3;facts['orbitImageMeanDifference']=round(delta,3); assert delta>0.8,'drag should change 3D projection'
                facts['canvasSize']=[int(bb['width']),int(bb['height'])];snap(page,'review-real-step')
                first=len([u for u in requests if '.step.gz' in u]);go('#/component/XS0110?tab=footprint');has(page.locator('.footprint-view .drawing-stage>svg'))
                page.get_by_role('link',name='3D-модель',exact=True).click();page.get_by_role('button',name='Открыть 3D',exact=True).click()
                pane.wait_for(timeout=90000);second=len([u for u in requests if '.step.gz' in u]);assert first==second,'duplicate STEP download'
            test('Actual STEP load, orbit changes screenshot, no duplicate payload on reopen',real3d)
            def missing3d():
                eid=next(e['id'] for e in entries.values() if models['footprints'][cards[e['cardId']]['footprintId']]['representation']=='bare-footprint')
                go('#/component/'+eid+'?tab=3d');has(page.get_by_text('Образец платы без компонента',exact=True));assert not page.get_by_role('button',name='Открыть 3D',exact=True).count()
                facts['bareExample']=eid
            test('Bare coupon explicitly not presented as a missing-component STEP',missing3d)
            def represented():
                for rep,txt in [('native-extrusion','Объёмное тело Altium · без STEP'),('bare-footprint','Образец платы без компонента')]:
                    eid=next(e['id'] for e in entries.values() if models['footprints'][cards[e['cardId']]['footprintId']]['representation']==rep)
                    go('#/component/'+eid+'?tab=3d');has(page.get_by_text(txt,exact=True))
                    before=sum('.step.gz' in u for u in requests);pane=page.locator('.step-viewer[data-state=ready]')
                    page.get_by_role('button',name='Открыть образец платы' if rep=='bare-footprint' else 'Открыть 3D',exact=True).click();pane.wait_for(timeout=90000);assert pane.locator('canvas').is_visible()
                    assert before==sum('.step.gz' in u for u in requests),'native body or bare figure fetched a fabricated STEP'
                invalid=[e for e in entries.values() if any(mm.get('brep',{}).get('status')=='invalid' for mm in models['footprints'][cards[e['cardId']]['footprintId']]['models'])]
                if invalid:
                    e=invalid[0];go('#/component/'+e['id']+'?tab=3d');has(page.locator('.model-pane').get_by_text(re.compile('дефект B-Rep')))
                    facts['invalidBRepWarningID']=e['id']
            test('Native and bare 3D actually mount without fabricated STEP; source BRep defects visible',represented)
            def diagnostics():
                selectable=[] 
                for e in entries.values():
                    f=models['footprints'][cards[e['cardId']]['footprintId']]
                    for m0 in f['models']:
                        d=m0.get('brep',{}).get('diagnostics')
                        if d:selectable.append((e['id'],d,m0.get('brep',{}).get('status')))
                if not selectable:return
                choices=[('reader',lambda d:d['reader']['unresolvedReferenceMessages']>0,'неразрешённой ссылке'),('syntax',lambda d:d['syntax']['failures']>0,'синтаксических замечаниях'),('transfer',lambda d:d['transfer']['warnings']>0,'при преобразовании STEP')]
                due={}
                for kind,pick,wanted in choices:
                    ei,di,transferred=next(v for v in selectable if pick(v[1]) and v[2]=='valid')
                    go('#/component/'+ei+'?tab=3d');has(page.locator('.model-pane .asset-note').filter(has_text=wanted));has(page.get_by_role('button',name='Открыть 3D',exact=True))
                    assert 'дефект B-Rep' not in page.locator('.model-pane').inner_text(),'reader warning must not masquerade as an invalid BRep'
                    due[kind]=ei
                clean=next(v for v in selectable if v[1]['status']=='clear' and v[2]=='valid')[0];go('#/component/'+clean+'?tab=3d');has(page.get_by_role('button',name='Открыть 3D',exact=True))
                assert all('OCCT' not in t for t in page.locator('.model-pane .asset-note').all_text_contents())
                due['readClear']=clean;facts['actualVisibleDiagnosticExamples']=due
            if any(m.get('brep',{}).get('diagnostics') for f in models['footprints'].values() for m in f['models']):
                test('Real per-source CAD reader vs transfer vs BRep notices never block an otherwise renderable part',diagnostics)
            facts['httpOrJavascriptErrors']=errors[:12];facts['externalRequestsBlocked']=blocked
            if blocked or errors:bad.append(['network/page errors',str((errors,blocked))[:600]])
            browser.close()
    finally:server.shutdown();server.server_close();thread.join()
    return {'scenariosPassed':good,'findings':bad,'measured':facts}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--out',required=True,type=Path);a.add_argument('--chromium',required=True,type=Path);a.add_argument('--screens',type=Path);args=a.parse_args();res=run(args.out,args.chromium,args.screens);print(json.dumps(res,ensure_ascii=False,indent=2));raise SystemExit(bool(res['findings']))
