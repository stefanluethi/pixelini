"""Makes the programming adapter: schematic and board (KiCad 10). Overwrites both files.

Run in this folder:  python make_board.py [seed]      (needs g++ for the router; takes a minute)
Only the files for the maker, after changes in KiCad:  python make_board.py production
Coordinates are those of the wearable's board seen from its parts side, so the spring pins sit exactly
above its pads J2. The board is used twice: once with parts, once bare as a guide for the pins.
"""
import csv, json, math, os, re, subprocess, sys, tempfile, uuid, zipfile
import pcbnew as k

NAME = "weartube-programmer"
FP, SYM = "/usr/share/kicad/footprints/", "/usr/share/kicad/symbols/"
OUT = (3.0, -1.6, 27.0, 31.4)
SCREWS = ((5.2, 2.2), (24.5, 8.0), (5.0, 28.6), (24.6, 28.6))
TRACK, VIA, DRILL, CLEAR = .2, .6, .3, .15
C, R = "Capacitor_SMD:C_0603_1608Metric", "Resistor_SMD:R_0603_1608Metric"
PINS = {1: "VBAT", 2: "SWDIO", 3: "SWCLK", 4: "RESETn", 5: "UART_TX", 6: "UART_RX", 7: "GND"}
USB = {**dict.fromkeys(("A1", "A12", "B1", "B12", "SH"), "GND"), **dict.fromkeys(("A4", "A9", "B4", "B9"), "VBUS"),
       "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM"}
