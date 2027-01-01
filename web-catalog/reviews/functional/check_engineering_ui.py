#!/usr/bin/env python3
"""Independent engineering workflows, backed by Excel (not generated row counts).

Usage: python check_engineering_ui.py --repo /path/to/checkout --dist /path/to/dist
         --browser /path/to/chromium [--screen 390] [--strict]
Tests use a local HTTP server; never follow external links or mutate source.
Without --strict, observations are printed but do not make exploratory UI fail.
"""
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
from urllib.parse import quote

import openpyxl
from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def source_rows(repo, file):
    wb=openpyxl.load_workbook(repo/file,read_only=True,data_only=True)
    records={}
    try:
        for ws in wb:
            values=ws.values;hdr=next(values)
            for row in values:
                if row[0]:
                    records[row[0]]=dict(zip(hdr,row))
    finally:
        wb.close()
    return records


def verify(repo, dist, browser, viewport_width):
    es, ie = [source_rows(repo, filename) for filename in ("MY_LIB.xlsx","MY_LIB_IEC.xlsx")]
    cat=json.loads((dist/"data/catalog.json").read_text())
    entries={r["id"]:r for r in cat["entries"]}
    checks=[]; pageerrors=[]; requests=[]
    def record(label, ok, actual=None, expected=None, *, essential=True):
        checks.append({"check":label,"pass":bool(ok),"actual":actual,"expected":expected,"essential":essential})
    server=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(QuietHandler,directory=str(dist)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    # Use a realistic Pages-style path prefix in the E2E integration gate. This
    # workflow check uses root URL and focuses on engineering operations.
    base=f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=str(browser),headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            p=b.new_page(viewport={"width":viewport_width,"height":900})
            p.on("pageerror",lambda e:pageerrors.append(str(e)))
            p.on("request",lambda r:requests.append(r.url))
            def nav(fragment):
                p.goto(base+fragment)
                p.locator("#view h1").first.wait_for()
                p.wait_for_timeout(220)
            def search(q, expected, *, essential=True):
                nav("#/all?view=table&q="+quote(q))
                result=sorted(l.get_attribute("href").split("/")[-1] for l in p.locator(".parts-table tbody a[href*='/component/']").all())
                record("search: "+q, result==sorted(expected),result,sorted(expected),essential=essential)
            r10=[i for i,r in es.items()if r.get("Value")=="10k"and r.get("Package")=="0805"]
            q1=[i for i in r10 if "1%"in str(es[i]["Tolerance"])]
            c100=[i for i,r in es.items()if r.get("Value")=="100n"and r.get("Package")=="0805"]
            r1m=[i for i,r in es.items()if r.get("Value")=="1m"]
            qlist=[("10k 0805",r10),("RC 10k 0805",r10),("10k/0805",r10),
                   ("10 кОм 0805",r10),("10kΩ 0805",r10),("10kOhm 0805",r10),
                   ("10 кОм 0805 1%",q1),("100nF 0805",c100),("0,1мкФ 0805",c100),
                   ("100n 0805",c100),("1mΩ",r1m),("USB4216",["XS0110"]),("XS0110",["XS0110"])]
            for q, expected in qlist:
                search(q, expected)
            search("1m",r1m,essential=False)
            search("CONNFLY DS1021 2x06",[i for i,r in es.items()if r.get("MPN")=="DS1021"and "2X06"in r.get("Footprint Ref","").upper()])
            nav("#/all?q="+quote("10k 0805"))
            cards_containing_expected=p.locator(".part-card")
            record("shared resistor geometry",cards_containing_expected.count()==1,cards_containing_expected.count(),1)
            p.locator("a.variant-link").first.click(); p.locator("tbody tr").first.wait_for()
            ids=[a.get_attribute("href").split("/")[-1]for a in p.locator("tbody a").all()]
            variant_text=p.locator("tbody").inner_text()
            record("variant IDs keep query",sorted(ids)==sorted(r10),ids,r10)
            record("variant table compares tolerance",all(str(es[i]["Tolerance"])in variant_text for i in r10),variant_text,"±1% and ±5% visible")
            record("variant table compares power",all(str(es[i]["Power"])in variant_text for i in r10),variant_text,str(es[r10[0]]["Power"]),essential=False)
            def detail(id):
                nav("#/component/"+id); p.locator(".properties button",has_text="IEC").wait_for()
                return p.locator(".properties")
            props=detail("R0541")
            expected_keys=("ID","MPN","Value","Power","Voltage","Tolerance","Description","ESKD_value","Comment","Sim File")
            for label, src in (("ЕСКД",es),("IEC",ie)):
                props.get_by_role("button",name=label,exact=True).click()
                for d in props.locator("details").all():d.evaluate("el=>el.open=true")
                vals=dict(props.locator(".parameter-table .kv").evaluate_all('(rows)=>rows.map(r=>[r.querySelector("dt").title,r.querySelector("dd").innerText])'))
                actual={k:vals.get(k)for k in expected_keys}
                expected={k:(str(src["R0541"][k]) if src["R0541"].get(k) is not None else None)for k in expected_keys}
                if expected["Sim File"]:expected["Sim File"]=expected["Sim File"].replace("\\","/")
                record("R0541 "+label+" exact original properties",actual==expected,actual,expected)
            # Verify link targets, not internet reachability.
            props=detail("XS0001");p.locator(".source-details summary").click()
            srcbase=cat["build"]["sourceBaseUrl"]; r=es["XS0001"]
            local_sheet="Datasheets/"+str(r["Datasheet"]).replace("\\","/").split("/Datasheets/")[-1]
            urls={srcbase+quote(local_sheet,safe="/"),str(r["ComponentLink2URL"])}
            for raw in (es["XS0001"]["Library Path"],ie["XS0001"]["Library Path"],es["XS0001"]["Footprint Path"]):
                urls.add(srcbase+quote(raw.replace("\\","/"),safe="/"))
            actual={a.get_attribute("href") for a in p.locator("aside.inspector a[href],.source-details a[href]").all()}
            record("XS0001 exact pinned source and datasheet links",urls<=actual,sorted(actual),sorted(urls))
            props.get_by_role("searchbox").fill("ContactCount")
            vals=p.locator(".parameter-table dd").all_inner_texts()
            record("XS0001 property search ContactCount",vals==[str(r["ContactCount"])],vals,[str(r["ContactCount"])])
            nav("#/component/XS0001?tab=footprint")
            p.locator(".footprint-view").wait_for()
            # DFM condition and notes should be discoverable next to geometry.
            # Do not count the generic field browser down below as this feature.
            for d in p.locator(".component-areas details").all():
                d.evaluate("el=>el.open=true")
            text=p.locator(".component-areas").inner_text()
            record("XS0001 relevant DFM visible next to geometry","2,85 мм" in text and "0,173 мм" in text,
                   text[-1100:],"board edge 2,85 мм and NPTH gap ≈0,173 мм from NotesFull")
            detail("ZQ0001")
            href=es["ZQ0001"]["ComponentLink2URL"]
            mirror=p.locator("aside.inspector a").filter(has_text=re.compile("производител",re.I)).count()
            actual=[a.inner_text() for a in p.locator("aside.inspector a").all() if a.get_attribute("href")==href]
            record("ZQ0001 external mirror honesty",not mirror and bool(actual),actual,"not labeled manufacturer")
            e=entries["U0027"]
            nav("#/series/"+e["seriesId"])
            p.get_by_role("link",name="Геометрии",exact=True).click()
            p.locator("a.variant-link[href*='"+e["cardId"]+"']").click()
            p.locator("tbody tr").first.wait_for()
            got=sorted(a.get_attribute("href").split("/")[-1]for a in p.locator("tbody a").all())
            wanted=sorted(i for i,row in es.items() if str(row.get("MPN","")).startswith("LDK320") and row["Library Ref"]==es["U0027"]["Library Ref"] and row["Footprint Ref"]==es["U0027"]["Footprint Ref"])
            record("LDK320 restrict shared cards to series",got==wanted,got,wanted)
            detail("TP0001");actual=p.locator("h1").inner_text()
            record("test point without MPN",actual==es["TP0001"]["Value"],actual,es["TP0001"]["Value"])
            record("no JS page errors",not pageerrors,pageerrors,[])
            unexpected=[url for url in requests if not url.startswith((base,"data:","blob:"))]
            record("no external requests",not unexpected,unexpected[:10],[])
            b.close()
    except Exception as exc:
        record("test execution completed",False,type(exc).__name__+": "+str(exc),"complete")
    finally:
        server.shutdown();server.server_close()
    return {"revision":cat["build"]["commit"],"viewport":viewport_width,"checks":checks,"passed":sum(x["pass"]for x in checks),
            "failedEssential":sum(not x["pass"]and x["essential"]for x in checks),"failedOptional":sum(not x["pass"]and not x["essential"]for x in checks)}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--dist",type=Path,required=True)
    parser.add_argument("--browser",type=Path,required=True)
    parser.add_argument("--screen",type=int,default=1440)
    parser.add_argument("--strict",action="store_true")
    args=parser.parse_args()
    result=verify(args.repo,args.dist,args.browser,args.screen)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(1 if args.strict and result["failedEssential"] else 0)
