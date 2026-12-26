# Final DRC: независимая проверка после исправлений

> **Архив исторического DRC (цикл 1).** Результаты и SHA сохранены для воспроизводимости исходного снимка. Текущее состояние: [индекс QA](README.md), [цикл 3](cycle3/REVIEW.md), [цикл 4](cycle4/ACCEPTANCE.md).

KiCad 10.0.8, Altium importer read-only, JLCPCB Standard FR4/1oz/green; 2 и 4 слоя. Frozen snapshot из fixes, 25 PcbLib +2 XLSX; SHA256 всех 27 файлов в final/source_sha256.json повторно совпали с актуальными fixes. Обе книги 2003 ID, 444 одинаковых активных ссылки. 291 RC0603 +291 RC0805 переведены на новые Yageo land. CP2102N-JLC alternate не назначен автоматически. Файлы источника не менялись, Altium/MixedSim не запускались.

| PCB fixture | refs | pads | raw KiCad DRC | cross-footprint |
|---|---:|---:|---:|---:|
| active 2L |444|9174|265|0|
| active 4L |444|9174|263|0|
| unused 2L |344|2639|708|0|
| unused 4L |344|2639|674|0|

Итого 788 footprint в финальной версии, импортировано 788/788, 0 import failures. Board fixture unconnected ignored intentionally, no routed layout. No board-edge errors for outer test rectangle; actual midmount cutout/board thickness/edge clearance must be validated on production PCB.

## Активные: фактические улучшения

| Проверка | Baseline | Final |
|---|---:|---:|
| Raw KiCad DRC 2L |482|265|
| Raw KiCad DRC 4L |480|263|
| Raw copper clearance |8|0|
| Raw silk clipped by mask |199|0|
| Silk-to-actual-open-mask <.15 mm |739|0|
| Silk line width <.15 mm |6051|0 (16668 graphic primitives screened; nonzero strokes only)|
| SMD missing paste layer |331|0|
| SMD on both copper sides |331|0|
| Diff-net SMD/SMD gap <.15 mm |0|0|
| Mask bridges diff-net |32|24|

## Весь residual активных, не объявлять «нулевой DRC»

- **199 raw marker padstack** у CONNFLY PTH: отрицательный paste margin специально исключает трафарет; не дефект электрической/сверлильной геометрии, marker output capped.
- **34 /32 annular (2L/4L)** GCT USB4085/4920 each 16 pads: Ø.65/Ø.40 drill → ring .125mm, exact source; 2L .18 ring при .85 pitch mathematically conflicts .10mm gap (Ø.76 needed vs max .75). USB4720 2 pads Ø.80/Ø.50 ring .15mm (2L only). 4L alternative for 4085/4920 with Ø.70 could qualify only as separately verified deviation; do not silently change supplier drawing.
- **8 hole clearance:** USB4105/4106 .1751mm, USB4110 .1733mm, USB4800 .1100mm, 2 each. Manufacturer mounting geometry; JLC .20 NPTH-to-track used also as conservative pad clearance. Confirm fabrication assembly route.
- **24 solder mask bridges** adjacent numbered CP2102N-A02-GQFN24_DS15 perimeter pads (not EP) due exact manufacturer NSMD expansion+.06, straight .080mm/corner .056mm mask gap. Unmapped optional JLC variant .03 expansion has independent polygon min mask gap .11678mm and 0 diff-net bridge; retains copper, paste, EP. Requires fab/assembler approval since datasheet ≥.06 mm.
- Supplemental **28 gaps** same 24 CP different-net plus 3 intentional overlapping EP same-net and 1 ST-SOT89 same-net.
- Supplemental **8 NPTH slots <1mm** AMASS XT60PT F/M (4), GCT USB4120/4220/4145/4235 (4), and **10 PTH slot length <2×width** GCT USB4120/4145/4235. These require explicit manufacturing acceptance or different process; do not resize mounting geometry.
- Supplemental **8 empty paste margins** 3 CP EP (4 separate physical paste apertures), 2 NetTie and 3 Testpoint intentional. **2 NetTie no mask layer** intentional covered link. No new active fabrication blocker beyond documented source/process incompatibilities.

Unused boards include generic alternatives, archived original suppliers, experimental footprints with intentional embedded copper not mapped to nets, legacy NPTH zero-copper pads and layer-specific shapes; do not present counts as released-catalog defects. Full named classification group counts in final/groups.csv, raw JSON and inventories. Additional optional CP variant directly tested on targeted board pass3/qa/smd_final_drc/ (only intentional EP paste marker).

Final reserved-only re-freeze after SOIC16+KPJX+5 archival originals: active unchanged; KPJX-4S-S corrected mounting holes and slots, 0 DRC/supplement flags on both complete unused fixture boards. SOIC16 model angle changes only, no pad/netlist regression. Restored source archives add 11 thin original vendor text-stroke markers intentionally; two KPJX silk-clipping marks removed. Combined unused clearance/short marker total unchanged (classification among the two varies between runs). Thus 708/674 unused totals vs 699/665 prior frozen reports retained in final_before_reserved_repairs/. No active catalog references to these seven changed sources/targets (shared THD/SMD libraries changed only unused target streams). Original archive designs are not normalized by house style.
