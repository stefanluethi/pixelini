# Port to the EFR32BG22 board

Handover for the session on branch `feature/bg22-port`, followed by its [result](#result). Read `PLAN.md` ("Own hardware") and
`docs/interfaces.md` first. The board exists only as a design in `hardware/`; nothing can be tested on a BG22 yet.

**Merged into `main` on 2026-12-25.** The rules below were for the work on the branch.

## Rules

- Work only in this worktree. `main` (../weartube) is used at the same time for firmware tests on the STK.
- Do not touch the STK or its J-Link: no `commander` against a device, no `JLinkExe`, no `flash` or `power` targets.
- The STK build must keep working and behave the same: build both targets every time. Prefer moving its tested
  chip code unchanged. Changes to shared code need a list of what to retest on the STK.
- Small commits on this branch. Don't push, don't merge into `main`.
- Host tests must cover everything that doesn't need the chip.

## Structure (proposed)

- `firmware/src/`: shared code (main, clip player, loading protocol, motion logic, games)
- `firmware/port/pg12/`: the present `power`, `ticks`, `memlcd`, `input`, and the UART part of `loader`
- `firmware/port/bg22/`: the same interfaces for the new chip, plus the I2C bus of the motion sensor and a linker script
- `board.h` per port: clip address and size, clock speeds, display orientation, motion sensor yes/no
- CMake presets `stk` (as now, default) and `wearable`

## Pins (from hardware/weartube.kicad_sch, check against the netlist)

| Pin | Use | Pin | Use |
|---|---|---|---|
| PC00 | display SCLK | PA05 | button A (left/right: see board), to ground |
| PC01 | display SI | PA03 | button B, to ground |
| PC02 | display SCS | PA04 | serial TX |
| PC03 | display DISP | PA06 | serial RX, needs the internal pull-up |
| PB00 | display EXTCOMIN | PC04 / PC05 | I2C SDA / SCL, external 10k pull-ups |
| PB02 | display supply (VDD, VDDA, EXTMODE) | PB01 / PA00 | LIS2DW12 INT1 / supply through 100 ohm |
| PD00 / PD01 | 32 kHz crystal, 7 pF | PA01 / PA02 | SWCLK / SWDIO |

- Buttons use the internal pull-ups. Only ports A and B work in EM2 (wake-up, LETIMER output); C and D hold
  their level. PA05 and PB01 can also wake the chip from EM4.
- The sensor and the I2C pull-ups are supplied by PA00. ST's note AN5038 asks for less than 100 mV during 10 ms before a
  start, then 20 ms until the sensor answers. `i2c_power()` holds PA00, SDA and SCL low, then switches PA00 on. This
  happens at every start and whenever the sensor doesn't answer, so a sensor that hangs comes back with the next
  change of mode.
- The sensor is a LIS2DW12 since 2026-12-25. The board had an ADXL367 before, which the handover below still names;
  the new one is much cheaper. SA0 and CS are tied to its supply, so its address is 0x19.
- Clean display power-down: all its signals low before PB02 goes low. After power-up clear the pixel memory.

## Chip notes

- Use the vendor's emlib (files are in `third_party/emlib`, device files in `third_party/efr32bg22`, not committed
  yet; all compile with `-mcpu=cortex-m33 -mfpu=fpv5-sp-d16 -mfloat-abi=hard -mcmse`). Add them to
  `third_party/README.md` (gecko_sdk, tag gsdk_4.4).
- `CHIP_Init`, DC-DC on (2.2 uH, 4.7 uF), HFRCODPLL 4 MHz for video and 19 MHz with full core voltage while loading.
- LFXO: tuning = (2 x 7 pF - 2 pF stray - 4 pF) / 0.26 pF = about 31.
- Display by USART0 with LDMA (`TXDOUBLE`, half words, at most 2048 units), sleeping in EM1. SCLK at most 1.1 MHz.
- EXTCOMIN 60 Hz from LETIMER0 OUT0 pulses in EM2. Time base RTCC at 32768 Hz. Serial EUART0, 115200 baud
  (make it a constant; a dock may use 921600).
