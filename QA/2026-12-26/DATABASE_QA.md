# Final independent database QA (freeze)

> **Архив исторического ACE readback (цикл 1).** Результаты и SHA сохранены для воспроизводимости исходного снимка. Текущее состояние: [индекс QA](README.md), [цикл 3](cycle3/REVIEW.md), [цикл 4](cycle4/ACCEPTANCE.md).

Frozen SHA256:
- MY_LIB.xlsx: 4da50f604e33075586802b01b703e517309604740fea159fbf49eed3cf87f6ae
- MY_LIB_IEC.xlsx: 0fee0698cd8533b62f0c99a3159eb5a6f030f38e63122d87972ea3f50378fa53
- MY_LIB.DbLib: 21b8a493442f5299577729faadf916b84c2c7ea67e382926240877f491e28778
- MY_LIB_IEC.DbLib: 0f62ee0e8d623d10d98add7737f2724f0a0c0910fd00e795185e526ef3ceafd5
- utils/configure_component_browser.ps1: bf1a3c856a4b931f50977e094d5e0c060c62a39fb78fbc9155acc59dfe8ac4af

## Live ACE readback
Windows host with 64-bit Microsoft.ACE.OLEDB 12.0 and 16.0. Read-only mode, Excel 12.0 Xml;HDR=YES;IMEX=1. Exact frozen XLSX bytes transferred to scratch; SHA256 before/after matched. SELECT all columns from each of 14+14 sheets, compare SQL values against OOXML cached cell values, including blank cells and Unicode. Numeric source cells compared exact string or numerically (relative tolerance 1e-12 with absolute floor 1e-15); textual source cells exact equality. NotesFull excluded from ordinary comparison because intentionally unmapped (ACE still infers width 255 and truncates it), while concatenated Notes + Notes_2 compared to its original complete XML value.

| Provider | Workbook | Rows | Fields compared | Value mismatches | Missing/extra headers | Reconstructed notes, errors |
|---|---|---:|---:|---:|---:|---:|
| ACE 12.0 | ESKD | 2003 | 78119 | 0 | 0/0 | 492, 0 |
| ACE 12.0 | IEC | 2003 | 76117 | 0 | 0/0 | 492, 0 |
| ACE 16.0 | ESKD | 2003 | 78119 | 0 | 0/0 | 492, 0 |
| ACE 16.0 | IEC | 2003 | 76117 | 0 | 0/0 | 492, 0 |

Total 308,472 field comparisons, zero mismatches; 4006 IDs per provider, no ID differences. All 984 split texts exactly restored. Max chunk lengths 240 and 100.

Each workbook and provider successfully read 32 LDK CommentBase/Description, 590 rated working voltages (2 jumper rows blank), 13 DC and 20 VRRM values, 9 MOSFET 4.5 V test-bias values, 24 YXC C0=7 pF, 1170 resistor+capacitor revision values, 582 resistor /190 diode /9 transistor new footprint references.

ACE schema caveat: RatedWorkingVoltageAt70CV, ReverseRepetitivePeakV and ReverseDCVoltageMaxV were inferred as String/255 (numeric XML values read correctly; SQL numeric filter/sort semantics not established). RdsOnMaxOhm5VTestVgsAbsV inferred Double/8; CapacitanceRatingBasis String/255. Notes and Notes_2 String/255, NotesFull source String/255. No registry edits.

## Static independent review
- 199 diode/transistor footprint references per catalog match approved mapping CSV, plus 582 Yageo resistor references (291 RC0603 and 291 RC0805). Every referenced new footprint exists in physical PcbLib OLE and original footprints retained. No stale generic footprint reuse text among mapped rows; 118 proxy descriptions corrected.
- Original row IDs retained. Both catalogs 21 connector NotesFull DFM change IDs match; source max lengths 322 RU / 340 IEC, split rejoin pass.
- Source doc revision labels checked from printed PDF pages: YAGEO RC V.14 Nov14 2025, CC NP0 V.22 Nov25 2025, CC X7R V.27 Mar6 2026, Vishay WSK2512 doc30108 rev11-Dec-2023.
- Independently recomputed all 590 resistor rating fields per workbook; no discrepancies >1e-8 relative. 2 zero-ohm jumpers blank. Values 0.0316227766–150 V.
- 20 diode peak and 13 DC records per workbook correct as scheduled; seven ES1 DC fields blank. BSS84P VGS(th) signed min -2, max -1; other threshold values unchanged; capacitance basis matches original notes.
- All 28 component-browser configured categories/fields exist in respective XLSX headers.
- PowerShell language parser ParseFile latest exact script: 0 syntax errors. Script NOT executed; no registry/Altium/Excel UI or MixedSim launched.

No changes to frozen artifacts made during QA. Native Altium placement, schema parameter refresh and manufacturing remain outside this test.
