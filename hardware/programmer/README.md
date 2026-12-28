# Programming adapter

![Adapter on the case, from below, section, and the cradle](adapter.png)

Presses seven spring pins on the wearable's pads J2 and brings them to two standard connectors, so no clip or loose wires
are needed: a 10-pin J-Link connector for the firmware, and the 20-pin Simplicity connector of Silicon Labs' starter kits
for the serial port and the current measurement. It works on a finished device (in place of the back lid) and on a bare
board in the cradle. A tool for the development; later updates and clips shall come over Bluetooth. Not built or tested yet.

## Parts

| Part | Number | Notes |
|---|---|---|
| Board, `gerbers.zip` | 2 | 2 layers, 1.6 mm. One gets the parts, the other stays bare and guides the pins |
| Spring pin P50-B1 | 7 | 0.68 mm barrel, pointed, 16 to 16.55 mm long |
| Header 2x5, 1.27 mm, vertical, through hole | 1 | J2, shrouded, notch towards the gap in the printed outline (pin 1's side) |
| Header 2x10, 1.27 mm, vertical, through hole | 1 | J3, the same |
| Pin header 1x2, 2.54 mm, with a jumper | 1 | JP1 |
| Resistor 1 k, 0805 | 2 | R1, R2 |
| Screw M2 x 10, self-tapping | 4 | |
| Ribbon cable 2x10, 1.27 mm, straight (pin 1 to pin 1) | 1 | to the kit's Simplicity connector |
| Base, spacer, cradle | 1 each | bodies in `weartube-programmer.FCStd`, to export and print. The base needs supports below it |

## Assembly

1. Solder resistors and headers on one board, on the side with the text. Trim the pins below to 2 mm.
2. Screw together, from below: base, bare board, spacer, board with the parts. All texts up, holes in line.
3. Hook the base into the **empty** cradle and close it. Drop the pins in from above, tips down. They stand in the recess of
   the cradle, which gives them the right height: later the pads push them in by 1.3 mm.
4. Solder the pins on the upper board only, quickly, so that no solder runs into the barrel. Cut off what sticks out more than 2 mm.

## Use

Take the back lid off (or put a bare board in the cradle), hook the base into the two slots in the bottom wall, close it and press
with a finger or a rubber band around the upper board, between the pins and the J-Link connector.

| Jumper JP1 | The wearable runs from |
|---|---|
| open | its cell |
| closed | the kit, 3.3 V, with current measurement. **Take the cell out first**: they would be connected directly and the cell be charged |

- **Firmware:** with a J-Link on J2; its pin 1 only measures the voltage. The kit's own debugger could do it from its *Debug*
  connector (debug mode OUT): its guide says it programs external EFR32 devices, but doesn't name the BG22. It has 20 pins there: a 19/20-pin to 10-pin
  Cortex adapter is needed.
- **Clips:** `uv run weartube send clip.wtv --port ...` with the kit's serial port.
- **The kit's own chip** shares the serial port and the measured supply. It must be asleep, with PA5 low, which disconnects it
  from the serial port. Subtract the current that remains with the adapter unplugged. The kit's power switch must be at AEM.
- **Accuracy** of the kit: 1 uA below 250 uA, 0.1 mA above, 47 mA at most. Good for the video, too coarse for the
  2 uA of the off state: use a proper meter for that.

| J2 pin | 1 | 2 | 3, 5, 9 | 4 | 10 | 6, 7, 8 |
|---|---|---|---|---|---|---|
| | V | SWDIO | ground | SWCLK | reset | not connected |

| J3 pin | 1 | 2 | 4 | 7, 9, 11, 13, 15 | others |
|---|---|---|---|---|---|
| | measured 3.3 V, by JP1 | kit's TX, to RX of the wearable | kit's RX, from its TX | ground | not connected |

J3 agrees with the guide of the STK3402A (UG257 rev. 2.00, section 4.4), whose names are those of the kit's side. Pin 5 has 5 V in the cable, which the board leaves open. 1 k in each serial line
limits what flows when one side has no supply or both drive the line.

An earlier version had USB-C with a serial chip and a regulator instead of J3: commit 90602f0.

## Files

- `make_board.py` makes the schematic, the board and the gerbers; the pins' positions come from
  `../weartube.kicad_pcb`. It overwrites changes made in KiCad.
- `weartube-programmer.FCStd` (FreeCAD) has the printed parts. The adapter's own dimensions are in its table `Dim`; those of the case
  ("From the case (linked)") come from `../case/weartube-case.FCStd`, so keep both files where they are. After a change to
  the case, open this file and recompute. The boards and the spring pins in it are only for reference, the upper board without its connectors.
- The base hooks in at the bottom, not at the top like the case's lid: so the pins come down almost straight on their pads.
  At the top they would slide over the neighbouring pads.
