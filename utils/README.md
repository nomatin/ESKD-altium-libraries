# Component Browser Setup

1. Connect the libraries, open them in Altium at least once, then close Altium Designer.
2. From the library root, first run `.\utils\configure_component_browser.cmd -CheckOnly` in Windows PowerShell to check without writing to the registry. Then double-click `utils/configure_component_browser.cmd`.
3. Once setup completes successfully, open Altium.

The utility configures the visible columns for both the ESKD and IEC libraries. Python and administrator privileges are not required.

**Settings are backed up automatically before every change** to `Backup/ComponentBrowser/`. If the backup cannot be saved, no settings are changed. If applying the settings fails, the utility attempts to restore the previous settings; if that fails, use the saved backup.

**Restore:** close Altium and run `restore_component_browser.cmd` to restore the latest valid backup created before applying settings, for the current library location and matching Altium profile. To select another backup, drag its `settings.json` onto this CMD file. The current settings are also backed up before restoration. Restore must use the same library path and a matching local Altium profile. The actual GUI layout in your Altium installation should be checked after setup.

If more than one profile has the same priority, run `.\utils\configure_component_browser.cmd -CheckOnly -AltiumProfile "<installation GUID>"`, then repeat without `-CheckOnly` to apply. For a specific restore, run `.\utils\configure_component_browser.cmd -Restore "<path to settings.json>" -CheckOnly` to validate before writing; remove `-CheckOnly` to restore. The configure CMD passes arguments to the PowerShell script; the restore CMD accepts a backup path. `-NoPause` suppresses the prompt for unattended checks. See [column profile](../COMPONENT_BROWSER.md).

## Optional read-only review utilities

Python 3.10 or later is required for these QA tools. Install the dependencies into an optional virtual environment (recommended). From the repository root, with the intended Python interpreter active:

```sh
python -m pip install -r utils/requirements-qa.txt
python utils/validate_catalog.py
python utils/validate_pin_geometry.py .
python -m unittest discover -s utils/tests -v
```

The catalog validator checks cached fields/formulas, both databases' enabled tables and intrinsic mappings, physical paths and actual named OLE library records, SPICE subcircuit names/port order/macro values, paired ID/reference consistency and note reconstruction. The mutation tests verify that specific bad references, missing mappings, formula caches and netlist errors are rejected. This is a static preflight, not a native Altium or ACE placement test, electrical verification or DRC. Remote-only datasheets are reported explicitly.

The read-only pin-coordinate gate reads the paired SchLib binary pin records (including supported PinWideText), matches part/display-mode and pin identity, and checks exact electrical endpoints, direction and flags. Run it from the library root after every symbol change. Graphic-side anchor/length differences with unchanged electrical endpoints are reported as information; they do not justify hiding a pin inside artwork. Unrecognized sub-unit PinFrac data is a blocker until decoded and verified. Existing ESKD-only reserves are listed, not treated as identical pairs. For those in the catalog, also run the catalog validator. Use `--json report.json` for evidence.

On Bash or Windows Command Prompt (cmd.exe), `python -X utf8 utils/datasheet_manifest.py > manifest-review.csv` generates a candidate source inventory (pdfinfo optional). Review it before replacing `Datasheets/SOURCES.csv`. In Windows PowerShell 5.1, direct redirection uses a different encoding; use cmd.exe for this command instead. No external network or registry writes are performed by these scripts (dependency installation can access package repositories).

## Prepare a local installation

After installing the Python dependencies above, on a copy of the complete library use the actual Windows library path. The destination directory must not already exist. For example, from the library root:

```powershell
python utils/prepare_local_catalog.py --windows-root "D:\Altium\MY_LIB" --output prepared-catalog
```

This stages two XLSX files and two DbLibs in a new directory, re-targeting the existing local datasheet/help links and connection strings. All cached/formula values except the intended path fields must remain equal; original files are untouched. Internet links remain unchanged. Review the report, back up your installation, then replace the four files in the library root with the prepared copies (they need their original filenames and relative library folders). Do not install the DbLib directly in the staging subdirectory. Native Altium/ACE use must still be checked in the actual installation. Re-run after updating the repository.

## KiCad DRC regression gate

[DRC gate](drc_gate/README.md) runs a separate, read-only 2L/4L fixture on every footprint. The reviewed baseline includes known process/intentional exceptions; a passing gate means no new unapproved findings against that baseline, not a clean production PCB. Keep all raw evidence and source hashes when reviewing changes.