# ref, value, symbol, footprint, LCSC number, nets, schematic position, board position, rotation
PARTS = [
    ("J1", "spring pins P50-B1", "Connector_Generic:Conn_01x07", "Programmer:Pogo_1x07", "", PINS, (40, 40), None, 0),
    ("J2", "J-Link, Cortex 10 pin", "Connector_Generic:Conn_02x05_Odd_Even", "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical", "",
     {1: "VBAT", 2: "SWDIO", 3: "GND", 4: "SWCLK", 5: "GND", 9: "GND", 10: "RESETn"}, (80, 40), (10.5, 11.1), 90),
    ("J3", "USB-C TYPE-C-31-M-12", "Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", "C165948", USB, (40, 90), (13.5, 27.75), 0),
    ("U1", "CP2102N-A02-GQFN24R", "Interface_USB:CP2102N-Axx-xQFN24", "Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm", "C969151",
     {2: "GND", 25: "GND", 3: "USB_DP", 4: "USB_DM", 5: "VDD33", 6: "VDD33", 7: "VBUS", 8: "VBUS_SENSE", 9: "RSTn", 20: "CP_RXD", 21: "CP_TXD"}, (130, 90), (13.5, 18.0), 90),
    ("U2", "XC6206P302MR-G", "Regulator_Linear:XC6206PxxxMR", "Package_TO_SOT_SMD:SOT-23-3", "C9972", {1: "GND", 2: "V30", 3: "VBUS"}, (190, 40), (22.5, 17.6), 0),
    ("SW1", "MSK12C02", "Switch:SW_SPDT", "Button_Switch_SMD:SW_SPDT_Shouhan_MSK12C02", "C431541", {1: "LED_A", 2: "V30", 3: "VBAT"}, (230, 40), (4.8, 17.5), 270),
    ("D1", "yellow", "Device:LED", "LED_SMD:LED_0603_1608Metric", "C72038", {1: "LED_K", 2: "LED_A"}, (230, 65), (5.9, 25.0), 0),
    ("R8", "1k", "Device:R", R, "C21190", {1: "LED_K", 2: "GND"}, (255, 65), (4.9, 10.0), 90),
    ("R1", "5.1k", "Device:R", R, "C23186", {1: "CC1", 2: "GND"}, (75, 90), (11.0, 21.7), 180),
    ("R2", "5.1k", "Device:R", R, "C23186", {1: "CC2", 2: "GND"}, (90, 90), (20.5, 22.0), 0),
    ("R3", "22k", "Device:R", R, "C31850", {1: "VBUS", 2: "VBUS_SENSE"}, (180, 90), (18.7, 17.4), 180),
    ("R4", "47k", "Device:R", R, "C25819", {1: "VBUS_SENSE", 2: "GND"}, (195, 90), (18.7, 15.8), 0),
    ("R5", "1k", "Device:R", R, "C21190", {1: "RSTn", 2: "VDD33"}, (210, 90), (18.7, 14.2), 0),
    ("R6", "1k", "Device:R", R, "C21190", {1: "UART_TX", 2: "CP_RXD"}, (225, 90), (9.35, 16.6), 0),
    ("R7", "1k", "Device:R", R, "C21190", {1: "UART_RX", 2: "CP_TXD"}, (240, 90), (9.35, 18.4), 0),
    ("C1", "4.7uF", "Device:C", C, "C19666", {1: "VBUS", 2: "GND"}, (180, 120), (18.7, 20.5), 0),
    ("C2", "100nF", "Device:C", C, "C14663", {1: "VBUS", 2: "GND"}, (195, 120), (18.7, 19.0), 0),
    ("C3", "4.7uF", "Device:C", C, "C19666", {1: "VDD33", 2: "GND"}, (210, 120), (22.5, 23.6), 0),
    ("C4", "100nF", "Device:C", C, "C14663", {1: "VDD33", 2: "GND"}, (225, 120), (15.2, 21.7), 0),
    ("C5", "1uF", "Device:C", C, "C15849", {1: "V30", 2: "GND"}, (240, 120), (22.5, 14.9), 180),
    ("C6", "1uF", "Device:C", C, "C15849", {1: "VBUS", 2: "GND"}, (255, 120), (22.5, 20.3), 180),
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

    def place(ref, val, sym, fp, lcsc, nets, X, Y, power=False):
        libs[sym], pins = symbol(sym)
        nets = {str(a): b for a, b in nets.items()}
        assert set(nets) <= {p[0] for p in pins}, (ref, pins)
        top = max(p[2] for p in pins)
        prop = lambda key, v, dy, hide="": f'(property "{key}" "{v}" (at {X} {Y - top - 6 + dy} 0) {hide} (effects (font (size 1.27 1.27))))'
        body.append(f'(symbol (lib_id "{sym}") (at {X} {Y} 0) (unit 1) (exclude_from_sim no) (in_bom {"no" if power else "yes"}) '
                    f'(on_board yes) (dnp no) (uuid "{uid(ref)}") {prop("Reference", ref, 0, "(hide yes)" if power else "")} {prop("Value", val, 2)} '
                    f'{prop("Footprint", fp, 0, "(hide yes)")} {prop("LCSC", lcsc, 0, "(hide yes)")} ' +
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

    for ref, val, sym, fp, lcsc, nets, at, _, _ in PARTS: place(ref, val, sym, fp, lcsc, nets, *map(grid, at))
    for i, n in enumerate(("GND", "VBUS", "VDD33")): place(f"#FLG0{i + 1}", "PWR_FLAG", "power:PWR_FLAG", "", "", {1: n}, grid(40 + 20 * i), grid(150), True)
    body.append(f'(text "SW1 on USB: the regulator supplies the wearable with 3.0 V. Take its cell out first.\\nSW1 on CELL: D1 is lit, the wearable runs from its cell." '
                f'(exclude_from_sim no) (at 100 155 0) (effects (font (size 2 2)) (justify left)) (uuid "{uid("t")}"))')
    open(NAME + ".kicad_sch", "w").write(
        f'(kicad_sch (version 20250114) (generator "make_board") (generator_version "9.0") (uuid "{ROOT}") (paper "A4") '
        f'(title_block (title "Weartube programming adapter")) (lib_symbols ' + "\n".join(libs.values()) + ")\n" + "\n".join(body) +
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
    dev = k.LoadBoard("../weartube.kicad_pcb").FindFootprintByReference("J2")
    pogo.SetPosition(dev.FindPadByNumber("1").GetPosition())
    for p in dev.Pads():                                   # positions straight from the wearable's board
        q = k.PAD(pogo); q.SetNumber(p.GetNumber()); q.SetAttribute(k.PAD_ATTRIB_PTH); q.SetLayerSet(k.PAD.PTHMask())
        q.SetShape(k.PAD_SHAPE_RECT if p.GetNumber() == "1" else k.PAD_SHAPE_CIRCLE)
        q.SetSize(k.VECTOR2I(k.FromMM(1.1), k.FromMM(1.1))); q.SetDrillSize(k.VECTOR2I(k.FromMM(.8), k.FromMM(.8)))
        q.SetPosition(p.GetPosition()); pogo.Add(q)
        assert PINS[int(p.GetNumber())] == p.GetNetname().lstrip("/"), p.GetNetname()
    pogo.SetFPIDAsString("Programmer:Pogo_1x07"); save_footprint(pogo)
    lib = lambda s: k.FootprintLoad(FP + s.split(":")[0] + ".pretty", s.split(":")[1])
    for ref, val, sym, fp, lcsc, net, _, at, rot in PARTS:
        f = pogo if ref == "J1" else lib(fp)
        f.SetReference(ref); f.SetValue(val); f.SetFPIDAsString(fp); f.SetPath(k.KIID_PATH("/" + uid(ref)))
        f.Reference().SetVisible(False); f.Value().SetVisible(False)
        f.SetField("LCSC", lcsc); [q.SetVisible(False) for q in f.GetFields() if q.GetName() == "LCSC"]
        if ref == "J1": f.SetAttributes(k.FP_THROUGH_HOLE)
        b.Add(f)
        if at: f.SetPosition(mm(*at)); f.SetOrientationDegrees(rot)
        if ref in ("J2", "J3", "SW1"):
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
            if q.GetNetname() == "GND" and f.GetReference() in ("J1", "J2"): q.SetLocalZoneConnection(k.ZONE_CONNECTION_NONE)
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

    # outline of a shrouded header (12.8 x 5 mm) with the notch on the side of the odd pins
    for a, c in (((6.64, 7.96), (18.74, 7.96)), ((18.74, 7.96), (18.74, 12.97)), ((18.74, 12.97), (14.3, 12.97)), ((11.8, 12.97), (6.64, 12.97)), ((6.64, 12.97), (6.64, 7.96))):
        s = k.PCB_SHAPE(b, k.SHAPE_T_SEGMENT); s.SetStart(mm(*a)); s.SetEnd(mm(*c)); s.SetLayer(k.F_SilkS); s.SetWidth(k.FromMM(.15)); b.Add(s)
    text(b, "1", 9.2, 11.4); text(b, "J-LINK", 13.0, 6.9)
    text(b, "weartube", 12.0, 2.4)
    left = k.GR_TEXT_H_ALIGN_LEFT
    text(b, "CELL", 3.5, 12.6, .8, just=left); text(b, "USB:", 3.4, 22.5, .8, just=left); text(b, "NO CELL", 3.4, 23.7, .8, just=left)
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


def bom():
    rows = {}
    for ref, val, _, fp, lcsc, *_ in PARTS: rows.setdefault((val, fp.split(":")[1], lcsc), []).append(ref)
    with open("bom.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fp, lcsc), refs in rows.items():
            if lcsc: w.writerow([val, ",".join(refs), fp, lcsc])


def production():
    """gerbers.zip and placement.csv for JLCPCB; bom.csv comes from bom()."""
    pcb = NAME + ".kicad_pcb"; run = lambda *a: subprocess.run(["kicad-cli", "pcb", "export", *a, pcb], check=True, stdout=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory() as d:
        run("gerbers", "-o", d + "/", "-l", "F.Cu,B.Cu,F.Paste,F.SilkS,F.Mask,B.Mask,Edge.Cuts", "--subtract-soldermask", "--no-protel-ext")
        run("drill", "-o", d + "/", "--format", "excellon", "--excellon-separate-th")
        with zipfile.ZipFile("gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(os.listdir(d)): z.write(d + "/" + f, f)
        run("pos", "-o", d + "/pos.csv", "--format", "csv", "--units", "mm", "--side", "front")
        ordered = {p[0] for p in PARTS if p[4]}
        with open("placement.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for r in csv.DictReader(open(d + "/pos.csv")):
                if r["Ref"] in ordered: ordered.remove(r["Ref"]); w.writerow([r["Ref"], r["PosX"] + "mm", r["PosY"] + "mm", "Top", r["Rot"]])
        assert not ordered, ordered


if __name__ == "__main__":
    if sys.argv[1:] != ["production"]: project(); schematic(); board(sys.argv[1:]); bom()
    production()
