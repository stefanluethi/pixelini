"""3D-printed case for the wearable: front shell and back lid (STEP and STL).

Run in this folder:  uv run --no-project --with cadquery python make_case.py
Coordinates: board outline x 0..27, y 0..-32.7; board z 0..BOARD, parts towards +z, display towards -z.
Print the shell with the display opening down and the lid with its flat side down. No supports.
"""
import cadquery as cq

W, H = 27.0, 32.7
BOARD = 0.8       # board thickness
UP = BOARD - 0.6  # the heights on the parts side below were measured on a 0.6 mm board
GAP = 0.25        # board to wall
WALL = 1.2
RIM = 0.8         # height of the rim above the glass
GLASS = -0.85     # viewing side of the display
CLIP = 4.15 + UP       # top of the battery clip
LID = 1.0
FRONT = GLASS - 0.1 - RIM
BACK = CLIP + 0.15
EYE = (13.5, 3.1)       # centre of the eyelet
EYE_HOLE, EYE_RING, EYE_T = 2.8, 1.9, 3.0      # hole, ring width, thickness
SCREW = (23.2, 2.55 + UP)    # x, z: M1.6 x 5 self-tapping, through the top edge into the lid
TABS = (0.25, 24.95)   # left edges, 1.8 wide
DOOR = (3.2, 23.8)     # opening in the bottom wall for the cell; the lid closes it
RESET = (19.5, -11.0)   # paper clip hole


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl(x, y, d, z0, z1):
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((x, y, z0))


def eyelet():
    """Lies flat on the print bed together with the front."""
    x, y = EYE
    d = EYE_HOLE + 2 * EYE_RING
    ring = cyl(x, y, d, FRONT, FRONT + EYE_T).union(box(x - d / 2, x + d / 2, 0.5, y, FRONT, FRONT + EYE_T))
    ring = ring.edges("<Z or >Z").chamfer(0.5)
    return ring.cut(cyl(x, y, EYE_HOLE, FRONT - 1, FRONT + 9))


def screw(d, y0, y1):
    """Horizontal hole along y at the screw's position."""
    x, z = SCREW
    return cq.Workplane("XZ").circle(d / 2).extrude(-(y1 - y0)).translate((x, y0, z))


def outer(z0, z1):
    o = GAP + WALL
    return box(-o, W + o, -H - o, o, z0, z1).edges("|Z").fillet(3.0)


def shell():
    s = outer(FRONT, BACK).faces("<Z").edges().fillet(0.7)
    s = s.cut(box(-GAP, W + GAP, -H - GAP, GAP, 0, BACK))               # board and parts
    s = s.cut(box(0, W, -32.6, -1.9, GLASS - 0.1, 0))                     # glass
    s = s.cut(box(8.2, 18.8, -2.2, 0.15, GLASS - 0.1, 0))                 # cable
    s = s.cut(box(1.48, 25.52, -31.35, -7.3, FRONT - 1, 0))              # picture
    s = s.faces("<Z").edges("%LINE").edges(cq.selectors.BoxSelector((1, -31.8, FRONT - .1), (26, -6.8, FRONT + .1))).chamfer(0.5)
    s = s.union(eyelet())
    s = s.cut(screw(1.9, -1, 3)).cut(screw(3.2, GAP + WALL - 0.4, 3))     # head slightly recessed
    for x0 in TABS:                                                       # lid tabs
        s = s.cut(box(x0 - 0.15, x0 + 1.95, -H - GAP - WALL - 1, -H, 2.75 + UP, 3.75 + UP))
    s = s.cut(box(DOOR[0], DOOR[1], -H - 5, -H, 0.55 + UP, BACK + 1))          # the cell slides in here
    for side in (0, 1):                                                   # flexible buttons
        m = (lambda q: q.mirror("YZ", (W / 2, 0, 0))) if side else (lambda q: q)
        s = s.cut(m(box(-0.85, 0.2, -19.9, -14.5, 0.0, BACK + 1)))        # room for the plunger
        s = s.cut(m(box(-0.65, 0.2, -24.8, -19.9, 0.35 + UP, 3.4 + UP)))  # thinner hinge
        s = s.union(m(box(-1.65, -0.85, -19.9, -14.5, 0.35 + UP, 3.4 + UP)))
        s = s.union(m(box(-2.05, -1.6, -18.8, -15.8, 0.75 + UP, 2.9 + UP)))
        s = s.cut(m(box(-3, 0.2, -24.8, -14.1, -0.1 + UP, 0.35 + UP)))              # slits around the tongue
        s = s.cut(m(box(-3, 0.2, -24.8, -14.1, 3.4 + UP, 3.8 + UP)))
        s = s.cut(m(box(-3, 0.2, -14.5, -14.1, -0.1 + UP, 3.8 + UP)))
    return s


def lid():
    d = outer(BACK, BACK + LID).faces(">Z").edges().fillet(0.7)
    d = d.union(box(SCREW[0] - 2.2, SCREW[0] + 2.2, -3.9, -0.05, 1.2 + UP, BACK + 0.1))
    d = d.cut(screw(1.3, -3.4, 1))
    for x0 in TABS:
        d = d.union(box(x0, x0 + 1.8, -H - 0.05, -H + 0.8, 0.75 + UP, BACK + 0.1))   # also holds the board down
        d = d.union(box(x0, x0 + 1.8, -H - 0.7, -H + 0.5, 2.9 + UP, 3.6 + UP))
    d = d.union(box(DOOR[0] + 0.15, DOOR[1] - 0.15, -H - GAP - WALL, -H - GAP, 0.7 + UP, BACK + 0.1))
    d = d.union(cyl(*RESET, 3.4, 2.7 + UP, BACK + 0.1)).cut(cyl(*RESET, 1.6, 0, BACK + 9))
    for x0, x1, y0, y1 in ((7.1, 8.1, -1.9, -0.4), (18.9, 20.0, -2.6, -0.8)):
        d = d.union(box(x0, x1, y0, y1, 0.75 + UP, BACK + 0.1))
    return d


if __name__ == "__main__":
    for name, part in (("shell", shell()), ("lid", lid())):
        assert part.val().isValid() and part.solids().size() == 1, (name, part.solids().size())
        cq.exporters.export(part, f"case-{name}.step")
        flat = part.rotate((0, 0, 0), (1, 0, 0), 180) if name == "lid" else part
        cq.exporters.export(flat, f"case-{name}.stl", tolerance=0.02, angularTolerance=0.15)
        b = part.val().BoundingBox()
        print(name, f"{b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm, {part.val().Volume() * 1.27 / 1000:.1f} g in PETG")
