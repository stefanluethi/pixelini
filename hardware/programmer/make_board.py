"""Makes the programming adapter: schematic and board (KiCad 10). Overwrites both files.

Run in this folder:  python make_board.py [seed]      (needs g++ for the router; takes a minute)
Only the files for the maker, after changes in KiCad:  python make_board.py production
Coordinates are those of the wearable's board seen from its parts side, so the spring pins sit exactly
above its pads J2. The board is used twice: once with parts, once bare as a guide for the pins.
"""
import json, math, os, re, subprocess, sys, tempfile, uuid, zipfile
import pcbnew as k

NAME = "pixelini-programmer"
FP, SYM = "/usr/share/kicad/footprints/", "/usr/share/kicad/symbols/"
OUT = (3.0, -1.6, 27.0, 26.8)
SCREWS = ((5.2, 2.2), (24.5, 8.0), (5.0, 24.2), (24.6, 24.2))
TRACK, VIA, DRILL, CLEAR = .2, .6, .3, .15
PINS = {1: "VBAT", 2: "SWDIO", 3: "SWCLK", 4: "RESETn", 5: "UART_TX", 6: "UART_RX", 7: "GND"}
# ref, value, symbol, footprint, nets, schematic position, board position, rotation
PARTS = [
    ("J1", "spring pins P50-B1", "Connector_Generic:Conn_01x07", "Programmer:Pogo_1x07", PINS, (40, 45), None, 0),
    ("J2", "J-Link, Cortex 10 pin", "Connector_Generic:Conn_02x05_Odd_Even", "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical",
     {1: "VBAT", 2: "SWDIO", 3: "GND", 4: "SWCLK", 5: "GND", 9: "GND", 10: "RESETn"}, (90, 45), (11.1, 11.1), 90),
    # pins 3 and 5 of the kit have 3.3 V and 5 V that its current measurement doesn't see: not connected
    ("J3", "starter kit, Simplicity connector", "Connector_Generic:Conn_02x10_Odd_Even", "Connector_PinHeader_1.27mm:PinHeader_2x10_P1.27mm_Vertical",
     {1: "VMCU", 2: "KIT_TX", 4: "KIT_RX", **dict.fromkeys((7, 9, 11, 13, 15), "GND")}, (150, 45), (9.285, 19.4), 90),
    ("JP1", "supply from the kit", "Connector_Generic:Conn_01x02", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
     {1: "VMCU", 2: "VBAT"}, (200, 45), (5.1, 9.2), 0),
    ("R1", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", {1: "KIT_RX", 2: "UART_TX"}, (40, 95), (22.5, 12.0), 0),
    ("R2", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", {1: "KIT_TX", 2: "UART_RX"}, (60, 95), (22.5, 14.4), 0),
]
NS = uuid.UUID("6f2b7a52-3f0e-4c57-9d0b-0d6a4f1b7c11")
uid = lambda *a: str(uuid.uuid5(NS, "/".join(map(str, a))))
ROOT = uid("root")
mm = lambda x, y: k.VECTOR2I(k.FromMM(100 + x), k.FromMM(50 + y))


def symbol(full):
    """Text of one symbol of KiCad's libraries under its full name, and its pins: number, x, y, angle."""
    lib, name = full.split(":")
    t = open(SYM + lib + ".kicad_sym").read()

    def cut(n):
        i = t.index(f'(symbol "{n}"'); depth = 0
        for j in range(i, len(t)):
            depth += (t[j] == "(") - (t[j] == ")")
            if depth == 0: return t[i:j + 1]
    s = cut(name); m = re.search(r'\(extends "([^"]+)"\)', s)
    if m: s = cut(m[1]).replace(f'(symbol "{m[1]}"', f'(symbol "{name}"').replace(f'(symbol "{m[1]}_', f'(symbol "{name}_')
    pins = [(n, float(x), float(y), int(a)) for x, y, a, n in
            re.findall(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(number "(\w+)"', s, re.S)]
    return s.replace(f'(symbol "{name}"', f'(symbol "{full}"', 1), pins


def schematic():
    libs, body = {}, []
    grid = lambda v: round(round(v / 1.27) * 1.27, 3)

    def place(ref, val, sym, fp, nets, X, Y, power=False):
        libs[sym], pins = symbol(sym)
        nets = {str(a): b for a, b in nets.items()}
        assert set(nets) <= {p[0] for p in pins}, (ref, pins)
        top = max(p[2] for p in pins)
        prop = lambda key, v, dy, hide="": f'(property "{key}" "{v}" (at {X} {Y - top - 6 + dy} 0) {hide} (effects (font (size 1.27 1.27))))'
        body.append(f'(symbol (lib_id "{sym}") (at {X} {Y} 0) (unit 1) (exclude_from_sim no) (in_bom {"no" if power else "yes"}) '
                    f'(on_board yes) (dnp no) (uuid "{uid(ref)}") {prop("Reference", ref, 0, "(hide yes)" if power else "")} {prop("Value", val, 2)} '
                    f'{prop("Footprint", fp, 0, "(hide yes)")} ' +
                    " ".join(f'(pin "{p[0]}" (uuid "{uid(ref, p[0])}"))' for p in pins) +
                    f' (instances (project "{NAME}" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
        seen = set()
        for n, x, y, a in pins:
            at = (round(X + x, 3), round(Y - y, 3))
            if at in seen: continue
            seen.add(at)
            if n in nets:
                body.append(f'(global_label "{nets[n]}" (shape passive) (at {at[0]} {at[1]} {(a + 180) % 360}) (effects (font (size 1.27 1.27)) '
                            f'(justify {"left" if (a + 180) % 360 in (0, 90) else "right"})) (uuid "{uid(ref, n, "l")}"))')
            else:
                body.append(f'(no_connect (at {at[0]} {at[1]}) (uuid "{uid(ref, n, "n")}"))')

    for ref, val, sym, fp, nets, at, _, _ in PARTS: place(ref, val, sym, fp, nets, *map(grid, at))
    body.append(f'(text "JP1 open: the wearable runs from its cell. JP1 closed: the kit supplies 3.3 V and measures the current.\\nTake the cell out before JP1 is closed." '
                f'(exclude_from_sim no) (at 100 155 0) (effects (font (size 2 2)) (justify left)) (uuid "{uid("t")}"))')
    open(NAME + ".kicad_sch", "w").write(
        f'(kicad_sch (version 20250114) (generator "make_board") (generator_version "9.0") (uuid "{ROOT}") (paper "A4") '
        f'(title_block (title "Pixelini programming adapter")) (lib_symbols ' + "\n".join(libs.values()) + ")\n" + "\n".join(body) +
        '\n(sheet_instances (path "/" (page "1"))) (embedded_fonts no))\n')


def netlist():
    """(reference, pin) -> net name, as KiCad reads the schematic."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", d + "/n", NAME + ".kicad_sch"], check=True, stdout=subprocess.DEVNULL)
        t = open(d + "/n").read()
    r = {}
    for part in re.split(r'\(net\s+\(code', t)[1:]:
        name = re.search(r'\(name "([^"]*)"', part)[1]
        for a, b in re.findall(r'\(node\s+\(ref "([^"]*)"\)\s+\(pin "([^"]*)"', part): r[a, b] = name
    return r


def text(b, s, x, y, size=1.0, layer=k.F_SilkS, just=k.GR_TEXT_H_ALIGN_CENTER):
    t = k.PCB_TEXT(b); t.SetText(s); t.SetPosition(mm(x, y)); t.SetLayer(layer)
    t.SetTextSize(k.VECTOR2I(k.FromMM(size), k.FromMM(size))); t.SetTextThickness(k.FromMM(.15)); t.SetHorizJustify(just)
    b.Add(t)


def save_footprint(f):
    os.makedirs("Programmer.pretty", exist_ok=True)
    c = k.FOOTPRINT(f); c.SetReference("REF**"); c.SetValue("Pogo_1x07"); c.SetPosition(k.VECTOR2I(0, 0))
    k.PCB_IO_MGR.FindPlugin(k.PCB_IO_MGR.KICAD_SEXP).FootprintSave("Programmer.pretty", c)
    open("fp-lib-table", "w").write('(fp_lib_table (version 7) (lib (name "Programmer")(type "KiCad")(uri "${KIPRJMOD}/Programmer.pretty")(options "")(descr "")))\n')


def project():
    """0.15 mm clearance, as between the pins' pads. The usual limit of the makers is 0.127 mm."""
    cls = dict(name="Default", clearance=.15, track_width=.25, via_diameter=VIA, via_drill=DRILL, priority=2147483647)
    json.dump({"board": {"design_settings": {"rules": {"min_clearance": .15, "min_track_width": .2, "min_copper_edge_clearance": .3,
               "min_hole_clearance": .2, "min_hole_to_hole": .25, "min_through_hole_diameter": .3}}}, "meta": {"filename": NAME + ".kicad_pro", "version": 3},
               "net_settings": {"classes": [cls], "meta": {"version": 4}}}, open(NAME + ".kicad_pro", "w"), indent=2)


def board(seed):
    b = k.CreateEmptyBoard()
    names = netlist(); nets = {}
    for n in dict.fromkeys(names.values()): nets[n] = k.NETINFO_ITEM(b, n); b.Add(nets[n])

    pogo = k.FOOTPRINT(b)
    dev = k.LoadBoard("../pixelini.kicad_pcb").FindFootprintByReference("J2")
    pogo.SetPosition(dev.FindPadByNumber("1").GetPosition())
    for p in dev.Pads():                                   # positions straight from the wearable's board
        q = k.PAD(pogo); q.SetNumber(p.GetNumber()); q.SetAttribute(k.PAD_ATTRIB_PTH); q.SetLayerSet(k.PAD.PTHMask())
        q.SetShape(k.PAD_SHAPE_RECT if p.GetNumber() == "1" else k.PAD_SHAPE_CIRCLE)
        q.SetSize(k.VECTOR2I(k.FromMM(1.1), k.FromMM(1.1))); q.SetDrillSize(k.VECTOR2I(k.FromMM(.8), k.FromMM(.8)))
        q.SetPosition(p.GetPosition()); pogo.Add(q)
        assert PINS[int(p.GetNumber())] == p.GetNetname().lstrip("/"), p.GetNetname()
    pogo.SetFPIDAsString("Programmer:Pogo_1x07"); save_footprint(pogo)
    lib = lambda s: k.FootprintLoad(FP + s.split(":")[0] + ".pretty", s.split(":")[1])
    for ref, val, sym, fp, net, _, at, rot in PARTS:
        f = pogo if ref == "J1" else lib(fp)
        f.SetReference(ref); f.SetValue(val); f.SetFPIDAsString(fp); f.SetPath(k.KIID_PATH("/" + uid(ref)))
        f.Reference().SetVisible(False); f.Value().SetVisible(False)
        if ref == "J1": f.SetAttributes(k.FP_THROUGH_HOLE)
        b.Add(f)
        if at: f.SetPosition(mm(*at)); f.SetOrientationDegrees(rot)
        if ref in ("J2", "J3", "JP1"):
            for g in list(f.GraphicalItems()):
                if g.GetLayer() == k.F_SilkS: f.Delete(g)
        for p in f.Pads():
            if p.GetNumber(): p.SetNet(nets[names[ref, p.GetNumber()]]) if (ref, p.GetNumber()) in names else None
    x0, y0, x1, y1 = OUT
    r = k.PCB_SHAPE(b, k.SHAPE_T_RECT); r.SetStart(mm(x0, y0)); r.SetEnd(mm(x1, y1)); r.SetLayer(k.Edge_Cuts); r.SetWidth(k.FromMM(.1)); b.Add(r)
    for i, s in enumerate(SCREWS):
        h = lib("MountingHole:MountingHole_2.2mm_M2"); h.SetReference(f"H{i + 1}"); h.SetPosition(mm(*s))
        h.Reference().SetVisible(False); h.Value().SetVisible(False); h.SetAttributes(k.FP_BOARD_ONLY | k.FP_EXCLUDE_FROM_BOM | k.FP_EXCLUDE_FROM_POS_FILES); b.Add(h)

    route(b, seed)
    for layer in (k.F_Cu, k.B_Cu):
        z = k.ZONE(b); z.SetLayer(layer); z.SetNet(nets["GND"]); z.SetLocalClearance(k.FromMM(.2)); z.SetMinThickness(k.FromMM(.2))
        z.SetThermalReliefGap(k.FromMM(.2)); z.SetThermalReliefSpokeWidth(k.FromMM(.3)); z.SetIslandRemovalMode(k.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline(); o.NewOutline()
        for x, y in ((x0 + .3, y0 + .3), (x1 - .3, y0 + .3), (x1 - .3, y1 - .3), (x0 + .3, y1 - .3)): o.Append(mm(x, y))
        b.Add(z)
    for f in b.GetFootprints():
        for q in f.Pads():       # no room for the spokes of a thermal relief: these have their tracks
            if q.GetNetname() == "GND" and f.GetReference() in ("J1", "J2", "J3"): q.SetLocalZoneConnection(k.ZONE_CONNECTION_NONE)
    k.ZONE_FILLER(b).Fill(b.Zones())
    # more vias where both sides are ground
    items = [q for f in b.GetFootprints() for q in f.Pads()] + list(b.GetTracks())
    for iy in range(-1, 31):
        for ix in range(4, 27):
            p = mm(ix, iy)
            if ix % 2 or iy % 2 or any(math.hypot(ix - x, iy - y) < 2.5 for x, y in SCREWS): continue
            if not all(z.HitTestFilledArea(z.GetLayer(), p, -k.FromMM(.25)) or z.HitTestFilledArea(z.GetLayer(), p) for z in b.Zones()): continue
            if any(q.GetEffectiveShape(l).Collide(p, k.FromMM(.52)) for q in items for l in (k.F_Cu, k.B_Cu) if q.IsOnLayer(l)): continue
            if any(abs(math.hypot(p.x - q.GetPosition().x, p.y - q.GetPosition().y)) < k.FromMM(1) for q in items if q.GetClass() == "PAD" and q.GetDrillSize().x): continue
            v = k.PCB_VIA(b); v.SetPosition(p); v.SetWidth(k.FromMM(VIA)); v.SetDrill(k.FromMM(DRILL)); v.SetNet(nets["GND"]); b.Add(v)
    k.ZONE_FILLER(b).Fill(b.Zones())

    # outlines of shrouded headers, 5 mm wide, with the notch on the side of the odd pins
    for xc, yc, w, name in ((13.64, 10.465, 12.1, "J-LINK"), (15.0, 18.765, 19.2, "STARTER KIT")):
        l, r, t, u = xc - w / 2, xc + w / 2, yc - 2.5, yc + 2.5
        for a, c in (((l, t), (r, t)), ((r, t), (r, u)), ((r, u), (xc + 1.2, u)), ((xc - 1.2, u), (l, u)), ((l, u), (l, t))):
            s = k.PCB_SHAPE(b, k.SHAPE_T_SEGMENT); s.SetStart(mm(*a)); s.SetEnd(mm(*c)); s.SetLayer(k.F_SilkS); s.SetWidth(k.FromMM(.15)); b.Add(s)
        text(b, name, xc, yc - 3.4 if w < 15 else yc + 3.5)
    text(b, "1", 9.8, 11.4); text(b, "1", 8.0, 19.7)
    text(b, "pixelini", 12.0, 2.4)
    left = k.GR_TEXT_H_ALIGN_LEFT
    text(b, "KIT 3V", 3.3, 7.0, .8, just=left); text(b, "NO CELL", 3.4, 14.0, .8, just=left)
    text(b, "TX", 25.6, 12.0, .8); text(b, "RX", 25.6, 14.4, .8)
    k.SaveBoard(NAME + ".kicad_pcb", b)


def route(b, seed):
    """Routes all nets with ../generator/rt/router.cpp. The filled areas come on top."""
    ox, oy = 100, 50 + OUT[1]
    X, Y = (lambda v: k.ToMM(v) - ox), (lambda v: k.ToMM(v) - oy)
    lines = [f'net {n.GetNetCode()} {0} {n.GetNetname()}' for c, n in b.GetNetsByNetcode().items()
             if c and "unconnected" not in n.GetNetname()]
    circle = lambda net, x, y, r: lines.append(f"poly {net} 3 2 16 " + " ".join(f"{x + r * math.cos(a * math.pi / 8):.4f} {y + r * math.sin(a * math.pi / 8):.4f}" for a in range(16)))
    for f in b.GetFootprints():
        for q in f.Pads():
            x, y = X(q.GetPosition().x), Y(q.GetPosition().y); hole = k.ToMM(q.GetDrillSize().x) / 2; net = q.GetNetCode()
            front, back = q.IsOnLayer(k.F_Cu), q.IsOnLayer(k.B_Cu)
            if front or back:
                s = k.SHAPE_POLY_SET(); q.TransformShapeToPolygon(s, k.F_Cu if front else k.B_Cu, 0, k.FromMM(.005), k.ERROR_INSIDE)
                c = s.Outline(0); pts = [c.CPoint(i) for i in range(c.PointCount())]
                lines.append(f"poly {net} {front | back << 1} 0 {len(pts)} " + " ".join(f"{X(p.x):.4f} {Y(p.y):.4f}" for p in pts))
            if hole: circle(net, x, y, hole)
    for x, y in SCREWS: lines.append(f"keep 1 {x - 2} {y - 2 - OUT[1]} {x + 2} {y + 2 - OUT[1]}")
    with tempfile.TemporaryDirectory() as d:
        size = dict(BX0=OUT[0], BX1=OUT[2], BY1=OUT[3] - OUT[1], NOTCH=0, TRACK=TRACK, VIA=VIA, DRILL=DRILL, CLEAR=CLEAR + .006)
        subprocess.run(["g++", "-O2", "-w", "-o", d + "/router", "../generator/rt/router.cpp"] + [f"-D{a}={v}" for a, v in size.items()], check=True)
        open(d + "/in", "w").write("\n".join(lines))
        subprocess.run([d + "/router", d + "/in", d + "/out"] + seed, check=False)
        result = open(d + "/out").read().splitlines()
    at = lambda q: k.VECTOR2I(k.FromMM(q[1] + ox), k.FromMM(q[2] + oy))

    def via(net, p):
        v = k.PCB_VIA(b); v.SetPosition(p); v.SetWidth(k.FromMM(VIA)); v.SetDrill(k.FromMM(DRILL)); v.SetNet(net); b.Add(v)
    for line in result:
        n, *q = line.split(); net = b.FindNet(n); q = [(int(a), float(x), float(y)) for a, x, y in (z.split(",") for z in q)]
        i = 0
        while i < len(q) - 1:
            a, c = q[i], q[i + 1]; i += 1
            if a[0] != c[0]: via(net, at(a)); continue
            d = (round(c[1] - a[1], 3), round(c[2] - a[2], 3))
            while i < len(q) - 1 and q[i + 1][0] == a[0] and (round(q[i + 1][1] - q[i][1], 3), round(q[i + 1][2] - q[i][2], 3)) == d: i += 1
            t = k.PCB_TRACK(b); t.SetStart(at(a)); t.SetEnd(at(q[i])); t.SetWidth(k.FromMM(TRACK)); t.SetLayer((k.F_Cu, k.B_Cu)[a[0]]); t.SetNet(net); b.Add(t)


def production():
    """gerbers.zip for the maker."""
    pcb = NAME + ".kicad_pcb"; run = lambda *a: subprocess.run(["kicad-cli", "pcb", "export", *a, pcb], check=True, stdout=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory() as d:
        run("gerbers", "-o", d + "/", "-l", "F.Cu,B.Cu,F.SilkS,F.Mask,B.Mask,Edge.Cuts", "--subtract-soldermask", "--no-protel-ext")
        run("drill", "-o", d + "/", "--format", "excellon", "--excellon-separate-th")
        with zipfile.ZipFile("gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(os.listdir(d)): z.write(d + "/" + f, f)


if __name__ == "__main__":
    if sys.argv[1:] != ["production"]: project(); schematic(); board(sys.argv[1:])
    production()