- Flash: 512 KB, pages of 8 KB. The protocol's blocks are 2 KB: erase when a block starts a page, and accept a
  repeated block without programming it twice. Reserve room for the Bluetooth stack: proposal 256 KB firmware,
  then the clip, last page(s) for settings.
- 32 KB RAM.

## New behaviour

1. **Display upside down.** Clips stay DMA-ready, so the PC tool rotates them when sending: the device sets a flag
   in its hello reply, the tool rotates every display update by 180 degrees (line address 129 - n, pixel bytes
   reversed bit by bit, ascending addresses) and marks the clip in the header's reserved field. Specify it in
   `docs/interfaces.md` first. Old clips and the STK must keep working. A clip with the wrong orientation is
   still shown correctly, by rotating in RAM. Games and other RAM frames are rotated by the display driver.
2. **Motion sensor** ADXL367 over I2C at address 0x1D (datasheet: search for "ADXL367 datasheet"; take the
   registers from there, not from memory).
   - Off: wake-up mode at 1.5 Hz with referenced activity on INT1. Movement wakes the chip, which samples at about
     50 Hz for one second and switches on only for a real shake (several quick changes of direction).
   - Video: slow measurement with referenced inactivity. No motion for some minutes: switch off.
   - Game: tilt moves the piece, with hysteresis and auto-repeat; button A rotates, button B drops.
   - Keep the shake and tilt logic free of hardware and test it on the PC. The axis directions must be checked on
     the real board: one place in `board.h`.
   - Without a working sensor the device must still be usable with the buttons.
3. **Off state:** display unpowered, EM2, woken by shake, button A or serial data. Target below 2 uA.
4. **Rescue:** a watchdog (about 32 s, running in EM2 from the ULFRCO; long sleeps are split), and a safe mode
   when button A is held during reset, which ignores the stored clip and the games and waits for serial data.
5. **Bluetooth** comes later, as its own step. Don't add the stack now, but say what it will need (flash, RAM,
   crystal, interrupts), and whether the memory split above holds.

## Done when

Both targets build without warnings, all host and tool tests pass, the interfaces are documented, and this file
ends with: what is verified and how, what can only be checked on the BG22 board (as a bring-up checklist in a
sensible order, starting with power and SWD), and what to retest on the STK before merging.

---

# Result

State 2026-12-24: the port is complete as far as it can be without the board. **It has never run on a BG22.**

- `cmake --preset wearable && cmake --build --preset wearable` makes `build/wearable/weartube.hex` (20 KB flash,
  7 KB RAM). The preset `stk` builds the firmware for the starter kit as before.
- Structure as proposed. `firmware/src/` has the shared code and the drivers' interfaces, `firmware/port/<chip>/`
  the drivers and `board.h`.
- There is no `flash` target for the wearable, because it would overwrite a starter kit that happens to be
  connected. With the right probe: `commander flash build/wearable/weartube.hex --device EFR32BG22C224F512GM32`.

## Controls

| State | Button A | Button B | Motion |
|---|---|---|---|
| Off | on | - | shake: on |
| Video | hold 1.5 s: game | - | none for 5 minutes: off |
| Game | rotate; hold 1.5 s: video | drop | tilt: move left or right |
| Reset with A held | safe mode | - | - |

Holding a tilt for a minute doesn't count as playing, so a device put away at an angle leaves the game. Without a
working sensor the device never switches off by itself; during the video it tries the sensor again after 30 s, then
every 5 minutes. Holding A then goes from video to game to off.
In the game a tap on A or B moves left or right, holding B rotates, and both together drop.

## Decisions that differ from the handover

- **Stillness.** The sensor can report it by itself only at 12.5 samples per second (1 uA). So it looks for *motion*
  at 1.6 samples per second, also during the video (0.38 uA), and the firmware asks every 30 s. No interrupts are
  needed. Its high-pass filter compares neighbouring samples: slow turning alone doesn't count as motion.
