# Pixelini plan

Status: 2026-12-28

## Goal

A very thin, light wearable with a 1.3" memory LCD, powered by a coin cell.

- **On the ear:** loops short video clips for others to see, or shows pictures like a picture frame. Controls are ignored.
- **In the hand:** plays minigames and animations. A deliberate action, such as a long press, opens them.

## Decisions

| Topic | Decision |
|---|---|
| MCU | Prototype: EFM32PG12. Own hardware: EFR32BG22 with Bluetooth |
| Display | Sharp LS013B7DH03, 128x128, 1 bit per pixel |
| Prototype | STK3402 starter kit, which has this MCU and display |
| Audio | None. Possibly a piezo for games later |
| Loading video | Written to internal flash with the debugger first, UART later |
| First game | Tetris. Sand simulator later, as it needs an IMU |
| Firmware | Bare-metal C, CMake, vendor device headers and emlib for power setup |
| Existing STK firmware | Overwrite, no backup |

## Hardware facts

- The STK has no external flash and no IMU. It has two buttons, a touch slider and an SPI expansion header.
- Display SPI is limited to 1.1 MHz. A full frame is 2306 bytes and takes about 19 ms at the planned 0.95 MHz.
- Display power (datasheet, typical): 12 uW static, 50 uW when updated once per second.
- The display needs a 54-65 Hz polarity signal. A low-energy timer can generate it without the CPU.
- The STK measures its own current. Simplicity Commander reads it from the PC (tested: 2.85 mA with the old firmware).

## Video playback

The PC does all the work; the device only copies bytes.

1. A timer wakes the chip for each frame.
2. DMA sends the frame from flash to the display while the CPU sleeps (EM1).
3. The chip returns to deep sleep (EM2) until the next frame.

**Frame data** is stored exactly as the display expects it:
`0x01, n x {line address, 16 pixel bytes, 0x00}, 0x00`, so 2 + 18n bytes for n lines.
Only changed lines are stored, which saves both flash and power.

**Clip file (proposed):** a header (magic, version, fps, frame count, loop start, checksum), a table of frame offsets and line counts, then the frame data. The first frame is complete. A special last-to-first update makes the loop seamless.

**Flash layout (proposed):** 64 KB for firmware, the remaining 960 KB for the clip. The clip can then be replaced without rebuilding the firmware.

**Worst-case clip length** (every line changes): about 28 s at 15 fps, 42 s at 10 fps.

### Picture frame (idea)

Shows one picture, or several in turn, each for some seconds or minutes.

- Should need no new firmware or format, only the PC tool: a picture is one frame, followed by empty entries for the time
  it stays. The player sleeps through empty entries. At 1 fps they cost 8 bytes per second of display time.
- Space: a full picture takes about 2.3 KB, so up to about 100 fit on the BG22 and 420 on the STK, fewer with long display times.
- Power: close to the sleep current, as almost nothing is sent. This is the mode with the longest battery life.
- PC tool: load several pictures, crop each one, set the order and the display time. Error diffusion suits
  still pictures, as there is no flicker between frames.

## Games and animations

Tetris is done. The others are ideas:

| Name | What it does | Needs the accelerometer |
|---|---|---|
| Tetris | falling blocks | no (slider on the STK, tilt on our own board) |
| Sand simulator | grains fall and pile up; tilting pours them | yes |
| Snow globe | a small scene; shaking whirls up the snow, which then settles | yes |
| Boids | a flock moves by itself; tilt or buttons could steer or scatter it | no |
| Fish tank | fish, plants and bubbles; a tap or button could feed or startle the fish | no |

- Boids and the fish tank can be tried on the STK now; sand and snow globe need our own board, or a sensor on the
  STK's expansion header.
- Same rules as for Tetris (`docs/interfaces.md`): plain C without hardware access, and only changed lines are sent.
- Sand and snow can sleep once everything has settled. Boids and the fish tank never stop, so their frame rate and
  the number of changed lines decide the battery life.

## PC tool

A local Python app using `yt-dlp` and `ffmpeg`. Its browser UI is the web app below.

