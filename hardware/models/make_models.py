"""Builds our own 3D models. Run in this directory:

    uv run --with cadquery --with scipy make_models.py

Coordinates are those of a KiCad model: x right, y up (KiCad boards have y down),
z = 0 on the surface the part sits on. Dimensions are in mm, from the datasheets.
"""
import math

import cadquery as cq
import numpy as np
from scipy.optimize import minimize

BLACK, DARK, STEEL, GOLD = (.06, .06, .07), (.13, .13, .14), (.5, .5, .52), (.75, .55, .15)


def box(x0, x1, y0, y1, z0, z1):
    x0, x1, y0, y1, z0, z1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1), min(z0, z1), max(z0, z1)
    return cq.Workplane("XY", origin=(x0, y0, z0)).box(x1 - x0, y1 - y0, z1 - z0, centered=False)


def union(parts):
    r = parts[0]
    for p in parts[1:]:
        r = r.union(p)
    return r


def save(name, **parts):
    a = cq.Assembly(name=name)
    for n, (shape, colour) in parts.items():
        a.add(shape, name=n, color=cq.Color(*colour))
    a.export(name + ".step")
    b = a.toCompound().BoundingBox()
    print(f"{name}: x {b.xmin:.2f}..{b.xmax:.2f} y {b.ymin:.2f}..{b.ymax:.2f} z {b.zmin:.2f}..{b.zmax:.2f}")


# ---- ADXL367, 2.2 x 2.3 x 0.87 LGA-12, pin 1 top left
def adxl367():
    pads = [box(s * .99, s * .73, y - .125, y + .125, 0, .03) for s in (-1, 1) for y in (-.75, -.25, .25, .75)]
    pads += [box(x - .125, x + .125, s * 1.04, s * .78, 0, .03) for s in (-1, 1) for x in (-.25, .25)]
    mark = cq.Workplane("XY", origin=(-.8, .85, .86)).circle(.12).extrude(.01)
    body = box(-1.1, 1.1, -1.15, 1.15, .02, .87).cut(mark)
    for p in pads:
        body = body.cut(p)
    save("ADXL367_LGA-12_2.2x2.3mm", body=(body, DARK), pin1=(mark, (.95, .95, .95)), pads=(union(pads), GOLD))


# ---- 32.768 kHz crystal Micro Crystal CM8V-T1A, 2.0 x 1.2 x 0.6
def crystal():
    ends = union([box(s * 1.0, s * .5, -.55, .55, 0, .05) for s in (-1, 1)])
    base = box(-1, 1, -.6, .6, 0, .4).cut(ends)
    lid = box(-.88, .88, -.48, .48, .4, .6).edges("|Z").fillet(.1)
    save("Crystal_SMD_2012-2Pin_2.0x1.2mm", base=(base, (.3, .27, .25)), lid=(lid, STEEL), pads=(ends, GOLD))


# ---- Walsin RFECA3216060A1T, pin 1 (feed) at +x, its marking lies near pin 1
def antenna():
    ends = union([box(s * 1.55, s * 1.3, -.8, .8, 0, .6) for s in (-1, 1)])
    mark = union([box(.75, 1.05, -.18, .12, .59, .6), box(.0, .62, .12, .24, .59, .6),
                  box(.0, .62, -.4, -.05, .59, .6).cut(box(.14, .48, -.29, -.16, .58, .61))])
    top = box(-1.3, 1.3, -.8, .8, .55, .6).cut(mark)
    save("RFECA3216060A1T", core=(box(-1.3, 1.3, -.8, .8, 0, .55), (.88, .88, .86)), top=(top, (.05, .45, .95)),
         mark=(mark, (.93, .93, .93)), ends=(ends, STEEL))


# ---- Hirose FH34SRJ-10S-0.5SH, contacts at +y (KiCad -y), cable from -y, actuator closed
CONN_FRONT, CONN_STOP, CONN_Z = -1.80, -.10, .33  # front edge, where the cable tip stops, underside of the cable


