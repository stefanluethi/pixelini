# Third-party files

Unmodified copies from https://github.com/SiliconLabs/gecko_sdk, tag `gsdk_4.4`:

- `efm32pg12b/`: `platform/Device/SiliconLabs/EFM32PG12B` (device headers, startup, linker script)
- `efr32bg22/`: `platform/Device/SiliconLabs/EFR32BG22` (the same for the chip on our own board)
- `cmsis/`: `platform/CMSIS/Core/Include` (Arm CMSIS-Core, Apache-2.0)

Licenses are stated in each file's header.
- `emlib/`: `platform/emlib` and a few headers from `platform/common/inc`. On the STK it is only
  used for power setup, where the vendor code contains workarounds for chip errata; on the BG22 for all
  peripherals.
