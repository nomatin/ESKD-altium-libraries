# ESKD Altium Libraries

[Русская версия](README.ru.md) · [Component catalog](https://nomatin.github.io/ESKD-altium-libraries/)

A component library for Altium Designer 24 with ESKD (GOST) and IEC schematic symbols, shared PCB footprints, 3D models and SPICE models.

| Library | Altium file | Database |
| --- | --- | --- |
| ESKD (Russian) | `MY_LIB.DbLib` | `MY_LIB.xlsx` |
| IEC (English) | `MY_LIB_IEC.DbLib` | `MY_LIB_IEC.xlsx` |

Both databases use the same component IDs. Browse components, parameters, symbols, footprints and 3D models in the [online catalog](https://nomatin.github.io/ESKD-altium-libraries/).

## Getting started

1. Install Altium Designer 24 (64-bit), Microsoft Excel and 64-bit Microsoft ACE OLE DB. ESKD symbols require the Altium GOST Type A font.
2. Clone the library and keep a separate working copy for Altium.
3. Prepare the database paths and install one or both DbLib files in **Preferences → Data Management → File-based Libraries**.

See [installation and updates](docs/INSTALLATION.md) for the exact commands and configuration (Russian).

## Documentation

- [Component and footprint conventions](docs/LIBRARY_RULES.md)
- [Manufacturing exceptions](docs/DFM_EXCEPTIONS.md)
- [Maintenance and validation](docs/MAINTAINING.md)
- [SPICE models](Simulation/README.md)
- [Web catalog build](web-catalog/README.md)

Package geometry and model limits depend on the specific part; consult its datasheet before use.

## License

Original contributions: [CC BY-NC 4.0](LICENSE). Third-party CAD, datasheets and other materials retain their own terms; see [third-party notices](THIRD_PARTY_NOTICES.md).
