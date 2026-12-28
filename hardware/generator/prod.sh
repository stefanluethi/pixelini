cd "$(git rev-parse --show-toplevel)" || exit 1; O=hardware/production; rm -rf $O; mkdir -p $O/gerber; B=hardware/pixelini.kicad_pcb
kicad-cli pcb export gerbers -o $O/gerber/ -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts --subtract-soldermask --no-protel-ext $B >/dev/null; kicad-cli pcb export drill -o $O/gerber/ --format excellon --excellon-separate-th --generate-map --map-format gerberx2 $B >/dev/null; kicad-cli pcb export pos -o $O/pos.csv --format csv --units mm --side front --exclude-dnp $B >/dev/null
python3 - <<'P'
import csv,zipfile,glob,os
O='hardware/production/'; jl=[r for r in csv.DictReader(open('hardware/bom.csv')) if r['LCSC Part #']]
w=csv.writer(open(O+'jlcpcb-bom.csv','w')); w.writerow(['Comment','Designator','Footprint','JLCPCB Part #']); [w.writerow([r['Comment'],r['Designator'],r['Footprint'],r['LCSC Part #']]) for r in jl]
refs={d for r in jl for d in r['Designator'].split(',')}; got=set(); w=csv.writer(open(O+'jlcpcb-placement.csv','w')); w.writerow(['Designator','Mid X','Mid Y','Layer','Rotation'])
for r in csv.DictReader(open(O+'pos.csv')):
    if r['Ref'] in refs: got.add(r['Ref']); w.writerow([r['Ref'],r['PosX']+'mm',r['PosY']+'mm','Top',r['Rot']])
os.remove(O+'pos.csv'); z=zipfile.ZipFile(O+'pixelini-gerbers.zip','w',zipfile.ZIP_DEFLATED); [z.write(f,os.path.basename(f)) for f in sorted(glob.glob(O+'gerber/*'))]; print('production',len(refs),len(got),refs-got)
P
