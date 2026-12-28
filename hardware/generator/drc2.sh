: "${S:?set S to the work folder, see hardware/generator/README.md}"; cd "$(git rev-parse --show-toplevel)"
kicad-cli pcb drc --severity-all --format json -o $S/drc.json ${BRD:-hardware/pixelini.kicad_pcb} >/dev/null; python3 -I -c "
import json,collections;d=json.load(open('$S/drc.json'));print(collections.Counter(x['type'] for x in d['violations']),'unrouted',len(d['unconnected_items']),'parity',0)
[print(x['type'],x['description'][:90],[(i['description'][:48],round(i['pos']['x']-100,2),round(i['pos']['y']-50,2)) for i in x['items']]) for x in ([v for v in d['violations'] if 'lib_' not in v['type']]+d['unconnected_items'])[:14]]"
