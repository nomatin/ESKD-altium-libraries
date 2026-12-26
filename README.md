# ESKD Altium Libraries

[Русская версия](README.ru.md)

Component library for **Altium Designer 24** with ESKD and IEC schematic symbols. Two linked database libraries let you choose the symbol style when placing a component.

| Standard | Connection file | Catalog | Catalog language |
|---|---|---|---|
| ESKD | `MY_LIB.DbLib` | `MY_LIB.xlsx` | Russian |
| IEC | `MY_LIB_IEC.DbLib` | `MY_LIB_IEC.xlsx` | English |

Both catalogs use the same catalog IDs and manufacturer part numbers (MPNs), where specified. A family-level catalog entry is not necessarily a complete orderable MPN. Each database has its own symbols and shares footprints, STEP/3D models, and SPICE models with the other.

## Library contents

In the audited revision dated December 26, 2026, each catalog contains **2,003 components**, of which **1,581 have a SPICE model linked**. The table counts each component once.

| Category | Components | SPICE coverage | Representative parts and series |
|---|---:|---:|---|
| Resistors | 592 | 592 / 592 (100%) | YAGEO RC, Vishay WSK2512 |
| Capacitors | 578 | 578 / 578 (100%) | YAGEO CC X7R, C0G (NP0) |
| Diodes | 235 | 235 / 235 (100%) | Vishay, Nexperia, Diotec, Yangjie |
| Connectors | 414 | 0 / 414 (0%) | GCT, CONNFLY, JST PH/XH, AMASS XT30/XT60/XT90 and MR30/MR60 (shared STEP references) |
| Ferrite beads | 78 | 78 / 78 (100%) | TDK, Murata |
| LEDs | 13 | 13 / 13 (100%) | Oasistek |
| ICs | 41 | 38 / 41 (93%) | CP2102N-A02-GQFN24, ISOW1432DFMR, USBLC6-2SC6, CDSOT23-SM712, 74HC1G08GW, TLV75533PDBVR, ADUM3160BRWZ, MCP3911A0-E/SS, STM32G0B1CBT6, LDK220, LDK320 |
| Transistors | 9 | 9 / 9 (100%) | Infineon 2N7002, BSS138N, BSS84P, BSS215P, BSS308PE, IRLML6244, IRLML0030, IRLML6344, IRLML0060 |
| Switches | 1 | 0 / 1 (0%) | CONNFLY DS1040-01RT |
| Test points | 3 | 0 / 3 (0%) | Pads with diameters of 1, 1.5, and 2 mm |
| Crystals | 25 | 25 / 25 (100%) | YXC YSX321SL |
| Modules | 1 | 1 / 1 (100%) | MORNSUN F0505XT-1WR3 |
| Inductors | 12 | 12 / 12 (100%) | TDK VLS3012HBX-N |
| Net ties | 1 | 0 / 1 (0%) | Two-net copper tie |
| **Total** | **2,003** | **1,581 / 2,003 (78.9%)** | |

Both workbooks contain component parameters. Local datasheets are in `Datasheets/`.

See [footprint and release rules](FOOTPRINT_RULES.md) for geometry, drawing verification, and the low-cost DFM profile. [Revision QA (2026-12-26)](QA/2026-12-26/README.md) records independent tests and remaining limitations. See [maintenance and release checklist](MAINTAINING.md) for catalog changes, release evidence and rights review.

## Installation

1. Install Git, Altium Designer 24 for Windows (64-bit), Microsoft Excel for editing and recalculating the workbooks, and a 64-bit Microsoft ACE OLE DB provider. For ESKD symbols, also install the **Altium GOST Type A** font.
2. Clone the repository and enter its directory.

   ```sh
   git clone --branch main https://github.com/nomatin/ESKD-altium-libraries.git
   cd ESKD-altium-libraries
   ```

   This is an example of cloning the published main branch; choose `dev` for the published development branch. **The following setup applies to the revision containing this README**: published branches may not include the new utilities and QA.

   To use the local audited revision delivered as a Git bundle, start with a separate clean clone of `dev` containing base commit `91531bd`. Run the following in that clone, replacing the path with the actual downloaded bundle path:

   ```sh
   git bundle verify "/path/to/audit.bundle"
   git fetch "/path/to/audit.bundle" audit-fixes-20261226:audit-fixes-20261226
   git switch audit-fixes-20261226
   git log -1 --oneline
   ```

   These commands do not push to GitHub. Do not force-update an existing local branch. Verify that `utils/prepare_local_catalog.py` exists and that the latest commit matches the delivered report before continuing. Keep the clean Git checkout separate from the working Altium installation.