- **Settings** get 24 KB instead of a page or two, as the vendor's storage (NVM3) needs at least 3 pages.
- **Looking closer** at a movement takes 1 s, but up to 3 s while it goes on, so that a shake just after picking
  the device up counts. If the sensor reports motion three times without any, it pauses for 10 s.
- **I2C1** instead of I2C0, which would belong to a power domain that costs current in EM2.
- **Safe mode** sleeps only in EM1, so that a debugger can always connect. It costs about 0.1 mA: don't leave the
  device in it. It ends when a clip has arrived or with a reset. New *firmware* always needs the debugger.
- If the 32 kHz crystal doesn't start, the RC oscillator takes over.
- TX is only driven during a transfer, so it can't feed a dock without power.

## What is verified, and how

| What | How |
|---|---|
| Pins | Compared with the netlist from KiCad and the chip's data sheet (routing, wake-up pins) |
| Both targets | Built without warnings (`-Wall -Wextra -Wshadow`) |
| Drivers of the STK | Moved only: display, power, timing and input compile to the same machine code as before |
| Whole app, both boards | `firmware/test/test_app.c`: real main loop, player, loader, motion logic and sensor driver in simulated time, with models of the display, the LIS2DW12, buttons, flash and PC |
| Display rotation | Pixel by pixel against the specification, in C and Python |
| Loader and PC tool | The tool sends clips to the firmware's loader, compiled for the PC, for both boards |
| 8 KB flash pages | Simulated: interrupted and repeated transfers, no word written twice |
| Shake, tilt, repeat, two-button control | Synthetic movements, among them walking, knocks, falling and vibration |
| Sleep workaround | The function that enters EM2 is in RAM, as the vendor's code requires |

The model of the sensor follows the data sheet (rev. 9) and AN5038, not a real sensor. The BG22 drivers themselves
(`firmware/port/bg22/`) are only compiled and reviewed.

**Errata:** checked on 2026-12-25 against rev. 0.8 (March 2026). On chip revision C these matter:

- CUR_E302, extra current in EM1 with the FPU off: the startup code switches it on.
- EMU_E303, a watchdog reset on the way into EM2 hangs the chip: the watchdog is fed at most 8 s before, and the feed waited for.
- I2C_E303, lost I2C data: emlib's workaround tests the wrong bits and does nothing. It needs a byte to arrive at the
  moment another is read; our transfers only ask for the next byte after reading the last. If a transfer fails anyway, the
  driver frees the bus and starts again.
- USART_E301 and E302 need other settings than the display's, EUART_E301 and E302 the infrared mode, DCDC_E302 its interrupt.

**Reference manual** (rev. 1.2): the I2C controller must be in reset during EM2, as its pins are on port C (23.3.3). The
driver didn't do that until 2026-12-25. Watchdog period, core voltages, RAM banks, power domains and ports in EM2, and the
pulses for EXTCOMIN agree with the firmware.

## Bring-up checklist

Take the cell out while an external supply is connected.

1. **Supply:** 3.0 V with a 20 mA limit. No short circuit; after programming, 1.8 V on DVDD (C6).
2. **SWD:** the debugger finds the chip; also with button A held during a reset (safe mode).
3. **Clocks:** the chip doesn't restart every 32 s. `LFXO->STATUS` shows ready, so the crystal runs and not the
   fallback. Check the 60 Hz on EXTCOMIN (PB00) with a scope, also while the chip sleeps.
4. **Display:** the test pattern appears, upright: black square at the top left as the viewer sees it. SCLK at most
   1.1 MHz. If the picture is wrong, check the cable's direction first.
5. **Buttons:** hold A for 1.5 s for the game; A rotates, B drops.
6. **Serial:** `uv run weartube send clip.wtv --port ...` with a 3 V adapter. The clip plays upright. Interrupt a
   transfer: test pattern. Send it again.
