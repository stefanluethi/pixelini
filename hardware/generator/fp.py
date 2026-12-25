import uuid
U=lambda:str(uuid.uuid4()); D='hardware/weartube.pretty/'
def rect(l,x0,y0,x1,y1,w): return f'(fp_rect (start {x0} {y0}) (end {x1} {y1}) (stroke (width {w}) (type solid)) (fill no) (layer "{l}") (uuid "{U()}"))\n'
def circ(l,x,y,r): return f'(fp_circle (center {x} {y}) (end {x+r} {y}) (stroke (width 0.1) (type solid)) (fill yes) (layer "{l}") (uuid "{U()}"))\n'
def pad(n,x,y,w,h,layers='"F.Cu" "F.Paste" "F.Mask"',shape='roundrect'): return f'(pad "{n}" smd {shape} (at {x} {y}) (size {w} {h}) (layers {layers}){" (roundrect_rratio 0.2)" if shape=="roundrect" else ""} (uuid "{U()}"))\n'
def write(name,descr,body,ty=2.5,attr='smd'):
    t=lambda k,v,y,l,h='':f'(property "{k}" "{v}" (at 0 {y} 0) (layer "{l}") {h} (uuid "{U()}") (effects (font (size 0.7 0.7) (thickness 0.1))))\n'
    open(D+name+'.kicad_mod','w').write(f'(footprint "{name}" (version 20240108) (generator "pcbnew") (generator_version "8.0") (layer "F.Cu")\n(descr "{descr}")\n{t("Reference","REF**",-ty,"F.SilkS")}{t("Value",name,ty,"F.Fab")}(attr {attr})\n{body})\n')
# ADXL367, datasheet figures 19, 64 and 67
b=''
for i,y in enumerate((-.75,-.25,.25,.75)): b+=pad(i+1,-.86,y,.39,.33)+pad(10-i,.86,y,.39,.33)
b+=pad(5,-.25,.91,.33,.39)+pad(6,.25,.91,.33,.39)+pad(12,-.25,-.91,.33,.39)+pad(11,.25,-.91,.33,.39)
write('ADXL367_LGA12','ADXL367, land pattern from Analog Devices datasheet figure 64',b+rect('F.Fab',-1.1,-1.15,1.1,1.15,.1)+rect('F.CrtYd',-1.3,-1.35,1.3,1.35,.05)+circ('F.SilkS',-1.45,-.95,.1),2.1)
# antenna
b=pad(1,1.8,0,1.0,1.6)+pad(2,-1.8,0,1.0,1.6)
write('RFECA3216','Walsin RFECA3216060A1T 2.4 GHz antenna. Pad 1 feed, pad 2 far end. Keep copper away on all layers.',b+rect('F.Fab',-1.55,-.8,1.55,.8,.1)+rect('F.CrtYd',-2.4,-.95,2.4,.95,.05)+circ('F.SilkS',2.6,-.6,.1),1.7)
# FH34SRJ-10S, contacts towards -y, cable enters from +y; numbered as the display's pins
b=''.join(pad(i+1,round(-2.25+.5*i,2),-1.25,.3,.8) for i in range(10))+pad('MP',-3.25,1.25,.4,.8)+pad('MP',3.25,1.25,.4,.8)
write('FH34SRJ-10S_LS013B7DH03','Hirose FH34SRJ-10S-0.5SH for the folded-back cable of LS013B7DH03. Pads carry the DISPLAY pin numbers, which is the reverse of the connector contact numbers. Cable enters from the side with the MP pads.',b+rect('F.Fab',-3.5,-1.9,3.5,1.75,.1)+rect('F.CrtYd',-3.65,-2.1,3.65,1.85,.05)+circ('F.SilkS',-2.7,-1.5,.1),2.8)
# pogo pads, 2 rows
b=''.join(pad(i+1,round(-1.905+1.27*(i%4),3),-.635 if i<4 else .635,.9,.9,'"F.Cu" "F.Mask"','rect' if i==0 else 'circle') for i in range(7))
write('Pads_1x07','Programming and serial pads for pogo pins, 1.27 mm pitch: 4 + 3',b+rect('F.CrtYd',-2.5,-1.25,2.5,1.25,.05),2,'smd exclude_from_pos_files exclude_from_bom')
