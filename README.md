# Pixelini

A tiny wearable with a 1.3" black-and-white display that runs from a coin cell. On the ear it loops short video clips for
others to see; in the hand it plays a falling-blocks game.

![The case from the front, open from the back, the lid, and a section](hardware/images/case.png)

## Status

A work in progress, not a finished product.

| Part | State |
|---|---|
| Firmware on the starter kit STK3402 (EFM32PG12) | works: video, game, loading over the serial port |
| PC tool | works with the starter kit |
| Web app for phones | works with a simulated device, **never tried on a phone or with a real device** |
| Own board (EFR32BG22, 27 x 32.7 mm) | designed and routed, **never built** |
| Firmware for the own board | builds and passes simulated tests, **never run on hardware** |
| Case and programming adapter | designed, **never printed or built** |
| Bluetooth loading | interface defined, firmware not started |

So don't order the board or print the case expecting them to work: see the checklist in [PLAN.md](PLAN.md).

## How it works

The PC tool turns a video into 1-bit frames, stored exactly as the display expects them and only with the lines that
change. The chip wakes for each frame, copies it from flash to the display by DMA and sleeps again. On the starter kit, a
dithered clip at 10 frames per second takes about 50 to 210 uA, display included.

## Try it on the starter kit

You need Silicon Labs' SLSTK3402A kit, `arm-none-eabi-gcc` with newlib, CMake 3.25 or newer, Ninja, and
[Simplicity Commander](https://www.silabs.com/developer-tools/simplicity-studio/simplicity-commander) (`commander`) in the path. This
overwrites the firmware on the kit:

```
cmake --preset stk
cmake --build --preset flash
```

`cmake --build --preset stk` only builds. Then make a clip, with [uv](https://docs.astral.sh/uv/), `ffmpeg` and, for links, `yt-dlp`:

```
cd tool
uv run pixelini ui                                          # in the browser
uv run pixelini convert video.mp4 -o clip.wtv --duration 8  # or on the command line
uv run pixelini send clip.wtv
```

Hold BTN0 for 1.5 s to switch between video and game. In the game the slider moves, BTN0 rotates and BTN1 drops.

Only convert videos that you may use.

## The web app

`pixelini ui` opens it with the PC tool behind it. The same files also work on their own, on any web server with HTTPS: then
the browser reads the videos and pictures itself, nothing is uploaded, and the show goes to the device over Bluetooth.
Use Chrome or Edge on Android or a computer, or the free app Bluefy on an iPhone. On Linux, Chrome needs
`chrome://flags/#enable-experimental-web-platform-features`.

The workflow "Web app" puts it on GitHub Pages. It is started by hand and needs "GitHub Actions" as the source in the
repository's Pages settings.

## Firmware for the own board

```
cmake --preset wearable
cmake --build --preset wearable      # build/wearable/pixelini.hex
```

Pins, design decisions and the bring-up checklist are in [docs/bg22-port.md](docs/bg22-port.md).

## Tests

They need no hardware. The host tests use the PC's C compiler.

```
cmake -S firmware/test -B build/test && cmake --build build/test -j && ctest --test-dir build/test -j
cd tool && uv run pytest
```

The tests of the web app use Node.js, which `uv` installs, and Firefox if there is one.

## What is where

| Folder | Content |
|---|---|
| `firmware/src/` | shared firmware and the game; `firmware/port/` has the drivers for each chip |
| `firmware/test/` | host tests and simulation |
| `tool/` | PC tool (Python): converter, loading; and the web app |
| `hardware/` | KiCad project, parts list, 3D models |
| `hardware/case/`, `hardware/programmer/` | case and [programming adapter](hardware/programmer/README.md) (FreeCAD, KiCad) |
| `docs/interfaces.md` | clip format, serial protocol, interfaces between the parts |
| `PLAN.md` | decisions, measurements, open questions |
| `third_party/` | vendor files, see [their README](third_party/README.md) |

## Safety

**Keep coin cells away from children.** Swallowed, they can cause fatal burns within hours. The case has not been tested
for this or any other safety standard. Never charge a CR2032, and take the cell out before you connect an external supply.

## Licence

- **Firmware, PC tool, documents and everything else outside `hardware/`:** [MIT](LICENSE).
- **Hardware**, which is everything in `hardware/`: [CERN-OHL-P-2.0](hardware/LICENSE). Copyright Stefan Lüthi 2026. This source
  describes Open Hardware and is licensed under the CERN-OHL-P v2. You may redistribute and modify it and make products
  using it under the terms of the CERN-OHL-P v2 (https://cern.ch/cern-ohl). It is distributed WITHOUT ANY EXPRESS OR
  IMPLIED WARRANTY, INCLUDING OF MERCHANTABILITY, SATISFACTORY QUALITY AND FITNESS FOR A PARTICULAR PURPOSE.
- **From others, under their own licences:** the web app's font Jersey 10
  ([OFL 1.1](tool/src/pixelini/webui/static/jersey-10-LICENSE.txt)), `third_party/` and the linker scripts in `firmware/port/`
  ([Zlib and Apache-2.0](third_party/README.md)), and the parts from the KiCad libraries, among them some of the
  [3D models](hardware/models/README.md) (CC-BY-SA 4.0 with an exception for designs).