- Input: YouTube link or local file. Trim, crop, choose a loop point.
- Settings: fps, brightness/contrast, gamma, sharpness, dithering, inversion.
- "Skip small changes" slider: trades image quality for size and battery life.
- Preview of the exact 1-bit frames the device will show.
- Readout: file size, average lines per frame, estimated days on the ear.
- Output: clip file, plus a button to write it to the board.

Ordered dithering is the default. Error diffusion flickers between frames and makes many more lines change.

## Web app

One page for phone and PC, in `tool/src/pixelini/webui/static`: plain HTML, CSS and JavaScript without a build step. Decided 2026-12-28:

- Retro computer look in pure black and white, like the display.
- A show mixes videos and pictures. Each has its own snippet or display time, speed and conversion settings; the frame
  rate is common, so the clip format stays as it is.
- On a phone it works without a server: the browser reads the files itself and sends over Web Bluetooth. Android: Chrome,
  Edge, Samsung Internet. iPhone: only in the free app Bluefy, as Safari has no Web Bluetooth, not even as an installed app.
- Behind the PC tool it also takes YouTube links and any format `ffmpeg` reads, and writes to a board on the cable.
- It also has the choice of games, the device settings and firmware updates.
- Not tried yet: a real phone, Bluefy, and a real device, as no firmware has the Bluetooth interface yet.

## Battery estimate

`average current = sleep + fps x cost per wake-up + lines/s x cost per line`

Measure a still image and several test clips with different fps and line counts, fit the three values, then check the result against a real clip that was not used for the fit.

## Milestones

| # | Milestone | State |
|---|---|---|
| 1 | Display test on the STK | Done |
| 2 | Converter with preview | Done |
| 3 | Looping player | Done |
| 4 | Power tuning and battery model | Done for the STK |
| 5 | Browser UI, YouTube links, write to board | Done |
| 6 | Tetris and mode switching | Done |
| 7 | UART loading | Done: about 6 KB/s, just under 3 minutes for a full 960 KB |
| 8 | Own hardware, IMU | Board designed, firmware ported but not yet run on it (`docs/bg22-port.md`) |
| 9 | Bluetooth loading, sand simulator | Web app done, tested against a simulated device; firmware open |
| 10 | Picture frame | Done in the web app: pictures with a display time |
| 11 | Snow globe, boids, fish tank | Idea |

## Measured on the STK (3.3 V, display included)

| Mode | Current |
|---|---|
| Clip, 10 fps, 105 lines per frame, dithered | 209 uA |
| Clip, 10 fps, 21 lines per frame (skip 8) | 48 uA |
| Worst case, 10 fps, all lines, 1 px stripes | 274 uA |
| Tetris, level 1 | 45 uA |

- Battery model: 7.3 uA + 0.1 uC per update + 0.19 uC per line.
- Fine patterns cost about 38 % more to send than plain areas, so lines and content both matter.
- Serial loading is limited by the STK's USB bridge, which is fixed at 115200 baud. Per 2 KB block:
  179 ms sending, about 105 ms flash, about 55 ms bridge delay. Plan 921600 baud for own hardware.
- A 2 MHz clock saves only about 4 % compared with 4 MHz.

## How to use

```
cmake --preset stk && cmake --build --preset flash    # build and flash the firmware
cmake --build --preset power                          # measure the average current
cmake --preset wearable && cmake --build --preset wearable   # firmware for our own board, in build/wearable
cd tool && uv run pixelini ui                         # convert videos and write them to the board
```

The tool sends clips over the serial port, which needs no debugger, and falls back to Commander if the
board does not answer. From the command line: `uv run pixelini send clip.wtv`.

Hold BTN0 for 1.5 s to switch between video and Tetris. In the game: slider moves, BTN0 rotates,
BTN1 drops. After a minute without input the video returns.

## Own hardware

Decided: EFR32BG22 (4x4 mm QFN32, 512 KB flash, 32 KB RAM) with Bluetooth loading. An accelerometer
replaces the touch slider, wakes the device when shaken and turns it off when it lies still.

Low power comes before convenient assembly: parts JLCPCB lacks are fitted by hand.

- Board: 27 x 32.7 mm, 4 layers, 0.8 mm, all parts on the back. 5.2 mm thick with display and cell (3D model).
- The display is mounted upside down: its cable folds back through a notch in the top edge. This puts the
  radio next to the antenna in the top left corner. The firmware must rotate the picture by 180 degrees.
