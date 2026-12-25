# Programming adapter

![Adapter on the case, from below, section, and the cradle](adapter.png)

Presses seven spring pins on the wearable's pads J2 and brings them to a 10-pin J-Link connector, so no clip or loose
wires are needed. It works on a finished device (in place of the back lid, the cell stays in) and on a bare board in
the cradle. Not built or tested yet.

## Parts

| Part | Number | Notes |
|---|---|---|
| Board, `gerbers.zip` | 2 | 2 layers, 1.6 mm. One gets the headers, the other stays bare and guides the pins |
| Spring pin P50-B1 | 7 | 0.68 mm barrel, pointed, 16 to 16.55 mm long |
| Header 2x5, 1.27 mm, vertical, through hole | 1 | shrouded, notch towards the gap in the printed outline (pin 1's side) |
| Pin headers 2.54 mm, 1x3 and 1x2 | 1 each | serial port and external supply, optional |
| Screw M2 x 10, self-tapping | 3 | |
| `programmer-lid`, `-spacer`, `-cradle` | 1 each | STL to print; STEP for a CAD program such as Onshape. The lid needs supports below it |

## Assembly

1. Solder the headers on one board, on the side with the text. Trim the wires below to 2 mm.
2. Screw together, from below: lid, bare board, spacer, board with the headers. All texts up, holes in line.
3. Hook the lid into the **empty** cradle and close it. Drop the pins in from above, tips down. They stand in the recess of
   the cradle, which gives them the right height: later the pads push them in by 1.3 mm.
4. Solder the pins on the upper board only, quickly, so that no solder runs into the barrel. Cut off what sticks out more than 2 mm.

## Use

- Take the back lid off (or put a bare board in the cradle), hook the adapter's tabs into the bottom wall, close it and press
  with a finger or a rubber band around the upper board, between the pins and the connector.
- **J-Link:** pin 1 only measures the voltage. The board runs from its cell.
- **3V, G:** external supply, 3.0 V. **Take the cell out first**, they are connected directly.
- **TX, RX, G:** serial port, 3 V levels only. The names are the wearable's: TX is its output and goes to the RX of the cable.

| J-Link pin | 1 | 2 | 3, 5, 9 | 4 | 10 | 6, 7, 8 |
|---|---|---|---|---|---|---|
| | V | SWDIO | ground | SWCLK | reset | not connected |

## Files

- `make_board.py` makes the schematic and the board; the pins' positions come from `../weartube.kicad_pcb`.
- `make_lid.py` makes the printed parts from the dimensions in `../case/make_case.py`.
- `check_fit.py` looks for collisions with the wearable and its case.
