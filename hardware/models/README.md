# 3D models

The board refers to these files as `${KIPRJMOD}/models/NAME.step`, so the 3D view works without the
`kicad-library-3d` package.

**From the KiCad library** (package kicad-library-3d 10.0.9, unchanged). Licence: CC-BY-SA 4.0 with the KiCad
libraries exception, see <https://www.kicad.org/libraries/license/>.

- `R_0402_1005Metric`, `C_0201_0603Metric`, `C_0402_1005Metric`, `C_0603_1608Metric`, `C_1206_3216Metric`
- `C_0805_2012Metric`, `L_0201_0603Metric`, `L_0805_2012Metric`
- `Crystal_SMD_3225-4Pin_3.2x2.5mm`
- `QFN-32-1EP_4x4mm_P0.4mm_EP2.65x2.65mm`
- `SW_SPST_B3U-3000P, B3U-1000P`

**Our own**, built by `make_models.py` from datasheet dimensions:

- `LGA-12_2x2mm_P0.5mm`
- `Crystal_SMD_2012-2Pin_2.0x1.2mm` (the library footprint names this model, but the package lacks it)
- `RFECA3216060A1T` (antenna)
- `FH34SRJ-10S-0.5SH` (display connector, closed)
- `BatteryClip_MPD_BC-2003` (shape simplified) and `Battery_CR2032`
- `LS013B7DH03_display` and `LS013B7DH03_cable` (true length, folded through the slot)

The cable model is only valid for the present slot and connector positions. After moving them, change the
numbers in `make_models.py` and run it again:

    uv run --with cadquery --with scipy make_models.py

**The assembled board**, exported from `pixelini.kicad_pcb` for use in CAD: `pixelini-pcb.step`. The board file
does not refer to it. After changing the board, export it again from the `hardware` folder:

    kicad-cli pcb export step --force pixelini.kicad_pcb -o models/pixelini-pcb.step
