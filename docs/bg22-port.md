# Port to the EFR32BG22 board

Handover for the session on branch `feature/bg22-port`. Read `PLAN.md` ("Own hardware") and
`docs/interfaces.md` first. The board exists only as a design in `hardware/`; nothing can be tested on a BG22 yet.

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
- `firmware/port/bg22/`: the same interfaces for the new chip, plus the ADXL367 driver and a linker script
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
| PB02 | display supply (VDD, VDDA, EXTMODE) | PB01 / PA00 | ADXL367 INT1 / INT2 |
| PD00 / PD01 | 32 kHz crystal, 7 pF | PA01 / PA02 | SWCLK / SWDIO |

- Buttons use the internal pull-ups. Only ports A and B work in EM2 (wake-up, LETIMER output); C and D hold
  their level. PA05 and PB01 can also wake the chip from EM4.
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
