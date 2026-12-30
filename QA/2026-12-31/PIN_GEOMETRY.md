# IEC diode pin geometry / Геометрия электрических выводов

Base audited snapshot: `368dd92eefec98f7454f86bec47f9ab67a39708e`. Source correction: `8161ef74245e901273ee5305b7cddec471e163e7`. Only `Symbols/MY_LIB_Semiconductors_IEC.SchLib` changed in the source correction. SHA-256 after correction: `0f4a3a4d03d61ad839cec704717e1d3d1e37cfcbdb3bf7de760231f54b9ed594`.

The three common-node IEC symbols previously placed the electrical end directly on their internal connection graphic. The common external lead is now visible. The IEC diode artwork was revised in the actual SchLib, not covered up in a PDF. ESKD artwork is unchanged.

| IEC library reference | Part | Changed graphic-side pin anchors/lengths (mil) |
|---|---|---|
| Diode_CC_123 | BAV70 | None; all three PIN records byte-identical. |
| Schottky_CA_123 | BAT54A | Pin 3: x −40→−60, length 60→40. Hotspot remains (−100, 0). |
| Schottky_CC_123 | BAT54C | Pins 1/2: x −40→−70, length 60→30, hotspots remain (−100, ±50). Pin 3: x +40→+60, length 60→40, hotspot remains (+100, 0). |

All nine electrical connection points, directions, numbers and names match the corresponding ESKD symbols. All other pin bytes are unchanged. The two Schottky symbols retain open eight-point marks; the smallest calculated endpoint gap is 4.58 mil and diagonal clearance at the chosen rendered stroke is 4.497 mil. Two independent visual reviewers inspected the enlarged revised symbols and accepted them. Only three of sixteen OLE streams changed; the other thirteen are byte-identical. The source designator positions were placed below the artwork and the final portable renderer applied no automatic field displacement.

## Gate results

- 180 ESKD/IEC pairs (179 active, one reserve), 4,507 primary pin records and 4,238 alternate-mode pin records: zero differences in electrical coordinates, identities, directions or flags. The six informational graphical body/length differences comprise two pre-existing Kelvin resistor pin differences and four deliberate diode changes above.
- Independent comparison of all 438 source references / 15,010 pin records across the old and new snapshots: no electrical endpoint, name, number, part, mode, direction, pin electrical type or explicit symbol change.
- `python utils/validate_pin_geometry.py .`: PASS. The companion comparison against the generated catalog also covered all 454 unique cards.
- `python utils/validate_catalog.py`: both catalogs 2,003 rows, 1,581 SPICE associations, zero failures; unchanged warnings for the online-only ADuM3160 datasheet.
- `python -m unittest discover -s utils/tests -v`: 32/32 passed, including a deliberately moved hotspot (rejected) and graphically moved body with unchanged hotspot (accepted).
- Native Altium Desktop placement/compile remains a separate check; no Altium simulation, footprint or 3D change, repository push or public release.

**Правило:** для одного компонента электрическая точка подключения, направление и номер каждого вывода совпадают в ЕСКД и IEC. Графический конец и длина вывода могут отличаться при строго неизменной электрической точке. Независимый визуальный просмотр обязателен: совпадение координат само по себе не обнаруживает скрытый внутри графики вывод. Старшие/альтернативные графические режимы сравниваются с соответствующим режимом другой редакции. Проверка не реконструирует нераспознанные PinFrac; такие данные блокируют автоматическую приёмку.
