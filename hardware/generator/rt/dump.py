import pcbnew as p,sys,os
b=p.LoadBoard(os.environ['BRD']); o=open(sys.argv[1],'w'); mm=p.ToMM
fixed={'RF_OUT','RF_M1','RF_M2','RF_ANT','RF_END','HFX_I','HFX_O','DECOUPLE','VREGSW','VDCDC','VBAT_CELL'}
nm=lambda n:n.lstrip('/')
only=set(filter(None,os.environ.get('ONLY','').split(',')))   # route these nets only, see incr.py
if only: fixed|={nm(str(k)) for k in b.GetNetsByName().keys()}-only
for c,n in b.GetNetsByNetcode().items():
    if c and nm(n.GetNetname()) not in fixed and 'unconnected' not in n.GetNetname(): print('net',c,int(nm(n.GetNetname()) in('GND','VBAT')),nm(n.GetNetname()),file=o)
def poly(item,net,lay,kind,l,done=False):
    s=p.SHAPE_POLY_SET(); item.TransformShapeToPolygon(s,l,0,p.FromMM(.005),p.ERROR_INSIDE)
    for i in range(s.OutlineCount()):
        c=s.Outline(i); pts=[c.CPoint(k) for k in range(c.PointCount())]; print('poly',net,lay,kind,len(pts),*[f'{mm(q.x)-100:.4f} {mm(q.y)-50:.4f}' for q in pts],file=o)
viad={(t.GetNetCode(),t.GetPosition().x,t.GetPosition().y) for t in b.GetTracks() if t.GetClass()=='PCB_VIA'}
import math
def circle(net,x,y,r): print('poly',net,3,2,16,*[f'{x+r*math.cos(a*math.pi/8):.4f} {y+r*math.sin(a*math.pi/8):.4f}' for a in range(16)],file=o)
for f in b.GetFootprints():
    for q in f.Pads():
        F,B=q.IsOnLayer(p.F_Cu),q.IsOnLayer(p.B_Cu); net=q.GetNetCode(); nn=nm(q.GetNetname())
        if not(F or B): continue
        kind=0
        # already grounded by hand, or inside the thermal pad
        if nn in fixed or (f.GetReference(),q.GetNumber()) in {('C16','2'),('Z1','2'),('Z2','2'),('ANT1','3'),('Y1','2'),('Y1','4'),('U1','33')}: kind=1
        if f.GetReference()=='BT1' and q.GetNumber()=='2': kind=1
        if only and nn=='GND' and f.GetReference() not in('U2','C11'): kind=1
        poly(q,net,F|B<<1,kind,p.F_Cu if F else p.B_Cu)
        if q.GetDrillSize().x: circle(net,mm(q.GetPosition().x)-100,mm(q.GetPosition().y)-50,mm(q.GetDrillSize().x)/2)
for t in b.GetTracks():
    if t.GetClass()=='PCB_VIA': poly(t,t.GetNetCode(),3,1,p.F_Cu); circle(t.GetNetCode(),mm(t.GetPosition().x)-100,mm(t.GetPosition().y)-50,.1)
    else: poly(t,t.GetNetCode(),1 if t.GetLayer()==p.F_Cu else 2,1,t.GetLayer())
print('edge 8.4 2.3 18.6 2.3\nedge 8.4 0 8.4 2.3\nedge 18.6 0 18.6 2.3',file=o)
print('keep 1 0 0 8.4 4.0\nkeep 2 6.4 5.9 9.6 9.4\nkeep 2 1.7 4.0 7.6 4.95\nkeep 2 2.9 4.9 4.1 6.3\nkeep 0 11.2 6.4 15.8 8.6',file=o)