def connector():
    body = box(-3.5, 3.5, -.95, 1.05, .03, 1.0).union(box(-3.1, 3.1, CONN_FRONT, -.9, .03, 1.0))
    body = body.cut(box(-2.765, 2.765, -3, CONN_STOP, CONN_Z - .02, CONN_Z + .34))
    act = box(-3.15, 3.15, 0, 1.1, .7, 1.1).union(box(-3.15, 3.15, 1.05, 2.03, .4, .95))
    act = act.cut(box(-4, 4, 0, 3, .95, 2))
    act = act.cut(cq.Workplane("YZ", origin=(-4, 0, 0)).polyline([(1.6, .3), (2.1, .3), (2.1, .65)]).close().extrude(8))
    leads = union([box(x - .075, x + .075, 1.0, 1.4, 0, .15) for x in np.arange(10) * .5 - 2.25])
    tabs = union([box(s * 3.265, s * 3.115, -1.5, -1.0, 0, .55).union(box(s * 3.265, s * 3.115, -1.0, -.7, .1, .55)) for s in (-1, 1)])
    body = body.cut(box(-3.15, 3.15, 0, 1.2, .7, 1.1)).cut(leads).cut(tabs)
    save("FH34SRJ-10S-0.5SH", body=(body, DARK), actuator=(act, BLACK), leads=(leads, GOLD), tabs=(tabs, STEEL))


# ---- MPD BC-2003, 0.25 mm strap, 3.56 mm high. The contact springs are simplified.
def clip():
    t, top, w = .25, 3.56, 9.53
    strap = box(-10.35, 10.35, -w / 2, w / 2, top - t, top)
    strap = strap.edges("|Z").fillet(.6)
    for s in (-1, 1):
        strap = strap.union(box(s * 10.35, s * 10.1, -2.525, 2.525, 0, top))
        foot = cq.Workplane("XY").polyline([(s * 10.1, -2.525), (s * 12, -2.525), (s * 12.7, -1.825), (s * 12.7, 1.825),
                                            (s * 12, 2.525), (s * 10.1, 2.525)]).close().extrude(t)
        strap = strap.union(foot)
        # slots around the two spring tongues
        for y in (-1.6, 1.6):
            strap = strap.cut(box(s * 2.5, s * 8, y - .2, y + .2, 3, 4))
        strap = strap.cut(box(s * 2.5, s * 2.9, -1.8, 1.8, 3, 4))
    save("BatteryClip_MPD_BC-2003", strap=(strap, (.5, .48, .43)))


# ---- CR2032, negative face down
def cell():
    can = cq.Workplane("XY", origin=(0, 0, .3)).circle(10).extrude(2.9).faces(">Z").edges().fillet(.4)
    ring = cq.Workplane("XY", origin=(0, 0, .15)).circle(9.3).circle(8.8).extrude(.15)
    neg = cq.Workplane("XY").circle(8.8).extrude(.3)
    plus = box(-.25, .25, 5.2, 7.2, 3.19, 3.2).union(box(-1, 1, 5.95, 6.45, 3.19, 3.2))
    save("Battery_CR2032", can=(can.cut(plus), (.55, .55, .57)), ring=(ring, BLACK), negative=(neg, (.7, .7, .72)),
         plus=(plus, (.35, .35, .37)))


# ---- Display and cable. Origin (13.5, 17.5) on the board, whose top left corner is (0, 0).
OX, OY, BOARD, GLUE = 13.5, 17.5, .6, .1
GLASS_Y, GLASS_H, GLASS_W = 4.4, 30.3, 26.6
BACK = -BOARD - GLUE
Z_TFT = BACK - .115 - .25          # front of the rear glass: the cable is bonded here
Z_TOP = Z_TFT - .15
Z_FRONT = BACK - .741