- The folded cable reverses the pin order. The footprint of J1 is numbered by display pins, so the
  schematic stays readable. Check this with a real display before ordering.
- Two side buttons (Omron B3U-3000P) next to the cell.
- MP1 and MP2 are sacrificial stops for the cell: unconnected 0805 capacitors, 1.25 mm high (a resistor would be
  too flat). They stop the cell after about 0.3 mm; the display connector is about 0.55 mm away. If one breaks
  off, replace it with any 0805 part of that height.
- Accelerometer: LIS2DW12 (0.38 uA waiting for motion, 3 uA at 50 Hz). No gyroscope. It replaced the
  ADXL367 (0.18 and below 0.9 uA) on 2026-12-25: 0.78 instead of 7.37 dollars, and JLCPCB can solder it.
- The accelerometer is powered from chip pin PA00 through R4 (100 ohm) and C11 (1 uF), so that the firmware can restart
  it. SA0 and CS are tied to its supply (I2C address 0x19): to ground, their pull-ups would waste about 0.1 mA.
- Battery: CR2032 under a flat clip (MPD BC-2003).
- The display is powered from a chip pin, so it draws nothing when off.
- On the BG22 only port A and B pins can wake the chip from EM2, and all 18 pins are used.
- Antenna matching: T-match from AN930.2 (2.7 nH, 1.2 pF, 2.7 nH, 18 pF), and two spare positions for tuning: Z1 at the
  feed, Z2 (0402) at the far end.
- Schematic, parts list and board: `hardware/`. The pinout is checked against the BG22 datasheet. All
  parts are placed and routed; the KiCad checks are clean. Layers: parts, ground, battery, signals. Follow the "generic layout concept" in AN930.2 around the antenna matching.

### Firmware for the board

The firmware builds for both boards: `cmake --preset stk` and `cmake --preset wearable`. The BG22 build has only run in
simulation; `docs/bg22-port.md` has the notes and the bring-up checklist. New features are tried on the STK until the
boards arrive.

The firmware powers the accelerometer from PA00 after every reset of the chip (simulated only, not yet on a board): PA00, SDA
and SCL low so that the supply is below 100 mV for at least 10 ms, then PA00 high, and 20 ms until the sensor answers.
PA00 stays high, also in EM2.

### Rescue

- Reset button SW3 on the back of the board, with the lid off (decided 2026-12-25: no hole in the lid).
- In the firmware: a watchdog restarts a frozen chip after about 32 s. Holding button A during a reset starts
  a safe mode, which waits for a new clip or the debugger and does not touch the stored clip or the game.
- Last resort: the programming pads (with RESETn), with the lid off.

### Antenna

Walsin RFECA3216060A1T with their land pattern "type 2": separate feed and ground pads at one end, a strip and a matching
part to ground (Z2) at the other. Two of their conditions are given up for a compact board: 6 mm of ground beside the
antenna (here 0.75 and 1.35 mm) and 30 mm of ground along its edge (here 27 mm, with the cable notch in it). The area
without copper is 6.05 x 4.0 mm (theirs 6.3 x 4.0 mm); the display glass covers its lower part from the front.
Expect less range than in their data sheet. Neither Walsin nor Renesas, who use the same antenna, give a value for Z2:
measure with a network analyser, with the case and display fitted, and choose Z2 and Z1.

### Case

Decided: a 3D-printed case encloses the board, because the bare display glass could scratch the skin.

Proposed:

- Printed in filament on a Bambu Lab printer. No window: the display stays open, with a small raised rim that
  covers the edges and corners of the glass (decided).
- Shape of a luggage tag (decided 2026-12-25): the front plate runs up to the hole for the hook or key ring (2.8 mm, plate
  2.85 mm thick there). The antenna sits right at the edge of the display glass, which costs range.
- The notch in the board's top edge (10.2 x 2.3 mm) is only for the display cable.
- Two separate button caps in a second colour, put in from the inside before the board, which then keeps them in. Every
  colour is its own part: no multicolour print.
