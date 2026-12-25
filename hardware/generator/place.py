import pcbnew as p, sys, json, math, xml.etree.ElementTree as ET
S=sys.argv[1]; import os; BRD=os.environ.get('BRD','hardware/weartube.kicad_pcb'); OX,OY=100,50; W,H=27,32.7; mm=p.FromMM; V=lambda x,y:p.VECTOR2I(mm(OX+x),mm(OY+y))
CX,CY=13.5,22.65
pos=json.load(open(S+'/pos.json'))
b=p.BOARD(); b.SetCopperLayerCount(4); ds=b.GetDesignSettings(); ds.SetBoardThickness(mm(.8))
ds.m_CopperEdgeClearance=mm(.25); ds.m_TrackMinWidth=mm(.1); ds.m_MinClearance=mm(.1); ds.m_ViasMinSize=mm(.4); ds.m_MinThroughDrill=mm(.2); ds.m_HoleToHoleMin=mm(.25); ds.m_HoleClearance=mm(.2)
nc=ds.m_NetSettings.GetDefaultNetclass(); nc.SetClearance(mm(.1)); nc.SetTrackWidth(mm(.127)); nc.SetViaDiameter(mm(.4)); nc.SetViaDrill(mm(.2))
def seg(l,x0,y0,x1,y1,w=.1):
    s=p.PCB_SHAPE(b,p.SHAPE_T_SEGMENT); s.SetStart(V(x0,y0)); s.SetEnd(V(x1,y1)); s.SetLayer(l); s.SetWidth(mm(w)); b.Add(s)
def arc(l,cx,cy,sx,sy,ang,w=.1):
    s=p.PCB_SHAPE(b,p.SHAPE_T_ARC); s.SetCenter(V(cx,cy)); s.SetStart(V(sx,sy)); s.SetArcAngleAndEnd(p.EDA_ANGLE(ang,p.DEGREES_T)); s.SetLayer(l); s.SetWidth(mm(w)); b.Add(s)
def circ(l,x,y,r,w=.1):
    s=p.PCB_SHAPE(b,p.SHAPE_T_CIRCLE); s.SetCenter(V(x,y)); s.SetEnd(V(x+r,y)); s.SetLayer(l); s.SetWidth(mm(w)); b.Add(s)
def rrect(l,x0,y0,x1,y1,r,w=.1,q=None):
    q=q or r
    seg(l,x0+r,y0,x1-r,y0,w); seg(l,x1,y0+r,x1,y1-q,w); seg(l,x1-q,y1,x0+q,y1,w); seg(l,x0,y1-q,x0,y0+r,w)
    arc(l,x0+r,y0+r,x0,y0+r,90,w); arc(l,x1-r,y0+r,x1-r,y0,90,w); arc(l,x1-q,y1-q,x1,y1-q,90,w); arc(l,x0+q,y1-q,x0+q,y1,90,w)
E=p.Edge_Cuts; NX0,NX1,NY=8.4,18.6,2.3; r,q,k=1.5,.8,.5
seg(E,r,0,NX0-k,0); arc(E,NX0-k,k,NX0-k,0,90); seg(E,NX0,k,NX0,NY-k); arc(E,NX0+k,NY-k,NX0+k,NY,90); seg(E,NX0+k,NY,NX1-k,NY); arc(E,NX1-k,NY-k,NX1,NY-k,90); seg(E,NX1,NY-k,NX1,k); arc(E,NX1+k,k,NX1,k,90); seg(E,NX1+k,0,W-r,0)
arc(E,W-r,r,W-r,0,90); seg(E,W,r,W,H-q); arc(E,W-q,H-q,W,H-q,90); seg(E,W-q,H,q,H); arc(E,q,H-q,q,H,90); seg(E,0,H-q,0,r); arc(E,r,r,0,r,90)
G=p.Dwgs_User; seg(G,.2,2.1,26.8,2.1); seg(G,.2,32.4,26.8,32.4); seg(G,.2,2.1,.2,32.4); seg(G,26.8,2.1,26.8,32.4)
circ(p.Cmts_User,CX,CY,10); 
for a in ((8.77,2.3,8.77,5.4),(18.23,2.3,18.23,5.4),(8.77,5.4,10.75,5.4),(16.25,5.4,18.23,5.4),(10.75,5.4,10.75,8.6),(16.25,5.4,16.25,8.6)): seg(G,*a)
root=ET.parse(S+'/net.xml').getroot(); nets={}; 
for n in root.find('nets'):
    ni=p.NETINFO_ITEM(b,n.get('name')); b.Add(ni)
    for a in n: nets[(a.get('ref'),a.get('pin'))]=ni