def bbox(x0, x1, y0, y1, z0, z1):  # box in board coordinates
    return box(x0 - OX, x1 - OX, OY - y0, OY - y1, z0, z1)


def picture():
    """32 x 32 cells: a Tetris field, as the wearer's audience sees it."""
    g = np.zeros((32, 32), bool)
    g[1:31, 5] = g[1:31, 26] = g[30, 5:27] = True
    def block(cx, cy):  # 2x2 cell with a hole, in a 10 x 14 field
        x, y = 6 + 2 * cx, 2 + 2 * cy
        g[y:y + 2, x:x + 2] = True
    for cx, cy in [(4, 2), (5, 2), (6, 2), (5, 3),                       # falling T
                   (0, 13), (1, 13), (2, 13), (3, 13), (4, 13), (6, 13), (7, 13), (8, 13), (9, 13),
                   (0, 12), (1, 12), (3, 12), (4, 12), (6, 12), (7, 12), (9, 12),
                   (0, 11), (3, 11), (7, 11), (9, 11), (9, 10), (9, 9)]:
        block(cx, cy)
    return g


def display():
    x0, x1 = OX - GLASS_W / 2, OX + GLASS_W / 2
    y0, y1 = GLASS_Y, GLASS_Y + GLASS_H
    pol = (OX - 12.8, OX + 12.8, y1 - .5 - 27.2, y1 - .5)
    ay = y0 + 17.23                                  # centre of the active area, from the cable edge
    aa = (OX - 11.52, OX + 11.52, ay - 11.52, ay + 11.52)
    active = bbox(*aa, Z_FRONT, Z_FRONT + .05)
    c, runs = 23.04 / 32, []
    for r, row in enumerate(picture()):
        start = None
        for i in range(33):
            on = i < 32 and row[i]
            if on and start is None:
                start = i
            if not on and start is not None:         # seen from the front, x is mirrored
                runs.append(bbox(aa[1] - start * c, aa[1] - i * c, aa[2] + r * c, aa[2] + (r + 1) * c, Z_FRONT, Z_FRONT + .02))
                start = None
    black = union(runs).clean()
    save("LS013B7DH03_display",
         rear_polariser=(bbox(*pol, BACK, BACK - .115), (.45, .47, .47)),
         rear_glass=(bbox(x0, x1, y0, y1, BACK - .115, Z_TFT), (.3, .42, .4)),
         front_glass=(bbox(x0, x1, y0 + 1.6, y1, Z_TFT, Z_TOP), (.38, .5, .48)),
         front_polariser=(bbox(*pol, Z_TOP, Z_FRONT).cut(active), (.16, .17, .17)),
         active_area=(active.cut(black), (.5, .54, .5)),
         pixels=(black, (.06, .07, .07)))


CABLE_T, CABLE_L, STIFF_L, BEND_START = .1, 13.63, 4.5, .8
SLOT_TOP, SLOT_BOTTOM = 2.8, 4.6
TIP_Y = 12.4 - .10                                   # connector centre and its stop


