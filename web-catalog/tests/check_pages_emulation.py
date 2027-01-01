#!/usr/bin/env python3
"""Actual Chromium verification of the off-site model artifact at a Pages subpath."""
from __future__ import annotations
import argparse, functools, io, json, os, threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote
from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass


def run(root, browser_path=None, screenshots=None, dynamic=False):
    site=root/'ESKD-altium-libraries'
    catalog=json.loads((site/'data/catalog.json').read_text()); models=json.loads((site/'data/models.json').read_text())
    cards={c['id']:c for c in catalog['cards']}
    if dynamic:
        # The production smoke does not depend on a particular library ID surviving future edits.
        candidates=[]
        for entry in catalog['entries']:
            record=models['footprints'][cards[entry['cardId']]['footprintId']]
            bodies=record.get('models',[])
            if record.get('status')=='ready' and record.get('previewStatus')=='ready' and bodies and entry.get('mpn') and all(b.get('localUrl','').startswith('../catalog-assets/') and b.get('brep',{}).get('status')=='valid' for b in bodies):
                candidates.append((sum((root/'catalog-assets'/b['localUrl'].split('/')[-1]).stat().st_size for b in bodies),entry['id'],entry['mpn']))
        if not candidates:raise AssertionError('No valid local STEP candidate for live integration smoke')
        # Prefer mid-sized geometry so rotation is visible, not a featureless microscopic part.
        candidates.sort();_,component,heading=candidates[len(candidates)//2]
    else:
        component,heading='XS0110','USB4216-03-A'

    server = ThreadingHTTPServer(("127.0.0.1",0), functools.partial(Quiet,directory=str(root)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    origin=f"http://127.0.0.1:{server.server_port}"
    url=origin+"/ESKD-altium-libraries/"
    results={}
    try:
        with sync_playwright() as pw:
            kw={"headless":True,"args":["--no-sandbox","--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]}
            if browser_path:kw["executable_path"]=browser_path
            browser=pw.chromium.launch(**kw)
            page=browser.new_page(viewport={"width":1440,"height":960})
            requests=[];errors=[];external=[]
            page.on("request",lambda req:requests.append(req.url))
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("response",lambda r:errors.append(f"{r.status} {r.url}") if r.status>=400 else None)
            def route(r):
                u=r.request.url
                if u.startswith(origin+"/") or u.startswith(("data:","blob:","about:")):r.continue_()
                else:external.append(u);r.abort()
            page.route("**/*",route)
            page.goto(url+"#/all",wait_until="networkidle")
            page.get_by_role("heading",name="Каталог компонентов",exact=True).wait_for()
            assert not any(".step.gz" in x or ".wasm" in x for x in requests),"eager model download"
            results["initialNoModelDownload"]=True
            # An actual native model. The step payload must come from the separate asset mount.
            results["componentTested"]=component
            page.goto(url+"#/component/"+quote(component)+"?tab=3d",wait_until="networkidle")
            page.get_by_role("heading",name=heading,exact=True).wait_for()
            page.get_by_role("button",name="Открыть 3D",exact=True).click()
            pane=page.locator(".step-viewer[data-state=ready]");pane.wait_for(timeout=90000)
            canvas=pane.locator("canvas");assert canvas.is_visible()
            transferred=[x for x in requests if ".step.gz" in x]
            assert len(transferred)>0 and all("/catalog-assets/" in u for u in transferred),transferred
            results["separateStepRequests"]=len(transferred)
            bb=canvas.bounding_box();x=bb["x"]+bb["width"]*.53;y=bb["y"]+bb["height"]*.51
            before=Image.open(io.BytesIO(canvas.screenshot())).convert("RGB")
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+92,y+30,steps=6);page.mouse.up()
            page.wait_for_timeout(150)
            after=Image.open(io.BytesIO(canvas.screenshot())).convert("RGB")
            delta=sum(ImageStat.Stat(ImageChops.difference(before,after)).mean)/3
            if delta<1:raise AssertionError(f"3D orbit did not change image: {delta}")
            results["orbitMeanRgbDifference"]=round(delta,3)
            if screenshots:
                screenshots.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(screenshots/"emulated-pages-real-step.png"))
            # Reopen through the tab navigation: physical data stay cached.
            page.get_by_role("link",name="Футпринт",exact=True).click()
            page.locator(".footprint-view .drawing-stage>svg").wait_for()
            page.get_by_role("link",name="3D-модель",exact=True).click()
            page.get_by_role("button",name="Открыть 3D",exact=True).click()
            pane.wait_for(timeout=90000)
            assert len([x for x in requests if ".step.gz" in x])==len(transferred),"duplicate download"
            results["reopenCached"]=True
            assert not external,external
            assert not errors,errors
            results["externalRequests"]=0;results["errors"]=0
            browser.close()
    finally:server.shutdown();server.server_close();thread.join()
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--browser",default=os.getenv("CHROMIUM_BIN"))
    parser.add_argument("--screenshots",type=Path)
    parser.add_argument("--json",type=Path)
    parser.add_argument("--dynamic",action="store_true",help="Select a valid current source model instead of the snapshot USB fixture")
    a=parser.parse_args()
    results=run(a.root.resolve(),a.browser,a.screenshots,dynamic=a.dynamic)
    if a.json:a.json.write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2))


if __name__=="__main__":main()
