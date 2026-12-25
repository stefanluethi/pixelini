import sys; sys.path.insert(0,'/home/stefan/embedded/weartube/hardware/case')
import cadquery as cq, make_case as m
S='/tmp/claude-1000/s/544589273962/scratchpad/case/'; a=cq.importers.importStep(S+'board.step').solids().vals(); sh,ld=m.shell(),m.lid()
for n,p in (('shell',sh),('lid',ld)):
    pb=p.val()
    for q in a:
        try: v=pb.intersect(q).Volume()
        except Exception: v=0
        if v>1e-3: b=q.BoundingBox(); print('COLLISION',n,round(v,3),[round(t,1) for t in (b.xmin,b.xmax,b.ymin,b.ymax,b.zmin,b.zmax)])
print('shell/lid overlap',round(sh.val().intersect(ld.val()).Volume(),3))
import vtk
from cadquery.occ_impl.assembly import toCAF
def actor(sol,col,op=1):
    v,t=sol.tessellate(.05,.2); P=vtk.vtkPoints(); [P.InsertNextPoint(*p.toTuple()) for p in v]; C=vtk.vtkCellArray()
    for f in t: C.InsertNextCell(3); [C.InsertCellPoint(i) for i in f]
    d=vtk.vtkPolyData(); d.SetPoints(P); d.SetPolys(C); n=vtk.vtkPolyDataNormals(); n.SetInputData(d); n.SetFeatureAngle(30); mp=vtk.vtkPolyDataMapper(); mp.SetInputConnection(n.GetOutputPort()); A=vtk.vtkActor(); A.SetMapper(mp); A.GetProperty().SetColor(*col); A.GetProperty().SetOpacity(op); return A
def shot(f,acts,pos,up=(0,1,0),foc=(13.5,-15,1.5)):
    r=vtk.vtkRenderer(); r.SetBackground(.93,.94,.96); [r.AddActor(x) for x in acts]; w=vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetMultiSamples(8); w.SetSize(800,900); w.AddRenderer(r); c=r.GetActiveCamera(); c.SetFocalPoint(*foc); c.SetPosition(*pos); c.SetViewUp(*up); c.SetViewAngle(28); r.ResetCameraClippingRange(); w.Render(); g=vtk.vtkWindowToImageFilter(); g.SetInput(w); W=vtk.vtkPNGWriter(); W.SetFileName(S+f); W.SetInputConnection(g.GetOutputPort()); W.Write()
def col(q):
    b=q.BoundingBox()
    if abs(b.zmin+.85)<.03: return (.68,.72,.68) if b.zmax<-.7 else (.2,.21,.22)
    if q.Volume()>900: return (.75,.75,.78)
    if q.Volume()>400: return (.1,.32,.2)
    if q.Volume()>58 and b.zmax>4: return (.65,.6,.52)
    return (.3,.3,.32) if q.Volume()>1 else (.75,.7,.6)
B=[actor(q,col(q)) for q in a]; g=(.95,.45,.25); A1=actor(sh.val(),g); L=actor(ld.val(),(.3,.55,.75))
shot('front.png',B+[A1,L],(-22,5,-95)); shot('open.png',B+[A1],(45,-70,75),(0,.7,.7)); shot('top.png',B+[A1,L],(40,40,30),(0,-.5,.8),(13.5,-6,1)); shot('ftop.png',B+[A1,L],(5,34,-34),(0,.7,-.7),(13.5,-3,1)); shot('back.png',B+[A1,L],(50,-60,80),(0,.7,.7)); L2=actor(ld.val(),(.3,.55,.75)); shot('lid.png',[L2],(45,-60,-60),(0,.7,-.7)); shot('side.png',B+[A1,L],(-100,-20,8),(0,0,1))
