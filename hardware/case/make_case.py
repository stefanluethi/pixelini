"""3D-printed case for the wearable: front shell and back lid (STEP and STL).

Run in this folder:  uv run --no-project --with cadquery python make_case.py
Coordinates: board outline x 0..27, y 0..-35.5; board z 0..0.59, parts towards +z, display towards -z.
Print the shell with the display opening down and the lid with its flat side down. No supports.
"""
import cadquery as cq

W, H = 27.0, 35.5
GAP = 0.25        # board to wall
WALL = 1.2
RIM = 0.8         # height of the rim above the glass
GLASS = -0.85     # viewing side of the display
CLIP = 4.15       # top of the battery clip
LID = 1.0
FRONT = GLASS - 0.1 - RIM
BACK = CLIP + 0.15
HOOK = (13.5, -0.8)     # inside the notch of the board, through the full thickness
SCREW = (16.9, -0.9)    # M1.6 x 5 self-tapping
TABS = (0.25, 24.95)   # left edges, 1.8 wide
DOOR = (3.2, 23.8)     # opening in the bottom wall for the cell; the lid closes it
RESET = (19.5, -13.8)   # paper clip hole


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(x, y, d, z0, z1):
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((x, y, z0))


def hook():
    """Hole for a ring or hook. Grooves to the top edge leave a bridge of 1.05 x 2.4 mm to go around."""
    x, y = HOOK
    mid = (FRONT + BACK + LID) / 2
    h = cyl(x, y, 2.4, FRONT - 1, BACK + LID + 1)
    for z0, z1 in ((FRONT - 1, mid - 1.2), (mid + 1.2, BACK + LID + 1)):
        h = h.union(box(x - 1.2, x + 1.2, y, 3, z0, z1))
    return h


def outer(z0, z1):
    o = GAP + WALL
    return box(-o, W + o, -H - o, o, z0, z1).edges("|Z").fillet(3.0)


def shell():
    s = outer(FRONT, BACK).faces("<Z").edges().fillet(0.7)
    s = s.cut(box(-GAP, W + GAP, -H - GAP, GAP, 0, BACK))               # board and parts
    s = s.cut(box(0, W, -35.4, -4.7, GLASS - 0.1, 0))                     # glass
    s = s.cut(box(8.2, 18.8, -5.0, -2.7, GLASS - 0.1, 0))                 # cable
    s = s.cut(box(1.48, 25.52, -34.15, -10.1, FRONT - 1, 0))              # picture
    s = s.faces("<Z").edges("%LINE").edges(cq.selectors.BoxSelector((1, -34.6, FRONT - .1), (26, -9.6, FRONT + .1))).chamfer(0.5)
    s = s.union(box(8.65, 18.35, -2.6, 0.5, FRONT + 0.8, BACK))           # solid block in the notch
    s = s.cut(box(15.2, 18.4, -2.7, 0.25, 3.15, BACK + 1))                # seat for the screw plate
    s = s.cut(cyl(*SCREW, 1.35, -0.8, BACK + 1))
    s = s.cut(hook())
    for x0 in TABS:                                                       # lid tabs
        s = s.cut(box(x0 - 0.15, x0 + 1.95, -H - GAP - WALL - 1, -H, 2.75, 3.75))
    s = s.cut(box(DOOR[0], DOOR[1], -H - 5, -H, 0.55, BACK + 1))          # the cell slides in here
    for side in (0, 1):                                                   # flexible buttons
        m = (lambda q: q.mirror("YZ", (W / 2, 0, 0))) if side else (lambda q: q)
        s = s.cut(m(box(-0.85, 0.2, -22.7, -17.3, 0.0, BACK + 1)))        # room for the plunger
        s = s.cut(m(box(-0.65, 0.2, -27.6, -22.7, 0.35, 3.4)))            # thinner hinge
        s = s.union(m(box(-1.65, -0.85, -22.7, -17.3, 0.35, 3.4)))
        s = s.union(m(box(-2.05, -1.6, -21.6, -18.6, 0.75, 2.9)))
        s = s.cut(m(box(-3, 0.2, -27.6, -16.9, -0.1, 0.35)))              # slits around the tongue
        s = s.cut(m(box(-3, 0.2, -27.6, -16.9, 3.4, 3.8)))
        s = s.cut(m(box(-3, 0.2, -17.3, -16.9, -0.1, 3.8)))
    return s


def lid():
    d = outer(BACK, BACK + LID).faces(">Z").edges().fillet(0.7)
    d = d.union(box(15.35, 18.25, -2.5, 0.15, 3.25, BACK + 0.1))
    d = d.cut(cyl(*SCREW, 1.9, 0, BACK + 9)).cut(cyl(*SCREW, 3.3, BACK, BACK + 9))   # head sits flush
    d = d.cut(hook())
    for x0 in TABS:
        d = d.union(box(x0, x0 + 1.8, -35.55, -34.7, 0.75, BACK + 0.1))   # also holds the board down
        d = d.union(box(x0, x0 + 1.8, -36.2, -35.0, 2.9, 3.6))
    d = d.union(box(DOOR[0] + 0.15, DOOR[1] - 0.15, -H - GAP - WALL, -H - GAP, 0.7, BACK + 0.1))
    d = d.union(cyl(*RESET, 3.4, 2.7, BACK + 0.1)).cut(cyl(*RESET, 1.6, 0, BACK + 9))
    for x0, x1, y0, y1 in ((7.0, 8.1, -3.4, -0.4), (18.9, 20.0, -4.3, -1.0)):
        d = d.union(box(x0, x1, y0, y1, 0.75, BACK + 0.1))
    return d


if __name__ == "__main__":
    for name, part in (("shell", shell()), ("lid", lid())):
        assert part.val().isValid() and part.solids().size() == 1, (name, part.solids().size())
        cq.exporters.export(part, f"case-{name}.step")
        flat = part.rotate((0, 0, 0), (1, 0, 0), 180) if name == "lid" else part
        cq.exporters.export(flat, f"case-{name}.stl", tolerance=0.02, angularTolerance=0.15)
        b = part.val().BoundingBox()
        print(name, f"{b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm, {part.val().Volume() * 1.27 / 1000:.1f} g in PETG")
