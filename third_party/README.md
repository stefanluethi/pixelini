# Third-party files

Unmodified copies from https://github.com/SiliconLabs/gecko_sdk, tag `gsdk_4.4`:

| Folder | From | Licence |
|---|---|---|
| `efm32pg12b/` | `platform/Device/SiliconLabs/EFM32PG12B` (device headers, startup, linker script) | Zlib; the startup file Apache-2.0 |
| `efr32bg22/` | `platform/Device/SiliconLabs/EFR32BG22` (the same for the chip on our own board) | Zlib; the startup file Apache-2.0 |
| `emlib/` | `platform/emlib` and a few headers from `platform/common/inc` | Zlib |
| `cmsis/` | `platform/CMSIS/Core/Include` (Arm CMSIS-Core) | Apache-2.0, see `cmsis/LICENSE.txt` |

The Apache-2.0 text in `cmsis/LICENSE.txt` also applies to the two startup files. Each file's header states its licence and copyright. On the STK emlib is only used for power setup, where the vendor
code contains workarounds for chip errata; on the BG22 for all peripherals.

The linker scripts in `firmware/port/` are altered copies of the vendor's (Zlib, marked in their first line).
