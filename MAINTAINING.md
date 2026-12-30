# Maintenance and release checklist / Сопровождение и выпуск

This checklist is for library maintainers, not a certificate of manufacturing readiness. It preserves the two linked catalogues and separates the technical check from rights clearance and production approval.

## Before editing

1. Work on a clean local branch from the intended `dev` commit; record the base SHA. Close Altium/Excel before editing library binaries. Keep local installation and project files outside the review checkout; see [local installation](ALTIUM_SETUP.md).
2. Record the full orderable MPN, manufacturer drawing and revision, the affected catalog IDs, symbol/footprint/model names and the source terms. If an exact part or drawing is unavailable, label a template as reserved; do not silently assign a generic or optional fabrication variant to the live catalog.
3. For an existing part, review the effects on both ESKD and IEC catalogues. Keep stable IDs, pin designators and existing model ports unless a documented correction explicitly requires a change. Check [naming rules](NAMING_RULES.md), [footprint rules](FOOTPRINT_RULES.md), [DFM exceptions](DFM_EXCEPTIONS.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

## Acceptance checks

Use the actual candidate checkout, not a working fixture with later overrides. Where a check cannot run, record the reason; do not report it as passed.

| Area | Evidence required |
|---|---|
| Catalog and links | Both cached workbooks and DbLib mappings, ID/MPN parity, actual symbol/footprint and simulation links; [catalog utilities](utils/README.md). Check the manifest against both catalogue associations; cover physical parts or document custom entries and remote-only sources. |
| Schematic and land pattern | Compare unique symbol/pinout and land pattern against the appropriate manufacturer drawing; family reuse only if dimensions, pinout, lead pitch and variant truly match. Inspect silk pin 1/polarity, mask/paste/Cu/drill, courtyard and 3D orientation. Check exact affected IDs. |
| ESKD/IEC electrical pin coordinates | Run `python utils/validate_pin_geometry.py .` before accepting a symbol edit. Matched editions must retain identical electrical endpoints, pin identities and directions in corresponding modes. Graphic-side pin anchors and lengths may differ only while the electrical endpoint stays fixed; inspect visible outward leads and diode/connector artwork separately. |
| DFM regression | Run the [KiCad gate](utils/drc_gate/README.md) with the reviewed profile and baseline; require no new findings or unexplained increases. Keep results and source hashes. A regression pass is not zero DRC. Confirm fabrication exceptions with the intended PCB/assembly process. |
| Simulation | Check model pin order, test conditions, units and approximation scope. Run relevant [external regressions](Simulation/Validation/README.md). Retain historical results with their snapshot and test-engine identity; do not present them as a new run. Native MixedSim is a separate optional test, never inferred from ngspice. |
| Windows/Altium | On a copy, verify ACE readback, open/install both DbLibs, place representative and changed parts, validate parameter refresh and ERC. Inspect native PCB placement, mechanical layers and actual CAM/3D/pick-and-place; synthetic KiCad fixtures cannot replace this. |
| Documentation | Check both README languages, runnable commands, relative links, source/revision, examples and counts against this exact commit. Historical numbers and hashes belong to their original snapshot. |
| Distribution | Review the [third-party notices](THIRD_PARTY_NOTICES.md) and original terms, including embedded assets and downloadable archives. Do not equate public availability or a source link with a redistribution grant. Do not publish a release or push a candidate while rights clearance is unresolved. |

## Review and handoff

- Use an independent reviewer; fix verified issues, rerun affected checks and record each completed cycle in its own local commit. Preserve original vendor exports and previous QA evidence. A baseline change requires explicit review; never regenerate it solely to conceal a newly introduced problem.
- Include the base commit, final commit, changed files, performed tests and unresolved conditions in the release notes or QA report. Keep large generated outputs out of the source tree where feasible, with a reproducible procedure and precise manifest. The [December 2026 QA index](QA/2026-12-26/README.md) is an example of a revision-specific record.
- Review existing boards on copies before updating library links or applying an ECO. Review deltas in copper, mask, paste, drills, legend, netlist and mechanical fit. Library edits do not automatically update all previously placed components.
- Merge, publish or push only after owner approval, technical acceptance and redistribution clearance for the actual release contents. Do not rewrite published history as part of routine maintenance.

**Кратко:** исходный SHA и точный MPN → сверка обоих каталогов, чертежей и прав → исправление → независимое ревью и повтор тестов → отдельный коммит → отдельная приёмка перед выпуском. Нативный Altium/CAM и фактическую посадку проверять отдельно; DRC в KiCad их не заменяет. При отсутствии права на распространение, точного чертежа или подтверждения производства статус остаётся ограниченным, а не «проверено полностью».
