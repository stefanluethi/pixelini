"""3D-printed parts of the programming adapter: lid, spacer and cradle (STEP and STL).

Run in this folder:  uv run --no-project --with cadquery python make_lid.py
Coordinates as in ../case/make_case.py: board outline x 0..27, y 0..-32.7, parts towards +z.

The lid takes the place of the case's back lid: hook its two tabs into the bottom wall, then swing it down.
From below: lid, bare board as a guide for the spring pins, spacer, board with the headers; three M2 x 10
self-tapping screws hold the stack. The cradle takes the place of the case for a board without a display.
"""
import sys
import cadquery as cq

sys.path.insert(0, "../case")
import make_case as c  # noqa: E402
from make_case import BACK, BOARD, GAP, H, TABS, UP, W, WALL, box, cyl, outer  # noqa: E402

PCB = (3.0, 27.0, -21.7, 1.6)       # x0, x1, y0, y1; same as OUT in make_board.py
PCB_T = 1.6
SCREWS = ((5.2, -2.2), (24.5, -8.0), (24.5, -19.0))
PADS = [(20.795 + 1.27 * i, -.765) for i in range(4)] + [(20.795 + 1.27 * i, -2.035) for i in range(3)]
FLOOR = 2.5       # lid below the guide board
GUIDE = BACK + FLOOR                 # underside of the guide board
SPACE = 4.4
TOP = GUIDE + PCB_T + SPACE          # underside of the upper board
FIT = 0.12        # lid to the case's walls, board to its pocket
PRESS = 1.3       # how far the pads push the spring pins in (full travel 2.65)
SKIRT = 2.7       # height above which the skirt is clear of the parts


def lid():
    o = GAP + WALL
    d = box(-o, W + o, -H - o, 3.0, BACK, GUIDE + PCB_T).edges("|Z").fillet(2.5)
    d = d.cut(box(-9, 40, -60, PCB[2] - 1.4, BACK + 1.5, 20))                                 # thin where no board is
    d = d.cut(box(PCB[0] - FIT, PCB[1] + FIT, PCB[2] - FIT, PCB[3] + FIT, GUIDE, 20))         # pocket
    # skirt inside the walls, only where no part, cable or button is near
    i = GAP - FIT
    for q in ((W - .7, W + i, -10.0, i), (25.5, W + i, -2.6, i), (-i, .8, -10.0, i), (-i, 7.0, -.8, i)):
        d = d.union(box(*q, SKIRT, BACK + .1))
    for x0, x1, y0, y1 in ((7.1, 8.1, -1.9, -0.4), (18.9, 19.9, -2.6, -0.8)):                 # hold the board down
        d = d.union(box(x0, x1, y0, y1, 0.75 + UP, BACK + 0.1))
    for x0 in TABS:                                                                           # as on the back lid
        d = d.union(box(x0, x0 + 1.8, -H - 0.05, -H + 0.8, 0.75 + UP, BACK + 0.1))
        d = d.union(box(x0, x0 + 1.8, -H - 0.7, -H + 0.5, 2.9 + UP, 3.6 + UP))
    d = d.cut(box(20.0, 25.4, -2.8, 0, BACK - .1, 20))                                        # spring pins
    for x, y in SCREWS:
        d = d.cut(cyl(x, y, 1.6, BACK + .4, 20))
    return d


def spacer():
    x0, x1, y0, y1 = PCB
    s = box(x0, x1, y0, y1, 0, SPACE).cut(box(x0 + 1.5, x1 - 1.5, y0 + 1.5, y1 - 1.5, -1, 9))
    for x, y in SCREWS:
        s = s.union(cyl(x, y, 4.6, 0, SPACE).intersect(box(x0, x1, y0, y1, 0, SPACE)))
        # rib to the nearer side wall, so that the bosses are not loose
        s = s.union(box(x0 if x < 13 else x, x if x < 13 else x1, y - 1.2, y + 1.2, 0, SPACE))
    for x, y in SCREWS:
        s = s.cut(cyl(x, y, 2.3, -1, 9))
    return s.translate((0, 0, GUIDE + PCB_T))


def cradle():
    d = outer(-2.5, BACK).cut(box(-GAP, W + GAP, -H - GAP, GAP, 0, BACK + 1))
    d = d.cut(box(-9, 40, -25.0, -14.0, 0, BACK + 1))                                         # buttons, fingers
    d = d.cut(box(8.2, 18.8, -1, 9, 0, BACK + 1))                                             # cable, view of the pads
    d = d.cut(box(c.DOOR[0], c.DOOR[1], -H - 5, -H, 0.55 + UP, BACK + 1))                     # cell
    d = d.cut(box(20.2, 25.2, -2.6, -0.2, BOARD - PRESS, 1))                                  # sets the pins' height
    for x0 in TABS:
        d = d.cut(box(x0 - 0.15, x0 + 1.95, -H - GAP - WALL - 1, -H, 2.75 + UP, 3.75 + UP))
    return d


def pins(press):
    """Spring pins for the checks, with their tips on the pads (press=0: free)."""
    tip = BOARD
    r = None
    for x, y in PADS:
        p = cyl(x, y, .48, tip, tip + 3.3 - press).union(cyl(x, y, .68, tip + 3.3 - press, tip + 16.35 - press))
        r = p if r is None else r.add(p)
    return r


if __name__ == "__main__":
    for name, part in (("lid", lid()), ("spacer", spacer()), ("cradle", cradle())):
        assert part.val().isValid() and part.solids().size() == 1, (name, part.solids().size())
        cq.exporters.export(part, f"programmer-{name}.step")
        cq.exporters.export(part, f"programmer-{name}.stl", tolerance=0.02, angularTolerance=0.15)
        b = part.val().BoundingBox()
        print(name, f"{b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm")
    print(f"guide board {GUIDE:.2f}..{GUIDE + PCB_T:.2f}, upper board {TOP:.2f}..{TOP + PCB_T:.2f}, pads at {BOARD}")
