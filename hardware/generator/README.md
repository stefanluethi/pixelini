# Scripts that generated the board

Saved from a temporary folder, not cleaned up. They contain absolute paths to that folder (variable `S`,
`/tmp/claude-1000/...`), which must be changed before use. Running them OVERWRITES the schematic or board, so
don't use them after editing in KiCad by hand.

- `gen.py` + `parts.json`: schematic. `chk.sh` runs it and compares the netlist.
- `place.py` + `pos.json`: outline and placement. `route1.py`: antenna, crystal and power by hand.
- `rt/`: own router (`router.cpp`), its input (`dump.py`), and the result put back with ground areas (`load.py`).
  `rt/go.sh` runs everything on a copy of the board.
- `apply_models.py`: 3D models. `prod.sh`: JLCPCB files. `drc.sh`: design check.
- `case/check.py`: collisions between case and device, and renders. `case/slide.py`: sliding in the cell.
- `mkclip.py`, `meas.sh`, `fit.py`: test clips, current measurement and battery model on the STK.

Since the hardware review (2026-12-24) the schematic is edited directly: `gen.py` and `parts.json` still make the
version before it (accelerometer on VBAT, no R4). Placement and routing (`place.py`, `route1.py`, `rt/`) match the board
and read the netlist from the schematic (`kicad-cli sch export netlist --format kicadxml`, saved as `net.xml`).

The LIS2DW12 replaced the ADXL367 without rerouting the board: `rt/go2.sh` keeps all tracks except those of the nets in
`ONLY` and routes only these (`rt/incr.py` swaps the part, then the usual `dump.py`, router, `load.py`). `incr.py` is
written for this one change; it is an example for the next one.