- Back lid for changing the cell. It must not open by accident, as a coin cell is dangerous if swallowed.
- No metal and no conductive or carbon-filled filament, at least not near the antenna.
- Smooth, skin-friendly material, rounded edges.
- The bottom wall has an opening for the cell, so it can be changed with only the lid off. A wall on the lid closes
  the opening. The lid also holds the cell all round with 0.15 mm play: a cradle at the opening, two stops above MP1 and
  MP2 (so that these don't take the shocks) and pads on top. Sloped edges guide the cell when the lid closes.
- The lid hooks into the top wall and swings shut at the bottom, where one M1.6 x 5 self-tapping screw in the right side
  holds it. The other way round it can't be closed: the wall at the opening would hit the cell.
- Current version: `hardware/case/pixelini-case.FCStd` (FreeCAD 26.3): shell, lid and button cap (print two), their dimensions
  in the table `Dim`, and the board from KiCad as a snapshot (export and import it again after changes). Body 29.9 x
  41.2 x 7.3 mm with the tag, 31.3 mm wide with the buttons, about 3.2 g in PETG. Checked without collisions, also while
  closing the lid; not printed yet. The gaps of 0.15 and 0.25 mm will probably need adjusting after a test print.
- The two slots in the bottom wall are for the programming adapter. They don't go through the wall.

Before ordering:

- [ ] Fold the cable of a real display through a printed 1:1 template. By calculation it is 1.9 mm longer than
      needed and stands about 2 mm above the board, below the battery clip.
- [x] Board thickness: 0.8 mm, as it is much cheaper than 0.6 mm at JLCPCB (decided 2026-12-24).
- [ ] When ordering, turn on impedance control and select the 7628 stackup (0.21 mm between the top layer and the ground
      below it; available at 0.8 mm). By calculation the 0.3 mm antenna trace then has about 55 ohm. With 3313 (0.10 mm)
      it would have about 38 ohm and should be narrowed to 0.18-0.2 mm.
- [ ] Programming adapter (`hardware/programmer/`): order the board together with the wearable's (1.6 mm thick),
      the spring pins P50-B1, headers and a 20-pin 1.27 mm ribbon cable to the STK; print its base, spacer and cradle with the case.
- [ ] Find a debugger that supports the BG22 (Cortex-M33). The kit's guide says its J-Link programs external
      EFR32 devices, but doesn't name the BG22, which is newer than the kit; Commander
      also works with CMSIS-DAP probes.
- [ ] Test current measurement with the STK: take the cell out, connect VMCU and GND to VBAT and GND of J2, put
      the STK's own chip to sleep and subtract what is left. Never do this with a cell inserted.
- [x] Design the case around the 3D model first: the board needs no change.
- [ ] Print the case and try it with a display and a cell.
- [ ] Tune the antenna with the case on, as plastic and skin shift its frequency. Fallback: a 31 mm wire on the
      feed pad.
- [x] Check the connector and sensor footprints once more against the datasheets.
- [x] Antenna: follow Walsin's layout as far as the compact board allows (decided 2026-12-24). See "Antenna" below.

| State | Device | Accelerometer | Leaves when |
|---|---|---|---|
| Off | EM2 or EM4, display unpowered | motion wake-up, 0.38 uA at 1.6 Hz | motion, then confirmed as a shake |
| Video | loops the clip | motion detection | no motion for some minutes: off. BTN held: game |
| Game | runs the game | 50 Hz, about 3 uA | no motion or input: video, then off |

About 2 uA in total when off (datasheet values, to be measured).

## Battery

Decided: coin cell. CR2032 first; the rechargeable ML2032 (same size, about 65 mAh, about 26 days of looping
per charge) can replace it without changing the board. Charge an ML2032 only outside the device, in its own
charger, so that a normal CR2032 can never be charged by mistake. Li-ion was rejected: too many extra parts.

## Open questions

- Clips on the BG22 have 232 KB: about 10 s at 10 fps if every line changes, about a minute with 21 lines per
  frame. Is that enough? Firmware updates over Bluetooth would take another 24 KB or more from it.
- How strong a shake must be, and how long without motion before switching off. Try it on the STK.
- Frame rate: is 8-10 fps good enough on the real display?
- How to choose between several games and animations: holding the button only switches between video and Tetris so far.
- Should the animations also run on the ear, in place of a clip?
- How the final device mounts on the ear, and its total weight limit including the case.