missing=[]; fps={}
for c in root.find('components'):
    ref=c.get('ref'); lib,name=c.findtext('footprint').split(':')
    f=p.FootprintLoad('hardware/weartube.pretty' if lib=='weartube' else f'/usr/share/kicad/footprints/{lib}.pretty',name)
    f.SetFPID(p.LIB_ID(lib,name)); f.SetReference(ref); f.SetValue(c.findtext('value')); b.Add(f)
    if ref not in pos: missing.append(ref); x,y,r=40,10,0
    else: x,y,r=pos[ref]
    f.SetOrientationDegrees(r); f.SetPosition(V(x,y)); fps[ref]=f
    if any(q.get('name')=='dnp' for q in c.findall('property')): f.SetDNP(True)
    ts=c.findtext('tstamps'); f.SetPath(p.KIID_PATH('/'+ts))
    for pd in f.Pads():
        ni=nets.get((ref,pd.GetNumber()))
        if ni: pd.SetNet(ni)
    for q in c.findall('fields/field'):
        if q.get('name') in('LCSC','MPN','Note') and q.text:
            f.SetField(q.get('name'),q.text); f.GetField(q.get('name')).SetVisible(False)
    f.Value().SetVisible(False); t=f.Reference(); t.SetTextSize(p.VECTOR2I(mm(.6),mm(.6))); t.SetTextThickness(mm(.09)); t.SetLayer(p.F_Fab)
    if ref!='BT1': t.SetPosition(f.GetPosition())
    else: t.SetPosition(V(CX,CY+6))
def txt(t,x,y,h=.8,just=0):
    q=p.PCB_TEXT(b); q.SetText(t); q.SetPosition(V(x,y)); q.SetLayer(p.F_SilkS); q.SetTextSize(p.VECTOR2I(mm(h),mm(h))); q.SetTextThickness(mm(.12)); q.SetHorizJustify(just); b.Add(q)
LJ,RJ=p.GR_TEXT_H_ALIGN_LEFT,p.GR_TEXT_H_ALIGN_RIGHT
for i,t in enumerate(('NO CELL','WITH EXT.','POWER')): txt(t,.6+.4*(i==2),29.45+1.02*i,just=LJ)
for i,t in enumerate(('J2:','V IO C R','TX RX G')): txt(t,26.4-.4*(i==2),29.45+1.02*i,just=RJ)
b.SetFileName(BRD); p.SaveBoard(BRD,b)
# own collision checks with real body/pad boxes
box={}
for r,f in fps.items():
    f.BuildCourtyardCaches(); c=f.GetCourtyard(p.F_CrtYd); bb=c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    box[r]=[p.ToMM(v)-o for v,o in ((bb.GetLeft(),OX),(bb.GetTop(),OY),(bb.GetRight(),OX),(bb.GetBottom(),OY))]
bad=[]
for r,(x0,y0,x1,y1) in box.items():
    if r in('BT1','MP1','MP2') or r in missing: continue
    if r=='J1': continue  # the cable enters here; body checked separately
    dx=max(x0-CX,0,CX-x1); dy=max(y0-CY,0,CY-y1)
    if math.hypot(dx,dy)<10.2: bad.append(f'{r} under cell ({math.hypot(dx,dy):.2f})')
    if r not in('SW1','SW2') and (x0<.1 or y0<.1 or x1>W-.1 or y1>H-.1): bad.append(f'{r} outside')
    for n,(a0,b0,a1,b1) in {'cable':(8.77,0,18.23,5.4),'cable2':(10.75,5.4,16.25,8.6),'clip L':(0,19.87,2.9,25.43),'clip R':(24.1,19.87,27,25.43)}.items():
        if x0<a1 and x1>a0 and y0<b1 and y1>b0 : bad.append(f'{r} in {n}')
    for s,(a0,b0,a1,b1) in box.items():
        if s>r and s not in('BT1','MP1','MP2') and s not in missing and x0<a1-.01 and x1>a0+.01 and y0<b1-.01 and y1>b0+.01: bad.append(f'{r}/{s} overlap {min(x1,a1)-max(x0,a0):.2f}x{min(y1,b1)-max(y0,b0):.2f}')
print('missing',missing); print('\n'.join(bad) or 'no collisions')
