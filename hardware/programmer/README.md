# Programming adapter

![Adapter on the case, from below, section, and the cradle](adapter.png)

Presses seven spring pins on the wearable's pads J2 and brings them to a 10-pin J-Link connector and a USB-C port, so
no clip or loose wires are needed. USB carries the serial port (CP2102N) for loading clips and can supply 3.0 V. It works on
a finished device (in place of the back lid) and on a bare board in the cradle. Not built or tested yet.

## Parts

| Part | Number | Notes |
|---|---|---|
| Board, `gerbers.zip` | 2 | 2 layers, 1.6 mm. One is assembled, the other stays bare and guides the pins |
| Assembly, `bom.csv` and `placement.csv` | 1 | everything on the top side except the connector and pins below; check the rotations of U1, U2, D1, J3, SW1 |
| Spring pin P50-B1 | 7 | 0.68 mm barrel, pointed, 16 to 16.55 mm long |
| Header 2x5, 1.27 mm, vertical, through hole | 1 | shrouded, notch towards the gap in the printed outline (pin 1's side) |
| Screw M2 x 10, self-tapping | 4 | |
| `programmer-lid`, `-spacer`, `-cradle` | 1 each | STL to print; STEP for a CAD program such as Onshape. The lid needs supports below it |

## Assembly

1. Solder the 10-pin header on the assembled board. Trim its pins below to 2 mm.
2. **Check the switch** before a wearable is connected: USB in, multimeter between the holes V (the square one) and G (second
   row, third). Lever at USB: 3.0 V. Lever at CELL: 0 V and the LED is lit.
3. Screw together, from below: lid, bare board, spacer, assembled board. All texts up, holes in line.
4. Hook the lid into the **empty** cradle and close it. Drop the pins in from above, tips down. They stand in the recess of
   the cradle, which gives them the right height: later the pads push them in by 1.3 mm.
5. Solder the pins on the upper board only, quickly, so that no solder runs into the barrel. Cut off what sticks out more than 2 mm.

## Use

Take the back lid off (or put a bare board in the cradle), hook the adapter's tabs into the bottom wall, close it and press
with a finger or a rubber band around the upper board, between the pins and the J-Link connector.

| Switch | LED | The wearable runs from |
|---|---|---|
| CELL | lit, if USB is connected | its cell |
| USB | off | USB, 3.0 V. **Take the cell out first**: they would be connected directly and the cell be charged |

- **Clips:** `uv run weartube send clip.wtv --port /dev/ttyUSB0`
- **Firmware:** with the J-Link; its pin 1 only measures the voltage. USB alone can't program the chip.
- With only the J-Link connected set the switch to CELL.

| J-Link pin | 1 | 2 | 3, 5, 9 | 4 | 10 | 6, 7, 8 |
|---|---|---|---|---|---|---|
| | V | SWDIO | ground | SWCLK | reset | not connected |

## Circuit

- U1 works at 3.3 V from its own regulator. The wearable has its cell's voltage, so 1 k in each line (R6, R7) limits what flows
  into its pins, also when it has no supply.
- U2 makes 3.0 V for the wearable, the same as its cell, instead of U1's 3.3 V.
- R3 and R4 divide the USB voltage for U1's VBUS pin, as its data sheet asks.

## Files

- `make_board.py` makes the schematic, the board and the files for the maker; the pins' positions come from
  `../weartube.kicad_pcb`. It overwrites changes made in KiCad.
- `make_lid.py` makes the printed parts from the dimensions in `../case/make_case.py`.
- `check_fit.py` looks for collisions with the wearable and its case.
