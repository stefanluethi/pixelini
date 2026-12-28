: "${S:?set S to the work folder, see hardware/generator/README.md}"; cd "$(git rev-parse --show-toplevel)/hardware"
python3 $S/gen.py . $S/parts.json $S/exp.json || exit 1
kicad-cli sch upgrade pixelini.kicad_sch 2>&1 | tail -1; kicad-cli sym upgrade pixelini.kicad_sym 2>&1 | tail -1
kicad-cli sch erc --severity-all --format json -o $S/erc.json pixelini.kicad_sch 2>&1 | tail -1
kicad-cli sch export netlist --format kicadxml -o $S/net.xml pixelini.kicad_sch >/dev/null 2>&1
kicad-cli sch export pdf -o $S/sch.pdf pixelini.kicad_sch >/dev/null 2>&1; pdftoppm -r 110 -png $S/sch.pdf $S/sch
python3 -I - $S <<'P'
import sys,json,collections,xml.etree.ElementTree as E
S=sys.argv[1]; e=json.load(open(S+'/erc.json')); v=[x for s in e['sheets'] for x in s['violations']]
print('ERC',collections.Counter((x['severity'],x['type']) for x in v))
seen=set()
for x in v:
    if x['type'] in seen: continue
    seen.add(x['type']); print('  ',x['type'],x['description'],[i['description'][:70] for i in x['items']])
want={frozenset(map(tuple,n)):k for k,n in json.load(open(S+'/exp.json'))['nets'].items()}
got={}
for n in E.parse(S+'/net.xml').getroot().find('nets'):
    s=frozenset((a.get('ref'),a.get('pin')) for a in n if not a.get('ref').startswith('#'))
    if not n.get('name').startswith('unconnected'): got[s]=n.get('name')
print('nets',len(got),'expected',len(want),'mismatch',[want[k] for k in want if k not in got],[got[k] for k in got if k not in want])
print('single-pin nets',[k for s,k in want.items() if len(s)<2])
P
