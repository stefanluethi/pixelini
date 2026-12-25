import pcbnew as p, sys, os
S=sys.argv[1]; F=os.environ.get('BRD','hardware/weartube.kicad_pcb'); b=p.LoadBoard(F); mm=p.FromMM; V=lambda x,y:p.VECTOR2I(mm(100+x),mm(50+y))
net=lambda n:b.FindNet(n) or b.FindNet('/'+n)
def pad(r,n): 
    q=[x for x in b.FindFootprintByReference(r).Pads() if x.GetNumber()==n][0].GetPosition(); return (p.ToMM(q.x)-100,p.ToMM(q.y)-50)
def tr(n,w,*pts,l=p.F_Cu):
    for a,c in zip(pts,pts[1:]):
        t=p.PCB_TRACK(b); t.SetStart(V(*a)); t.SetEnd(V(*c)); t.SetWidth(mm(w)); t.SetLayer(l); t.SetNet(net(n)); t.SetLocked(True); b.Add(t)
def via(n,x,y):
    v=p.PCB_VIA(b); v.SetPosition(V(x,y)); v.SetWidth(mm(.4)); v.SetDrill(mm(.2)); v.SetNet(net(n)); v.SetLocked(True); b.Add(v)
def poly(z,pts):
    o=z.Outline(); o.NewOutline()
    for x,y in pts: o.Append(mm(100+x),mm(50+y))
def rule(layers,pts,tracks,name):
    z=p.ZONE(b); z.SetIsRuleArea(True); s=p.LSET(); [s.AddLayer(l) for l in layers]; z.SetLayerSet(s); z.SetDoNotAllowZoneFills(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowTracks(tracks); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False); z.SetZoneName(name); poly(z,pts); b.Add(z)
ant=[(.75,0),(6.8,0),(6.8,4.0),(.75,4.0)]
rule([p.F_Cu],ant,False,'antenna top'); rule([p.In1_Cu,p.In2_Cu,p.B_Cu],ant,True,'antenna')
def gnd(l,pr,n='GND'):
    z=p.ZONE(b); z.SetLayer(l); z.SetNet(net(n)); z.SetLocalClearance(mm(.15)); z.SetMinThickness(mm(.12)); z.SetThermalReliefGap(mm(.15)); z.SetThermalReliefSpokeWidth(mm(.2)); z.SetPadConnection(p.ZONE_CONNECTION_THERMAL); z.SetAssignedPriority(pr); z.SetZoneName(n+' '+b.GetLayerName(l)); z.SetIslandRemovalMode(p.ISLAND_REMOVAL_MODE_ALWAYS); poly(z,[(.25,.25),(26.75,.25),(26.75,32.45),(.25,32.45)]); b.Add(z)
b.SetLayerType(p.In1_Cu,p.LT_POWER); gnd(p.In1_Cu,0)
import os
if os.environ.get('PLANE2'): b.SetLayerType(p.In2_Cu,p.LT_POWER); gnd(p.In2_Cu,0,'VBAT')
if len(sys.argv)<3:
    # radio path
    w=.3; a=pad('U1','12'); tr('RF_OUT',.2,a,pad('L2','1')); y=pad('L3','1')[1]
    tr('RF_M1',w,pad('L2','2'),(3.5,y)); tr('RF_M1',w,pad('C16','1'),pad('L3','1')); tr('RF_M2',w,pad('L3','2'),pad('C17','1'))
    XF=7.3; tr('RF_ANT',w,pad('C17','2'),(pad('Z1','1')[0],y),(XF,4.0),(XF,1.925),(6.9,1.525),(6.4,1.525))
    tr('RF_END',w,pad('Z2','1'),(1.8,1.35))
    # ground on both sides of the antenna's area
    tr('GND',.6,(6.5,.575),(7.75,.575)); tr('GND',.3,pad('Z2','2'),(.5,1.47),(.5,4.2))
    for x,y in ((7.87,.6),(7.87,1.5),(7.87,2.4),(7.87,3.3),(.5,2.1),(.5,3.0),(.5,3.9)): via('GND',x,y)
    # main crystal
    a=pad('U1','8'); y=pad('Y1','3'); tr('HFX_O',.15,a,(5.8,a[1]),(6.6,6.6),(7.15,6.5)); a=pad('U1','7'); y=pad('Y1','1'); tr('HFX_I',.15,a,(6.0,a[1]),(6.3,7.6),(8.0,7.6),(8.85,8.45),y)
    a=pad('U1','24'); c=pad('C10','1'); tr('DECOUPLE',.2,a,(.85,a[1]+.3),c)
    a=pad('U1','25'); c=pad('L1','1'); tr('VREGSW',.15,a,(1.9,11.3),(2.22,11.62),(2.22,12.6)); tr('VREGSW',.3,(2.22,12.75),c)
    tr('VREGSW',.15,(2.22,12.6),(2.22,12.75))
    # supply pins to their capacitors
    a=pad('U1','26'); c=pad('C3','1'); tr('VBAT',.15,a,(2.3,11.3),(2.62,11.62),c); tr('VBAT',.3,c,(2.75,12.3),(2.8,12.6)); via('VBAT',2.8,12.6)
    a=pad('U1','28'); d=pad('L1','2'); tr('VDCDC',.2,a,(3.1,11.3),(3.2,11.4),(3.2,12.4),(3.7,12.9),d)
    c=pad('C6','1'); e=pad('C7','1'); tr('VDCDC',.3,d,(4.7,12.95),(5.2,12.7),c); tr('VDCDC',.25,e,(e[0],12.7))
    a=pad('U1','29'); e=pad('U1','30'); c=pad('C5','1'); tr('VBAT',.2,a,(a[0],11.2),(e[0],11.2),e); tr('VBAT',.2,(3.7,11.2),(3.7,11.7),c)
    # 1.8 V to the radio pins: under the chip on the bottom layer, beside its ground pad
    tr('VDCDC',.2,(3.2,12.4),(3.35,12.4)); via('VDCDC',3.35,12.4); X=4.65; Bc=p.B_Cu
    tr('VDCDC',.25,(3.35,12.4),(3.35,11.6),(X,10.3),(X,6.5),(4.35,6.2),(3.8,5.65),(2.7,5.65),l=Bc)
    via('VDCDC',4.35,6.2); via('VDCDC',2.7,5.65); a=pad('U1','10'); c=pad('C8','1'); tr('VDCDC',.2,a,(a[0],6.2),(4.35,6.2)); tr('VDCDC',.25,(4.35,6.2),c)
    a=pad('U1','13'); tr('VDCDC',.16,a,(3.08,6.15),(2.7,5.77),(2.7,5.65)); tr('VDCDC',.25,(2.7,5.65),pad('C9','1'))
    # battery clip to R1, round the cell's pad
    c=pad('R1','1'); tr('VBAT_CELL',.3,c,(22.29,13.45),(9.4,13.45),(2.4,20.45)); tr('VBAT_CELL',.4,c,(22.79,14.3),(23.4,14.91),(23.4,19.6),(24.4,20.6))
    # ground vias near radio and crystal
    for r,n,dx,dy in (('C16','2',-.55,0),('Z1','2',-.5,.15),('Y1','2',0,-1.0),('Y1','4',-.0,1.05)):
        x,y=pad(r,n); via('GND',x+dx,y+dy); tr('GND',.3,(x,y),(x+dx,y+dy))
p.SaveBoard(F,b); print('dsn',p.ExportSpecctraDSN(b,os.environ.get('FR',S+'/fr')+'/w.dsn'))