3. Copy the complete library tree (excluding `.git`) into a separate Windows directory. Prepare both DbLib/XLSX pairs for the actual installation path with the [local-catalog preparation utility](utils/README.md#prepare-a-local-installation). It preserves formula caches. After manual workbook edits in Excel, press **Ctrl+Alt+F9**, save and close them.
4. Open each DbLib, verify the connection and install it via **Preferences → Data Management → File-based Libraries**. Install both DbLib files to access both symbol styles. In **Components**, select the appropriate database table and find the part by ID or MPN.

Keep the directory structure intact. Symbol, footprint, and SPICE model paths are relative to the DbLib file. Absolute links to local datasheets must also be updated when moving the library. See the [Altium setup guide](ALTIUM_SETUP.md) (Russian) for detailed steps, manual connection setup, and troubleshooting.

## Component display

For a convenient component selection view, use the setup utility in [utils](utils/): open the installed DbLibs in Altium at least once, close Altium Designer and run `configure_component_browser.cmd`. Python is not required, and the utility automatically backs up your settings before making changes. Use `.\utils\configure_component_browser.cmd -CheckOnly` to check the configuration without writing to the registry. See the [column profile](COMPONENT_BROWSER.md) (Russian).

## Updating

Close Excel and any library files open in Altium before updating. For a published branch with a configured upstream, run this command in the **clean Git checkout**, not the locally configured installation.

```sh
git pull --ff-only
```

For the local audit branch without an upstream, import a new bundle into a separate clean clone as above; `git pull` cannot retrieve unpublished commits.

Review the updated revision, make a new working copy, prepare the absolute paths again, verify the connection and install the new DbLibs instead of the old ones. Keep the previous installation for rollback; do not overwrite local edits or update placed components automatically. Content and QA status may differ between branches.

## SPICE

Both databases use the same models for all cataloged resistors, capacitors, diodes, LEDs, ferrite beads, and crystals, as well as nine transistors, 12 inductors, one module and 38 ICs. Independent datasheet behavioral models cover all 32 LDK220/LDK320 regulator positions in shared subcircuits ([regulator models](Simulation/Regulators/README.md)). The [74HC1G08GW](Simulation/Logic/MY_LIB_74HC1G08_DS.ckt) uses a simplified behavioral AND gate model at 25 °C. The ISOW1432DFMR uses a simplified functional model of its DC/DC converter, RS-485 interface, and GPIO.

Test results are documented for each group. A linked model is not a guarantee of full verification or suitability for arbitrary operating conditions. Some models have historical standalone MixedSim results. The TDK AT000 and Murata ferrite bead models were also compared with official manufacturer models in ngspice. These tests cover simulation. Placement through the DbLib interface is outside their scope.

Model documentation and results are available for [resistors](Simulation/Resistors/README.md), [capacitors](Simulation/Capacitors/README.md), [diodes](Simulation/Diodes/README.md), [LEDs](Simulation/LEDs/README.md), [crystals](Simulation/Crystals/README.md), [ISOW1432DFMR](Simulation/ISOW1432DFMR/README.md), [USBLC6-2SC6](Simulation/USBLC6-2SC6/README.md), [CDSOT23-SM712](Simulation/CDSOT23-SM712/README.md), and [TDK](Simulation/Ferrites/TDK/README.md) and [Murata](Simulation/Ferrites/Murata/README.md) ferrite beads, and [LDK220/LDK320](Simulation/Regulators/README.md) regulators. See also the [simulation assumptions](SIMULATION_ASSUMPTIONS.md). See also [inductors](Simulation/Inductors/README.md), [transistors](Simulation/Transistors/README.md), [logic](Simulation/Logic/README.md), [isolators](Simulation/Isolators/README.md), [modules](Simulation/Modules/README.md), and the [current reproducible ngspice checks](Simulation/Validation/README.md). Historical tests and reports are stored alongside the models, usually in `Tests/` or `tests/` and `Results/`.

## License

The author's original contributions are available under [CC BY-NC 4.0](LICENSE), which permits noncommercial use with attribution. Separate permission is required for commercial use of those contributions. Separately licensed KiCad library material retains CC BY-SA 4.0 and third-party assets remain subject to their applicable terms. The repository is not a blanket grant of redistribution rights: see the [third-party notices](THIRD_PARTY_NOTICES.md) and [release rights review](QA/2026-12-26/THIRD_PARTY_RELEASE_CHECK.md).
