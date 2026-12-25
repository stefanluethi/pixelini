"""Makes the programming adapter: schematic and board (KiCad 10). Overwrites both files.

Run in this folder:  python make_board.py
Coordinates are those of the wearable's board seen from its parts side, so the spring pins sit exactly
above its pads J2. The board is used twice: once with the headers, once bare as a guide for the pins.
"""
import json, os, re, uuid
import pcbnew as k

NAME = "weartube-programmer"
FP, SYM = "/usr/share/kicad/footprints/", "/usr/share/kicad/symbols/"
OUT = (3.0, -1.6, 27.0, 21.7)
SCREWS = ((5.2, 2.2), (24.5, 8.0), (24.5, 19.0))
PINS = {1: "VBAT", 2: "SWDIO", 3: "SWCLK", 4: "RESETn", 5: "UART_TX", 6: "UART_RX", 7: "GND"}
CORTEX = {1: "VBAT", 2: "SWDIO", 3: "GND", 4: "SWCLK", 5: "GND", 9: "GND", 10: "RESETn"}
SERIAL = {1: "GND", 2: "UART_TX", 3: "UART_RX"}
POWER = {1: "VBAT", 2: "GND"}
# ref, value, symbol, footprint, pin count, nets, schematic position
PARTS = [
    ("J1", "spring pins P50", "Conn_01x07", "Programmer:Pogo_1x07", 7, PINS, (60.96, 60.96)),
    ("J2", "J-Link, Cortex 10 pin", "Conn_02x05_Odd_Even",
     "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical", 10, CORTEX, (129.54, 60.96)),
    ("J3", "serial, 3 V only", "Conn_01x03", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", 3, SERIAL, (60.96, 104.14)),
    ("J4", "3.0 V in, no cell", "Conn_01x02", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", 2, POWER, (129.54, 104.14)),
]
NS = uuid.UUID("6f2b7a52-3f0e-4c57-9d0b-0d6a4f1b7c11")
uid = lambda *a: str(uuid.uuid5(NS, "/".join(map(str, a))))
ROOT = uid("root")
mm = lambda x, y: k.VECTOR2I(k.FromMM(100 + x), k.FromMM(50 + y))


def symbol(name):
    """Text of one symbol of KiCad's Connector_Generic library, and its pins' positions."""
    import glob, os
    paths = [SYM + "Connector_Generic.kicad_sym"] + glob.glob(SYM + f"Connector_Generic.kicad_symdir/{name}.kicad_sym")
    for p in paths:
        if not os.path.exists(p): continue
        t = open(p).read(); i = t.find(f'(symbol "{name}"')
        if i < 0: continue
        depth = 0
        for j in range(i, len(t)):
            depth += (t[j] == "(") - (t[j] == ")")
            if depth == 0: break
        s = t[i:j + 1]
        pins = {int(n): (float(x), float(y), int(a)) for x, y, a, n in
                re.findall(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(number "(\d+)"', s, re.S)}
        return s.replace(f'(symbol "{name}"', f'(symbol "Connector_Generic:{name}"', 1), pins
    raise SystemExit(f"symbol {name} not found")


def schematic():
    libs, body = {}, []
    for ref, val, sym, fp, n, nets, (X, Y) in PARTS:
        libs[sym], pins = symbol(sym)
        assert len(pins) == n
        prop = lambda key, v, dy, hide="": f'(property "{key}" "{v}" (at {X} {Y + dy} 0) {hide} (effects (font (size 1.27 1.27))))'
        body.append(f'(symbol (lib_id "Connector_Generic:{sym}") (at {X} {Y} 0) (unit 1) (exclude_from_sim no) (in_bom yes) '
                    f'(on_board yes) (dnp no) (uuid "{uid(ref)}") {prop("Reference", ref, -15)} {prop("Value", val, -12.5)} '
                    f'{prop("Footprint", fp, 0, "(hide yes)")} ' + " ".join(f'(pin "{i}" (uuid "{uid(ref, i)}"))' for i in pins) +
                    f' (instances (project "{NAME}" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
        for i, (x, y, a) in pins.items():
            px, py = round(X + x, 3), round(Y - y, 3)
            if i in nets:
                right = a == 180
                body.append(f'(global_label "{nets[i]}" (shape passive) (at {px} {py} {0 if right else 180}) (effects (font (size 1.27 1.27)) '
                            f'(justify {"left" if right else "right"})) (uuid "{uid(ref, i, "l")}"))')
            else:
                body.append(f'(no_connect (at {px} {py}) (uuid "{uid(ref, i, "n")}"))')
    body.append(f'(text "Take the cell out before 3.0 V is connected to J4.\\nJ-Link alone: the cell stays in, pin 1 only measures." '
                f'(exclude_from_sim no) (at 40 130 0) (effects (font (size 2 2)) (justify left)) (uuid "{uid("t")}"))')
    open(NAME + ".kicad_sch", "w").write(
        f'(kicad_sch (version 20250114) (generator "make_board") (generator_version "9.0") (uuid "{ROOT}") (paper "A4") '
        f'(title_block (title "Weartube programming adapter")) (lib_symbols ' + "\n".join(libs.values()) + ")\n" + "\n".join(body) +
        '\n(sheet_instances (path "/" (page "1"))) (embedded_fonts no))\n')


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
    cls = dict(name="Default", clearance=.15, track_width=.25, via_diameter=.6, via_drill=.3, priority=2147483647)
    json.dump({"board": {"design_settings": {"rules": {"min_clearance": .15, "min_track_width": .2, "min_copper_edge_clearance": .3,
               "min_hole_clearance": .2, "min_hole_to_hole": .25, "min_through_hole_diameter": .3}}}, "meta": {"filename": NAME + ".kicad_pro", "version": 3},
               "net_settings": {"classes": [cls], "meta": {"version": 4}}}, open(NAME + ".kicad_pro", "w"), indent=2)


def board():
    b = k.CreateEmptyBoard()
    nets = {}
    for n in dict.fromkeys(list(PINS.values()) + [f"unconnected-(J2-Pin_{i}-Pad{i})" for i in (6, 7, 8)]):
        nets[n] = k.NETINFO_ITEM(b, n); b.Add(nets[n])

    pogo = k.FOOTPRINT(b)
    dev = k.LoadBoard("../weartube.kicad_pcb").FindFootprintByReference("J2")
    pogo.SetPosition(dev.FindPadByNumber("1").GetPosition())
    for p in dev.Pads():                                   # positions straight from the wearable's board
        q = k.PAD(pogo); q.SetNumber(p.GetNumber()); q.SetAttribute(k.PAD_ATTRIB_PTH); q.SetLayerSet(k.PAD.PTHMask())
        q.SetShape(k.PAD_SHAPE_RECT if p.GetNumber() == "1" else k.PAD_SHAPE_CIRCLE)
        q.SetSize(k.VECTOR2I(k.FromMM(1.1), k.FromMM(1.1))); q.SetDrillSize(k.VECTOR2I(k.FromMM(.8), k.FromMM(.8)))
        q.SetPosition(p.GetPosition()); pogo.Add(q)
        assert "/" + PINS[int(p.GetNumber())] == p.GetNetname() or PINS[int(p.GetNumber())] == p.GetNetname(), p.GetNetname()
    pogo.SetFPIDAsString("Programmer:Pogo_1x07"); save_footprint(pogo)
    lib = lambda s: k.FootprintLoad(FP + s.split(":")[0] + ".pretty", s.split(":")[1])
    where = {"J2": (10.5, 11.1), "J3": (12.66, 19.0), "J4": (5.6, 19.0)}
    for ref, val, sym, fp, n, net, _ in PARTS:
        f = pogo if ref == "J1" else lib(fp)
        f.SetReference(ref); f.SetValue(val); f.SetFPIDAsString(fp); f.SetPath(k.KIID_PATH("/" + uid(ref)))
        f.Reference().SetVisible(False); f.Value().SetVisible(False)
        f.SetAttributes(k.FP_THROUGH_HOLE)
        b.Add(f)
        if ref != "J1":
            f.SetPosition(mm(*where[ref])); f.SetOrientationDegrees(90)
            for g in list(f.GraphicalItems()):
                if g.GetLayer() == k.F_SilkS: f.Delete(g)
        for p in f.Pads():
            i = int(p.GetNumber()); p.SetNet(nets[net.get(i, f"unconnected-(J2-Pin_{i}-Pad{i})")])
    x0, y0, x1, y1 = OUT
    r = k.PCB_SHAPE(b, k.SHAPE_T_RECT); r.SetStart(mm(x0, y0)); r.SetEnd(mm(x1, y1)); r.SetLayer(k.Edge_Cuts); r.SetWidth(k.FromMM(.1)); b.Add(r)
    for i, s in enumerate(SCREWS):
        h = lib("MountingHole:MountingHole_2.2mm_M2"); h.SetReference(f"H{i + 1}"); h.SetPosition(mm(*s))
        h.Reference().SetVisible(False); h.Value().SetVisible(False); h.SetAttributes(k.FP_BOARD_ONLY | k.FP_EXCLUDE_FROM_BOM | k.FP_EXCLUDE_FROM_POS_FILES); b.Add(h)

    F, B = k.F_Cu, k.B_Cu
    for net, layer, pts in (
        ("VBAT", F, ((20.795, .765), (19.9, .765), (19.2, 1.465), (19.2, 12.6), (18.4, 13.4), (10.5, 13.4), (10.5, 11.1))),
        ("VBAT", F, ((10.5, 13.4), (10.5, 14.1), (5.6, 19.0))),
        ("SWDIO", F, ((22.065, .765), (22.065, -.05), (21.865, -.25), (11.2, -.25), (10.5, .45), (10.5, 9.83))),
        ("SWCLK", B, ((23.335, .765), (23.335, -.05), (23.135, -.25), (12.47, -.25), (11.77, .45), (11.77, 9.83))),
        ("RESETn", B, ((24.605, .765), (24.605, 3.6), (23.805, 4.4), (17.0, 4.4), (15.58, 5.82), (15.58, 9.83))),
        ("GND", B, ((11.77, 11.1), (13.04, 11.1), (13.04, 12.4), (15.58, 12.4), (15.58, 11.1))),
        ("UART_TX", F, ((20.795, 2.035), (20.2, 2.63), (20.2, 15.2), (19.4, 16.0), (16.0, 16.0), (15.2, 16.8), (15.2, 19.0))),
        ("UART_RX", F, ((22.065, 2.035), (21.4, 2.7), (21.4, 16.2), (20.6, 17.0), (18.5, 17.0), (17.74, 17.76), (17.74, 19.0)))):
        for p, q in zip(pts, pts[1:]):
            t = k.PCB_TRACK(b); t.SetStart(mm(*p)); t.SetEnd(mm(*q)); t.SetLayer(layer); t.SetWidth(k.FromMM(.25)); t.SetNet(nets[net]); b.Add(t)
    for layer in (F, B):
        z = k.ZONE(b); z.SetLayer(layer); z.SetNet(nets["GND"]); z.SetLocalClearance(k.FromMM(.2)); z.SetMinThickness(k.FromMM(.2))
        z.SetThermalReliefGap(k.FromMM(.2)); z.SetThermalReliefSpokeWidth(k.FromMM(.3)); z.SetIslandRemovalMode(k.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline(); o.NewOutline()
        for x, y in ((x0 + .3, y0 + .3), (x1 - .3, y0 + .3), (x1 - .3, y1 - .3), (x0 + .3, y1 - .3)): o.Append(mm(x, y))
        b.Add(z)
    k.ZONE_FILLER(b).Fill(b.Zones())

    # outline of a shrouded header (12.8 x 5 mm) with the notch on the side of the odd pins
    for a, c in (((6.64, 7.96), (19.44 - .7, 7.96)), ((18.74, 7.96), (18.74, 12.97)), ((18.74, 12.97), (14.3, 12.97)), ((11.8, 12.97), (6.64, 12.97)), ((6.64, 12.97), (6.64, 7.96))):
        s = k.PCB_SHAPE(b, k.SHAPE_T_SEGMENT); s.SetStart(mm(*a)); s.SetEnd(mm(*c)); s.SetLayer(k.F_SilkS); s.SetWidth(k.FromMM(.15)); b.Add(s)
    text(b, "1", 9.2, 11.4); text(b, "J-LINK", 13.0, 6.9)
    for s, x in (("G", 12.66), ("TX", 15.2), ("RX", 17.74), ("3V", 5.6), ("G", 8.14)): text(b, s, x, 17.0 if x < 10 else 21.0, .8)
    text(b, "NO CELL", 6.9, 21.0, .8)
    text(b, "weartube", 7.6, 5.4, .8)
    k.SaveBoard(NAME + ".kicad_pcb", b)


if __name__ == "__main__":
    project(); schematic(); board()
