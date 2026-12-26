# Component Browser Setup

1. Close Altium Designer.
2. Double-click `configure_component_browser.cmd`.
3. Once setup completes successfully, open Altium.

The utility configures the visible columns for both the ESKD and IEC libraries. Python and administrator privileges are not required.

**Settings are backed up automatically before every change** to `Backup/ComponentBrowser/`. If the backup cannot be saved, no settings are changed. If applying the settings fails, the previous settings are restored automatically.

**Restore:** close Altium and run `restore_component_browser.cmd` to restore the latest backup created before applying settings. To select another backup, drag its `settings.json` onto this CMD file. The current settings are also backed up before restoration.

## Optional read-only review utilities

From the repository root:

```sh
python -m pip install -r utils/requirements-qa.txt
python utils/validate_catalog.py
python -m unittest discover -s utils/tests -v
```

The catalog validator checks cached fields/formulas, both databases' enabled tables and intrinsic mappings, physical paths and actual named OLE library records, SPICE subcircuit names/port order/macro values, paired ID/reference consistency and note reconstruction. The mutation tests verify that specific bad references, missing mappings, formula caches and netlist errors are rejected. This is a static preflight, not a native Altium or ACE placement test, electrical verification or DRC. Remote-only datasheets are reported explicitly.

`python utils/datasheet_manifest.py > Datasheets/SOURCES.csv` regenerates the source inventory (pdfinfo optional). No external network or registry writes are performed by these tools.

## Prepare a local installation

On a copy of the complete library, use the actual Windows library path:

```powershell
python utils/prepare_local_catalog.py --windows-root "D:\Altium\MY_LIB" --output prepared-catalog
```

This stages two XLSX files and two DbLibs in a new directory, re-targeting the existing local datasheet/help links and connection strings. All cached/formula values except the intended path fields must remain equal; original files are untouched. Internet links remain unchanged. Review the report, back up your installation, then replace the four files in the library root with the prepared copies (they need their original filenames and relative library folders). Do not install the DbLib directly in the staging subdirectory. Native Altium/ACE use must still be checked in the actual installation. Re-run after updating the repository.

## KiCad DRC regression gate

[DRC gate](drc_gate/README.md) runs a separate, read-only 2L/4L fixture on every footprint. The reviewed baseline includes known process/intentional exceptions; a passing gate means no new findings, not a clean production PCB. Keep all raw evidence and source hashes when reviewing changes.
