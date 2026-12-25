"""Replaces parts on the existing board and removes the tracks of the nets named in NETS; everything else stays.
Then rt/dump.py (with ONLY set), rt/router and rt/load.py put the missing tracks back."""
import pcbnew as p, sys, os, xml.etree.ElementTree as ET
S, SRC = sys.argv[1], sys.argv[2]; NETS = set(os.environ['ONLY'].split(',')) - {'GND'}
mm = p.FromMM; V = lambda x, y: p.VECTOR2I(mm(100 + x), mm(50 + y)); b = p.LoadBoard(SRC); nm = lambda t: t.GetNetname().lstrip('/')
root = ET.parse(S + '/net.xml').getroot(); nets = {(a.get('ref'), a.get('pin')): n.get('name') for n in root.find('nets') for a in n}
X0, X1, Y0, Y1 = 22.9, 26.9, 2.7, 8.2
for t in list(b.GetTracks()):
    x, y = p.ToMM(t.GetPosition().x) - 100, p.ToMM(t.GetPosition().y) - 50
    if nm(t) in NETS | {'IMU_VREG'} or nm(t) == 'GND' and X0 < x < X1 and Y0 < y < Y1: b.Delete(t)
for z in list(b.Zones()):
    if not z.GetIsRuleArea() and z.GetLayer() in (p.F_Cu, p.B_Cu): b.Delete(z)
b.Delete(b.FindFootprintByReference('C13')); b.Delete(b.FindFootprintByReference('U2'))
c = next(c for c in root.find('components') if c.get('ref') == 'U2'); lib, name = c.findtext('footprint').split(':')
f = p.FootprintLoad(f'/usr/share/kicad/footprints/{lib}.pretty', name); f.SetFPID(p.LIB_ID(lib, name)); f.SetReference('U2'); f.SetValue(c.findtext('value')); b.Add(f)
f.SetPosition(V(24.6, 5.3)); f.SetPath(p.KIID_PATH('/' + c.findtext('tstamps')))
for q in c.findall('fields/field'):
    if q.get('name') in ('LCSC', 'MPN', 'Note') and q.text: f.SetField(q.get('name'), q.text); f.GetField(q.get('name')).SetVisible(False)
f.Value().SetVisible(False); t = f.Reference(); t.SetTextSize(p.VECTOR2I(mm(.6), mm(.6))); t.SetTextThickness(mm(.09)); t.SetLayer(p.F_Fab); t.SetPosition(f.GetPosition())
for q in f.Pads():
    n = nets[('U2', q.GetNumber())]; i = b.FindNet(n)
    if not i: i = p.NETINFO_ITEM(b, n); b.Add(i)
    q.SetNet(i)
b.FindFootprintByReference('C11').SetOrientationDegrees(180)
p.SaveBoard(os.environ['BRD'], b)
