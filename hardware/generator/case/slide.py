import cadquery as cq,sys; sys.path.insert(0,'/home/stefan/embedded/weartube/hardware/case'); import make_case as m
a=cq.importers.importStep('/tmp/claude-1000/s/544589273962/scratchpad/case/board.step').solids().vals(); cell=max(a,key=lambda q:q.Volume()); z=cell.BoundingBox()
sh=m.shell().val(); others=[q for q in a if q.Volume()<450 and not(q.BoundingBox().zmin<.3)and not (abs(q.BoundingBox().xlen-20)<.1) and not (17<q.BoundingBox().xlen<19)]
def hit(d):
    c=cell.translate(cq.Vector(0,d,0)); r=[]
    if c.intersect(sh).Volume()>1e-3: r.append('case')
    for q in others:
        b=q.BoundingBox()
        if c.intersect(q).Volume()>1e-3: r.append(f'part at x {b.center.x:.1f} y {-b.center.y:.1f}, {b.zlen:.2f} high')
    return r
for d in (-25,-18,-12,-6,-2,0): print('sliding in, still',-d,'mm to go:',hit(d) or 'free')
for d in (.1,.2,.3,.35,.4,.5,.6): print('pushed',d,'mm too far:',hit(d) or 'free')
