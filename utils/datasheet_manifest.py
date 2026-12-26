#!/usr/bin/env python3
"""Generate a read-only inventory of local PDFs and their catalogue associations.
Needs openpyxl; optional pdfinfo for PDF page counts. No network I/O.
Output CSV: python utils/datasheet_manifest.py > Datasheets/SOURCES.csv
"""
from pathlib import Path
import collections, csv, hashlib, subprocess, shutil, sys
import openpyxl
ROOT=Path(__file__).resolve().parents[1]
SUPPLEMENT_URLS={
    'Datasheets/TE_Connectivity/TE_BUCHANAN_1308389_EXCERPT.pdf':'https://datasheet.lcsc.com/datasheet/pdf/9528fcf223df0159f0da76a57587cbc2.pdf?productCode=C5526290',
    'Datasheets/Same_Sky/SJ1-251X-SMT_legacy.pdf':'https://datasheet.octopart.com/SJ1-2513-SMT-CUI-datasheet-15696617.pdf',
    'Datasheets/Same_Sky/SJ1-251X-SMT.pdf':'https://jp.sameskydevices.com/product/resource/sj1-251x-smt.pdf',
    'Datasheets/Same_Sky/MJ-3502.pdf':'https://www.sameskydevices.com/product/resource/mj-3502.pdf',
    'Datasheets/Same_Sky/PD-40S.pdf':'https://www.sameskydevices.com/product/resource/pd-40s.pdf',
    'Datasheets/TE_Connectivity/TE_284513.pdf':'https://xonstorage.z8.web.core.windows.net/pdf/teconnectivity_2845135_apr22_xonlink.pdf',
    'Datasheets/TE_Connectivity/AXICOM_P2_V23079.pdf':'https://datasheet.lcsc.com/datasheet/pdf/aa746e3026409154ff18b760d5d7695e.pdf?productCode=C23610944',
    'Datasheets/Analog_Devices/ADuM3160_RevC_HEStore.pdf':'https://www.hestore.eu/en/prod_getfile.php?id=19766',
    'Datasheets/YAGEO_Chip_Resistor_Mounting.pdf':'https://yageogroup.com/content/Resource%20Library/Product%20Guide-Catalog/yageo_PYu-R_Mount_10_19050818_343.pdf',
    'Datasheets/YXC/YSX321SL_alternative_family.pdf':'https://datasheet.lcsc.com/datasheet/pdf/a84bd8d530dd46e4b0f6d0ee59d8a89c.pdf',
    'Datasheets/Kycon/KPJX-4S-S.pdf':'https://www.kycon.com/Pub_Eng_Draw/KPJX-4S-S.pdf',
}
linked=collections.defaultdict(list)
w=openpyxl.load_workbook(ROOT/'MY_LIB.xlsx',read_only=True,data_only=True)
for sheet in w:
    it=sheet.values; h=next(it)
    for row in it:
        d=dict(zip(h,row))
        if not d.get('ID') or not d.get('Datasheet'): continue
        p=str(d['Datasheet']).replace('\\','/')
        if not p.startswith(('http://','https://')) and 'Datasheets/' in p:
            p=p[p.index('Datasheets/'):]
        linked[p].append(d)
w.close()
paths=sorted({p.relative_to(ROOT).as_posix() for p in (ROOT/'Datasheets').rglob('*.pdf')} | set(linked))
out=csv.writer(sys.stdout,lineterminator='\n')
out.writerow(['document','status','sha256','pages','catalogue_ids','catalogue_revisions','manufacturer_or_order_urls'])
for key in paths:
    p=ROOT/key; valid=p.is_file()
    if valid:
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        pages=''
        if shutil.which('pdfinfo'):
            res=subprocess.run(['pdfinfo',str(p)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
            pages=next((x.split(':',1)[1].strip() for x in res.stdout.decode('utf-8','replace').splitlines() if x.startswith('Pages:')),'')
        status='local_pdf_linked' if linked[key] else 'local_pdf_supplement'
    else:
        sha=pages=''
        status='remote_only' if key.startswith(('https://','http://')) else 'missing'
    rows=linked[key]
    urls=sorted({str(r[c]) for r in rows for c in ('ComponentLink1URL','ComponentLink2URL') if str(r.get(c) or '').startswith(('http://','https://'))})
    if key in SUPPLEMENT_URLS: urls=sorted(set(urls)|{SUPPLEMENT_URLS[key]})
    revs=sorted({str(r['DatasheetRevision']) for r in rows if r.get('DatasheetRevision')})
    out.writerow([key,status,sha,pages,';'.join(r['ID'] for r in rows),';'.join(revs),';'.join(urls)])
