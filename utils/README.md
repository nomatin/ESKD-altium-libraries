# Component Browser Setup

1. Close Altium Designer.
2. Double-click `configure_component_browser.cmd`.
3. Once setup completes successfully, open Altium.

The utility configures the visible columns for both the ESKD and IEC libraries. Python and administrator privileges are not required.

**Settings are backed up automatically before every change** to `Backup/ComponentBrowser/`. If the backup cannot be saved, no settings are changed. If applying the settings fails, the previous settings are restored automatically.

**Restore:** close Altium and run `restore_component_browser.cmd` to restore the latest backup created before applying settings. To select another backup, drag its `settings.json` onto this CMD file. The current settings are also backed up before restoration.

## Optional read-only review utilities

From the repository root, with Python and openpyxl installed: `python utils/validate_catalog.py` checks IDs, cached core fields, database mapping references and physical file paths, but does not parse the internal binary footprint/symbol references or replace ACE/Altium. `python utils/datasheet_manifest.py > Datasheets/SOURCES.csv` regenerates the source inventory (pdfinfo optional). No external network or registry writes are performed by these two tools.