7. **Sensor:** its supply (C11) with a scope: 0 V for 15 ms after a reset, then steady, also while the chip
   sleeps. Change the cell quickly: it must still work. Without the sensor tapping A moves the piece, with it tilting
   does. If left and right are swapped, change
   `BOARD_RIGHT_DOWN_MG` in `board.h`, the only place.
8. **Off:** flat on the table it goes off after 5 to 6 minutes; the display's supply (PB02) is at 0 V. A knock or
   picking it up doesn't switch it on, a shake does. Adjust `SWING_MG` and `CHANGES` in `gesture.c`,
   the thresholds and times in `motion.c`.
9. **Rescue:** halt the main loop in a test build; the chip must restart after about 32 s. The safe mode must work
   with a damaged clip in flash.
10. **Current when off:** by the data sheets about 2.1 uA (chip with 24 KB RAM 1.32, power domain of the watchdog
    0.37, sensor 0.38, feeding the watchdog up to 0.1). That is just above the target of 2 uA. If it is too much, stop
    the watchdog while off: about 0.4 uA less.
11. **Current with video**, for a new battery model. The one in the tool is from the STK.
12. **Overnight:** loops a clip without restarting, wakes after hours in the off state.

## Retest on the STK before merging

Done on 2026-12-25 with the build that was merged; everything worked.

- By script: loading a small and a full clip (207 KB in 37 s, identical in flash); a broken-off transfer (test pattern at
  6 uA, the next transfer works); three times noise on the line (the clip goes on); average current with the same
  clip 222 uA, before 225 uA. The old firmware froze after the noise, at 1.4 mA, until a reset.
- By hand: picture, loop, buttons, slider and the ways back to the video.

The list, for the next time:

The shared code changed, the drivers didn't (except that the UART, flash and CRC code moved to their own files).

1. The present clip plays and loops smoothly.
2. Hold BTN0: Tetris; slider with repeat, BTN0 rotates, BTN1 drops. Hold BTN0 or wait a minute: video.
3. Load a clip over the serial port, with progress on the display. Pull the cable during a transfer: test pattern
   after 3 s, and the next transfer works.
4. Load during the game: the new clip plays afterwards.
5. Average current with the same clip as before: unchanged, as the player's loop now looks for events once more per
   frame.
6. Noise on the serial line (a few random bytes from a terminal at another baud rate): the clip goes on after half a
   second. Before the fix this could stop the device until a reset.
7. Hold the slider for more than a minute in the game: the video returns, as if nothing were touched.

## Bluetooth, later

Figures for the xG22 from [Silicon Labs' developer guide](https://docs.silabs.com/bluetooth/10.1.1/bluetooth-c-soc-dev-guide-sdk-v9x/07-wireless-gecko-resources)
(it gives no unit for flash; taken as KB):

- **Flash:** the stack with a minimal application 185, bootloader 16, our firmware 20: about 221 of 256 KB. The split
  holds, with 35 KB to spare. The vendor's loader for firmware updates over the air (56 more) does not fit;
  it would take at least 24 KB from the clip.
- **RAM:** about 16 KB for the stack, its buffers, heap and call stack, plus our 7 KB. All 32 KB must then stay on
  (`power.c`, `weartube.ld`), about 0.1 uA more in EM2.
- **Crystal:** the radio needs the 38.4 MHz crystal, which the firmware doesn't start yet. Its load capacitance
  must be tuned. The 32 kHz crystal keeps the time between connections and is already in use.
- **Peripherals:** the stack takes the radio's interrupts and timers, and by default the RTCC. Either its sleep timer
  must use another one, or `ticks.c` moves. It also shares the CRC unit, whose clock `crc.c` must then leave on.
  Loops with interrupts disabled must stay short: `ticks_sleep_until()` and `memlcd_send()` need a look.
- The display's DMA and 4 MHz clock need to be checked against the stack's demands on the core clock.

## Open

- The PC tool's size display and "too big" check use the STK's 960 KB. For the wearable it only notices when sending.
- The tool finds only the starter kit's serial port by itself; for the wearable give `--port`. The browser UI can't.