def cable_path(tip=TIP_Y, n=110, clear=.1):
    """Neutral line of the cable from the bend start to the stiffener, as board y and z.

    The cable has its true length and takes the shape with the least bending energy, held
    flat at the glass and at the stiffener, clear of the slot and the board.
    """
    h = CABLE_T / 2
    ys, zs = GLASS_Y - BEND_START, Z_TFT - h
    ye, ze = tip - STIFF_L, CONN_Z + h
    ds = (CABLE_L - STIFF_L - BEND_START) / n

    def pts(t):
        return ys + np.cumsum(np.cos(t)) * ds, zs + np.cumsum(np.sin(t)) * ds

    def energy(t):
        return (np.sum(np.diff(t) ** 2) + 2 * (t[0] - np.pi) ** 2 + 2 * t[-1] ** 2) / ds

    def grad(t):
        d, g = np.diff(t), np.zeros_like(t)
        g[1:] += 2 * d
        g[:-1] -= 2 * d
        g[0] += 4 * (t[0] - np.pi)
        g[-1] += 4 * t[-1]
        return g / ds

    def free(t):
        y, z = pts(t)
        a = slice(0, n // 3)
        slot = np.where((z[a] > -BOARD - .05) & (z[a] < .05), y[a] - SLOT_TOP - h - clear, 1)
        return np.concatenate([z[n // 3:] - h, slot, ds / .5 - np.abs(np.diff(t))])

    def ends(t):
        y, z = pts(t)
        return [y[-1] - ye, z[-1] - ze]

    x = np.linspace(0, 1, n)
    t0 = np.pi * (1 - np.clip(x * 1.6, 0, 1)) - .8 * np.sin(np.pi * np.clip((x - .3) / .7, 0, 1))
    r = minimize(energy, t0, jac=grad, method="SLSQP", options=dict(maxiter=800, ftol=1e-7),
                 constraints=[dict(type="eq", fun=ends), dict(type="ineq", fun=free)])
    assert r.success, r.message
    y, z = pts(r.x)
    k = np.abs(np.diff(r.x)) / ds
    return np.r_[ys, y], np.r_[zs, z], np.r_[np.pi, (r.x[1:] + r.x[:-1]) / 2, 0], k, ds


def cable():
    y, z, t, k, ds = cable_path()
    s = BEND_START + np.arange(len(y)) * ds
    late = k[int((6 - BEND_START) / ds):]
    print(f"cable: tip at y={TIP_Y:.2f}, top of the loop z={z.max() + .05:.2f}, nearest to the hook y={y.min() - .05:.2f}, "
          f"smallest inner radius {1 / k.max() - .05:.2f}, beyond 6 mm from the glass {1 / late.max() - .05:.2f}")
    h = CABLE_T / 2

    def strip(a, b, half):
        """Cable between path indices a and b, |x| < half."""
        i = sorted({*range(a, b, 3), b})
        off = lambda sgn: [(OY - (y[j] - sgn * h * math.sin(t[j])), z[j] + sgn * h * math.cos(t[j])) for j in i]
        w = cq.Workplane("YZ", origin=(-half, 0, 0))
        o, n = off(1), off(-1)
        return w.moveTo(*o[0]).spline(o[1:], includeCurrent=True).lineTo(*n[-1]).spline(n[::-1][1:], includeCurrent=True).close().extrude(2 * half)

    idx = lambda v: int(round((v - BEND_START) / ds))
    a, b, c, e = idx(3.7), idx(4.85), idx(5.75), len(y) - 1
    film = [bbox(OX - 4.735, OX + 4.735, GLASS_Y + 1.09, GLASS_Y - BEND_START, Z_TFT, Z_TFT - CABLE_T),
            strip(0, a, 4.735), strip(a, b, 4.3), strip(b, c, 4.735), strip(c, e, 2.75)]
    sy = TIP_Y - STIFF_L
    film.append(bbox(OX - 2.75, OX + 2.75, sy, TIP_Y, CONN_Z + .01, CONN_Z + .1))
    film.append(bbox(OX - 2.75, OX + 2.75, sy, TIP_Y - 3.3, CONN_Z, CONN_Z + .02))
    fingers = union([bbox(OX + x - .15, OX + x + .15, TIP_Y - 3.3, TIP_Y, CONN_Z, CONN_Z + .01) for x in np.arange(10) * .5 - 2.25])
    stiff = bbox(OX - 2.75, OX + 2.75, sy, TIP_Y, CONN_Z + .1, CONN_Z + .3)
    save("LS013B7DH03_cable", film=(cq.Compound.makeCompound([f.val() for f in film]), (.65, .3, .04)),
         stiffener=(stiff, (.15, .25, .45)), fingers=(fingers, GOLD))


if __name__ == "__main__":
    for f in (adxl367, crystal, antenna, connector, clip, cell, display, cable):
        f()
