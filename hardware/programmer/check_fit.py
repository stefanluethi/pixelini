"""Looks for collisions between the adapter's printed parts, the pins, the case and the wearable.

uv run --no-project --with cadquery python check_fit.py [folder for pictures]
Needs ../case/assembly.step (see ../case/make_assembly.py) or the path to it in the variable ASSEMBLY.
"""
import os
import sys
import cadquery as cq
import make_lid as m
import make_case as c

parts = cq.importers.importStep(os.environ.get("ASSEMBLY", "../case/assembly.step")).solids().vals()
shell, back = c.shell().val(), c.lid().val()
# the assembly holds the case too: leave out its shell and lid
device = [p for p in parts if not any(abs(p.Volume() - q.Volume()) < 1 for q in (shell, back))]
print(len(parts), "solids,", len(device), "of the wearable")
box = cq.Compound.makeCompound(device).BoundingBox()
print("wearable", [round(v, 2) for v in (box.xmin, box.xmax, box.ymin, box.ymax, box.zmin, box.zmax)])
lid, spacer, cradle, pins = m.lid().val(), m.spacer().val(), m.cradle().val(), m.pins(m.PRESS)
bad = 0


def clash(name, a, others):
    global bad
    ba = a.BoundingBox()
    for n, b in others:
        bb = b.BoundingBox()
        if ba.xmin > bb.xmax or bb.xmin > ba.xmax or ba.ymin > bb.ymax or bb.ymin > ba.ymax or ba.zmin > bb.zmax or bb.zmin > ba.zmax:
            continue
        v = a.intersect(b).Volume()
        if v > 1e-3:
            bad += 1
            print("COLLISION", name, n, round(v, 3), [round(t, 2) for t in (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)])


dev = [("wearable", p) for p in device]
bare = [("wearable", p) for p in device if p.BoundingBox().zmin > -.05]
clash("lid", lid, dev + [("shell", shell)] + [("pin", p) for p in pins.vals()] + [("spacer", spacer)])
clash("cradle", cradle, bare + [("lid", lid)])
for p in pins.vals():
    clash("pin", p, [d for d in dev if d[1].Volume() < 400] + [("shell", shell), ("spacer", spacer)])
print("collisions:", bad)

if len(sys.argv) > 1:
    import vtk

    def actor(s, col):
        v, t = s.tessellate(.05, .2)
        P, C = vtk.vtkPoints(), vtk.vtkCellArray()
        for q in v: P.InsertNextPoint(*q.toTuple())
        for f in t:
            C.InsertNextCell(3)
            for i in f: C.InsertCellPoint(i)
        d = vtk.vtkPolyData(); d.SetPoints(P); d.SetPolys(C)
        n = vtk.vtkPolyDataNormals(); n.SetInputData(d); n.SetFeatureAngle(30)
        mp = vtk.vtkPolyDataMapper(); mp.SetInputConnection(n.GetOutputPort())
        a = vtk.vtkActor(); a.SetMapper(mp); a.GetProperty().SetColor(*col)
        return a

    def shot(name, items, pos, up=(0, 1, 0), foc=(13.5, -15, 5)):
        r = vtk.vtkRenderer(); r.SetBackground(.93, .94, .96)
        for s, col in items: r.AddActor(actor(s, col))
        w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetMultiSamples(8); w.SetSize(800, 800); w.AddRenderer(r)
        cam = r.GetActiveCamera(); cam.SetFocalPoint(*foc); cam.SetPosition(*pos); cam.SetViewUp(*up); cam.SetViewAngle(28)
        r.ResetCameraClippingRange(); w.Render()
        g = vtk.vtkWindowToImageFilter(); g.SetInput(w)
        q = vtk.vtkPNGWriter(); q.SetFileName(os.path.join(sys.argv[1], name)); q.SetInputConnection(g.GetOutputPort()); q.Write()

    def pcb(z):
        x0, x1, y0, y1 = m.PCB
        s = m.box(x0, x1, y0, y1, z, z + m.PCB_T)
        for x, y in m.PADS: s = s.cut(m.cyl(x, y, .8, 0, 30))
        for x, y in m.SCREWS: s = s.cut(m.cyl(x, y, 2.2, 0, 30))
        return s.val()
    O, Bl, G, Au, K = (.95, .45, .25), (.3, .55, .75), (.1, .35, .2), (.85, .7, .3), (.15, .15, .16)
    header = m.box(6.6, 18.7, -13, -8, m.TOP + 1.6, m.TOP + 7.5).cut(m.box(7.4, 17.9, -12.2, -8.8, m.TOP + 2.6, 40)).val()
    z = m.TOP + m.PCB_T
    usb = m.box(9.0, 18.0, -31.4, -24.1, z, z + 3.2).edges("|Y").fillet(1.4).cut(m.box(9.4, 17.6, -40, -25, z + .4, z + 2.8)).val()
    small = [(m.box(*q).val(), K) for q in ((11.5, 15.5, -20, -16, z, z + .9), (21.6, 23.4, -19, -16, z, z + 1.1), (1.9, 6.2, -18.4, -16.8, z + .3, z + 1.2), (3.4, 6.2, -20.9, -14.1, z, z + 1.4))]
    tool = [(lid, Bl), (pcb(m.GUIDE), G), (spacer, (.8, .8, .82)), (pcb(m.TOP), G), (header, K), (usb, (.75, .76, .78))] + small + [(p, Au) for p in pins.vals()]
    body = [(p, (.1, .32, .2) if 400 < p.Volume() < 900 else (.6, .6, .62)) for p in device]
    shot("case.png", tool + body + [(shell, O)], (60, -75, 75), (0, .7, .7))
    shot("below.png", tool, (50, -60, -70), (0, .7, -.7))
    half = m.box(-9, 21.0, -60, 30, -30, 60).val()
    cutaway = lambda s: s.intersect(m.box(22.065, 60, -60, 30, -30, 60).val())
    shot("section.png", [(cutaway(s), col) for s, col in tool + body + [(shell, O)]], (-60, -8, 12), (0, 0, 1), (22, -9, 6))
    shot("cradle.png", [(cradle, O)] + [(p, col) for p, col in body if p.BoundingBox().zmin > -.05], (60, -75, 75), (0, .7, .7))
sys.exit(bad > 0)
