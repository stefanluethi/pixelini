import pcbnew as p,sys,os
S=sys.argv[1]; b=p.LoadBoard(os.environ['BRD']); mm=p.FromMM; V=lambda x,y:p.VECTOR2I(mm(100+x),mm(50+y)); L=[p.F_Cu,p.B_Cu]; net=lambda n:b.FindNet(n) or b.FindNet('/'+n)
nt=nv=0
for line in open(sys.argv[2]):
    n,*q=line.split(); q=[(int(a),float(x),float(y)) for a,x,y in (z.split(',') for z in q)]
    i=0
    while i<len(q)-1:
        a,c=q[i],q[i+1]
        if a[0]!=c[0]:
            v=p.PCB_VIA(b); v.SetPosition(V(a[1],a[2])); v.SetWidth(mm(.4)); v.SetDrill(mm(.2)); v.SetNet(net(n)); b.Add(v); nv+=1; i+=1; continue
        d=(round(c[1]-a[1],3),round(c[2]-a[2],3)); j=i+1
        while j<len(q)-1 and q[j+1][0]==a[0] and (round(q[j+1][1]-q[j][1],3),round(q[j+1][2]-q[j][2],3))==d: j+=1
        t=p.PCB_TRACK(b); t.SetStart(V(a[1],a[2])); t.SetEnd(V(q[j][1],q[j][2])); t.SetWidth(mm(.127)); t.SetLayer(L[a[0]]); t.SetNet(net(n)); b.Add(t); nt+=1; i=j
import math
items=[(q,q.GetNetname().lstrip('/')) for f in b.GetFootprints() for q in f.Pads()]+[(t,t.GetNetname().lstrip('/')) for t in b.GetTracks()]
def okv(x,y):
    if not(.5<x<26.5 and .5<y<32.2) or (7.6<x<19.4 and y<3.1) or (x<8.5 and y<4.2) or math.hypot(x-13.5,y-22.65)<9.3 or (11<x<16 and 6.2<y<8.8): return False
    pt=V(x,y)
    for q,n in items:
        c=.33 if n!='GND' or q.GetClass()=='PCB_VIA' else (.21 if q.GetClass()=='PAD' else 0)
        if c and any(q.IsOnLayer(l) and q.GetEffectiveShape(l).Collide(pt,mm(c)) for l in (p.F_Cu,p.B_Cu)): return False
    return True
wide=0
for t,n in list(items):
    if t.GetClass()!='PCB_TRACK' or n not in('VBAT_CELL','VDCDC','LCD_VDD','VBAT','GND') or t.GetWidth()>mm(.13): continue
    a,c=t.GetStart(),t.GetEnd(); l=t.GetLayer()
    if any(min(math.hypot(p.ToMM(q.x)-100-X,p.ToMM(q.y)-50-Y) for q in (a,c))<0 for X,Y in ()): continue
    for w in (.3,.25,.2,.16):
        sh=p.SHAPE_SEGMENT(a,c,mm(w)); xs=[p.ToMM(q.x)-100 for q in(a,c)]; ys=[p.ToMM(q.y)-50 for q in(a,c)]
        if min(xs)<.3+w/2 or max(xs)>26.7-w/2 or min(ys)<.3+w/2 or max(ys)>32.4-w/2 or (max(xs)>8.05-w/2 and min(xs)<18.95+w/2 and min(ys)<2.65+w/2): continue
        if all(m==n or not q.IsOnLayer(l) or not q.GetEffectiveShape(l).Collide(sh,mm(.108)) for q,m in items): t.SetWidth(mm(w)); wide+=1; break
print('widened',wide)
ns=0
for iy in range(3,71):
    for ix in range(2,53):
        x,y=ix*.5,iy*.5
        if (ix%4==0 and iy%4==0 or (iy%3==0 and ix in(1,2,52)) or (y<3.6 and x<8.8 and ix%2==0)) and okv(x,y):
            v=p.PCB_VIA(b); v.SetPosition(V(x,y)); v.SetWidth(mm(.4)); v.SetDrill(mm(.2)); v.SetNet(net('GND')); b.Add(v); items.append((v,'GND')); ns+=1
print('stitching',ns)
src=open(S+'/route1.py').read(); exec(src[src.index('def poly'):src.index('def rule')]+src[src.index('def gnd'):src.index('b.SetLayerType(p.In1')])
gnd(p.F_Cu,0); gnd(p.B_Cu,0); p.ZONE_FILLER(b).Fill(b.Zones()); sys.path.insert(0,S+'/models'); import apply_models; os.chdir('/home/stefan/embedded/weartube'); apply_models.apply(b); p.SaveBoard(os.environ['BRD'],b); print('tracks',nt,'vias',nv)
