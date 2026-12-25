"""Creates the first version of the KiCad schematic. Edit it in KiCad afterwards."""
import uuid, sys, json, math
OUT=sys.argv[1]; G=2.54
U=lambda: str(uuid.uuid4()); ROOT=U()
f=lambda v:('%.3f'%v).rstrip('0').rstrip('.') if '.' in '%.3f'%v else '%.3f'%v
def eff(size=1.27,just='',hide=False): return f'(effects (font (size {size} {size})){f" (justify {just})" if just else ""}{" (hide yes)" if hide else ""})'
def pin(t,x,y,a,l,name,num): return f'(pin {t} line (at {f(x)} {f(y)} {a}) (length {l}) (name "{name}" {eff()}) (number "{num}" {eff()}))'
syms={}; pins={}
def sym(name,ref,body,plist,power=False,hide=False,numhide=False):
    pins[name]={p[6]:(p[1],p[2],p[3]) for p in plist}
    pw='(power)' if power else ''
    syms[name]=lambda n: f'''(symbol "{n}" {pw} {'(pin_numbers hide)' if numhide else ''} (pin_names (offset 0.5) {'hide' if hide else ''}) (exclude_from_sim no) (in_bom {'no' if power else 'yes'}) (on_board yes)
 (property "Reference" "{ref}" (at 0 2.54 0) {eff(hide=power)}) (property "Value" "{name}" (at 0 -2.54 0) {eff()}) (property "Footprint" "" (at 0 0 0) {eff(hide=True)}) (property "Datasheet" "" (at 0 0 0) {eff(hide=True)}) (property "Description" "" (at 0 0 0) {eff(hide=True)})
 (symbol "{name}_0_1" {body}) (symbol "{name}_1_1" {' '.join(pin(*p) for p in plist)}))'''
def box(name,ref,left,right,w,types={}):
    n=max(len(left),len(right)); h=(n+1)*G; top=math.floor(n/2)*G
    pl=[]
    for side,lst in((-1,left),(1,right)):
        for i,p in enumerate(lst):
            if p is None: continue
            num,nm=p; pl.append((types.get(num,'bidirectional'),side*(w/2+G),top-i*G,0 if side<0 else 180,G,nm,num))
    sym(name,ref,f'(rectangle (start {f(-w/2)} {f(top+G)}) (end {f(w/2)} {f(top+G-h)}) (stroke (width 0.254) (type default)) (fill (type background)))',pl)
ln=lambda *p,w=0.254:'(polyline (pts '+' '.join(f'(xy {f(x)} {f(y)})' for x,y in p)+f') (stroke (width {w}) (type default)) (fill (type none)))'
two=lambda t1='passive',t2='passive':[(t1,0,3.81,270,2.54,'1','1'),(t2,0,-3.81,90,2.54,'2','2')]
sym('R','R','(rectangle (start -1.016 -1.27) (end 1.016 1.27) (stroke (width 0.254) (type default)) (fill (type none)))',two(),hide=True,numhide=True)
sym('C','C',ln((-2.032,.6),(2.032,.6),w=.5)+ln((-2.032,-.6),(2.032,-.6),w=.5)+ln((0,1.27),(0,.6))+ln((0,-1.27),(0,-.6)),two(),hide=True,numhide=True)
sym('L','L',''.join(f'(arc (start 0 {f(1.27-.8467*i)}) (mid .4234 {f(1.27-.8467*i-.4233)}) (end 0 {f(1.27-.8467*(i+1))}) (stroke (width 0.254) (type default)) (fill (type none)))' for i in range(3)),two(),hide=True,numhide=True)
sym('Z','Z','(rectangle (start -1.016 -1.27) (end 1.016 1.27) (stroke (width 0.254) (type dash)) (fill (type none)))',two(),hide=True,numhide=True)
sym('Crystal2','Y','(rectangle (start -1.143 -.5) (end 1.143 .5) (stroke (width 0.3) (type default)) (fill (type none)))'+ln((-1.9,.95),(1.9,.95),w=.5)+ln((-1.9,-.95),(1.9,-.95),w=.5)+ln((0,1.27),(0,.95))+ln((0,-1.27),(0,-.95)),two(),hide=True)
box('Crystal4','Y',[('1','X1'),('2','GND')],[('3','X2'),('4','GND')],10.16,{k:'passive' for k in '1234'})
sym('Battery','BT',ln((-2.3,.6),(2.3,.6),w=.3)+ln((-1.2,-.6),(1.2,-.6),w=.6)+ln((0,1.27),(0,.6))+ln((0,-1.27),(0,-.6))+ln((1.2,2),(2.2,2))+ln((1.7,1.5),(1.7,2.5)),two('power_out'),hide=True)
sym('Button','SW',ln((0,1.27),(1.3,-1))+'(circle (center 0 1.27) (radius .35) (stroke (width .254) (type default)) (fill (type none))) (circle (center 0 -1.27) (radius .35) (stroke (width .254) (type default)) (fill (type none)))',two(),hide=True)
sym('Antenna','ANT',ln((0,-1.27),(0,3.5))+ln((-1.6,3.5),(0,1.2),(1.6,3.5)),[('passive',0,-3.81,90,2.54,'FEED','1'),('passive',5.08,-3.81,90,2.54,'END','2')],hide=True)
sym('GND','#PWR',ln((0,0),(0,-1.27))+ln((-1.27,-1.27),(1.27,-1.27),(0,-2.54),(-1.27,-1.27)),[('power_in',0,0,270,0,'GND','1')],power=True,hide=True,numhide=True)
sym('PWR_FLAG','#FLG',ln((0,0),(0,1.27),(-1,1.9),(0,2.54),(1,1.9),(0,1.27)),[('power_out',0,0,90,0,'pwr','1')],power=True,hide=True,numhide=True)
PI='power_in'
box('EFR32BG22_QFN32','U',
 [('26','VREGVDD'),('29','AVDD'),('30','IOVDD'),None,('25','VREGSW'),('28','DVDD'),('10','RFVDD'),('13','PAVDD'),('24','DECOUPLE'),None,('7','HFXTAL_I'),('8','HFXTAL_O'),('32','PD00/LFXTAL_O'),('31','PD01/LFXTAL_I'),None,('12','RF2G4_IO'),None,('27','VREGVSS'),('11','RFVSS'),('33','EP')],
 [('9','~{RESET}'),('18','PA01/SWCLK'),('19','PA02/SWDIO'),None,('22','PA05'),('20','PA03'),('21','PA04'),('23','PA06'),None,('15','PB01'),('17','PA00'),('5','PC04'),('6','PC05'),None,('1','PC00'),('2','PC01'),('3','PC02'),('4','PC03'),('16','PB00'),('14','PB02')],35.56,
 {**{k:PI for k in('26','29','30','28','10','13','27','11','33')},'25':'passive','24':'passive','7':'passive','8':'passive','9':'input','12':'passive'})
box('ADXL367','U',[('10','VS'),('12','VDDIO'),('9','VREG_OUT'),None,('8','ADC_IN'),('7','GND'),('11','GND')],[('4','CS/SCL'),('2','MOSI/SDA'),('3','MISO/ASEL'),('1','SCLK'),None,('5','INT1'),('6','INT2')],22.86,{'10':PI,'12':PI,'7':PI,'11':PI,'9':'passive','8':'passive','3':'input','1':'input','4':'input','5':'output','6':'output'})
box('LS013B7DH03','J',[(str(i+1),n) for i,n in enumerate(['SCLK','SI','SCS','EXTCOMIN','DISP','VDDA','VDD','EXTMODE','VSS','VSSA'])],[],17.78,{**{str(i):'input' for i in(1,2,3,4,5,8)},**{str(i):PI for i in(6,7,9,10)}})
box('Pads_1x07','J',[(str(i+1),str(i+1)) for i in range(7)],[],7.62,{str(i+1):'passive' for i in range(7)})
items=[]; bom=[]; exp={}
cnt={'#PWR':0,'#FLG':0}
def wire(a,b,c,d): items.append(f'(wire (pts (xy {f(a)} {f(b)}) (xy {f(c)} {f(d)})) (stroke (width 0) (type default)) (uuid "{U()}"))')
def place(s,ref,val,X,Y,fp='',lcsc='',mpn='',note='',dnp=False,tx=None,bomx=True):
    X,Y=X*G,Y*G
    power=s in('GND','PWR_FLAG'); bx=s in('EFR32BG22_QFN32','ADXL367','LS013B7DH03','Pads_1x07','Crystal4')
    ys=[p[1] for p in pins[s].values()]; dx,dy=(0,-max(ys)-5.6) if bx else (3.2,-1)
    just='' if bx else 'left'
    props=[('Reference',ref,X+dx,Y+dy,power),('Value',val,X+dx,Y+dy+2.2,s=='PWR_FLAG'),('Footprint',fp,X,Y,True),('Datasheet','',X,Y,True),('LCSC',lcsc,X,Y,True),('MPN',mpn,X,Y,True),('Note',note,X,Y,True)]
    if s=='GND': props[1]=('Value','GND',X,Y+4,True)
    items.append(f'(symbol (lib_id "weartube:{s}") (at {f(X)} {f(Y)} 0) (unit 1) (exclude_from_sim no) (in_bom {"yes" if bomx and not power else "no"}) (on_board yes) (dnp {"yes" if dnp else "no"}) (uuid "{U()}") '+' '.join(f'(property "{a}" "{b}" (at {f(c)} {f(d)} 0) {eff(just=just if not power else "",hide=h)})' for a,b,c,d,h in props if b or a in('Reference','Value','Footprint','Datasheet'))+' '.join(f' (pin "{n}" (uuid "{U()}"))' for n in pins[s])+f' (instances (project "weartube" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
    if not power: bom.append(dict(ref=ref,value=val,fp=fp,lcsc=lcsc,mpn=mpn,note=note,dnp=dnp,bom=bomx))
def gnd(x,y): cnt['#PWR']+=1; place('GND',f"#PWR{cnt['#PWR']:02d}",'GND',x/G,y/G)
def conn(s,ref,X,Y,nets):
    for n,(px,py,a) in pins[s].items():
        net=nets.get(n); x,y=X*G+px,Y*G-py
        if net is None:
            if s!='Antenna' : items.append(f'(no_connect (at {f(x)} {f(y)}) (uuid "{U()}"))')
            continue
        exp.setdefault(net,set()).add((ref,n))
        dx,dy={0:(-1,0),180:(1,0),270:(0,-1),90:(0,1)}[a]; x2,y2=x+dx*G,y+dy*G; wire(x,y,x2,y2)
        if net=='GND' : gnd(x2,y2); continue
        rot,j={(-1,0):(180,'right bottom'),(1,0):(0,'left bottom'),(0,-1):(90,'left bottom'),(0,1):(270,'right bottom')}[(dx,dy)]
        items.append(f'(label "{net}" (at {f(x2)} {f(y2)} {rot}) {eff(just=j)} (uuid "{U()}"))')
def add(s,ref,val,X,Y,nets,**k): place(s,ref,val,X,Y,**k); conn(s,ref,X,Y,nets)
def text(t,X,Y,size=2): items.append(f'(text "{t}" (exclude_from_sim no) (at {f(X*G)} {f(Y*G)} 0) {eff(size,"left")} (uuid "{U()}"))')
def frame(x0,y0,x1,y1,title):
    items.append(f'(rectangle (start {f(x0*G)} {f(y0*G)}) (end {f(x1*G)} {f(y1*G)}) (stroke (width 0.15) (type dash)) (fill (type none)) (uuid "{U()}"))'); text(title,x0+1,y0+1.5)
C4,R4='Capacitor_SMD:C_0402_1005Metric','Resistor_SMD:R_0402_1005Metric'
P=json.load(open(sys.argv[2]))   # part choices
def cap(ref,key,X,Y,a,b='GND',**k): p=P[key]; add('C',ref,p['v'],X,Y,{'1':a,'2':b},fp=p.get('fp',C4),lcsc=p['c'],mpn=p['m'],**k)
def part(s,ref,key,X,Y,nets,**k): p=P[key]; add(s,ref,p['v'],X,Y,nets,fp=p['fp'],lcsc=p['c'],mpn=p['m'],note=p.get('n',''),**k)
# ---- battery
frame(6,6,56,24,'Battery and bulk storage')
part('Battery','BT1','clip',10,15,{'1':'VBAT_CELL','2':'GND'})
part('R','R1','r0',19,15,{'1':'VBAT_CELL','2':'VBAT'})
cap('C1','c100u',27,15,'VBAT'); cap('C2','c100u',35,15,'VBAT',dnp=True)
for i,n in enumerate(['VBAT','VDCDC','LCD_VDD','GND']):
    x=43+i*3.5; cnt['#FLG']+=1; place('PWR_FLAG',f"#FLG{cnt['#FLG']:02d}",'PWR_FLAG',x,13); wire(x*G,13*G,x*G,15*G)
    if n=='GND': gnd(x*G,15*G)
    else: items.append(f'(label "{n}" (at {f(x*G)} {f(15*G)} 270) {eff(just="right bottom")} (uuid "{U()}"))')
part('C','MP1','stop',51.5,18,{}); part('C','MP2','stop',51.5,22,{})
text('MP1, MP2: stops for the cell',42,23,1.5)
text('Remove R1 to measure the supply current. C2 is optional.',7,23,1.5)
# ---- MCU
frame(6,26,102,79,'Bluetooth MCU')
u={'26':'VBAT','29':'VBAT','30':'VBAT','25':'VREGSW','28':'VDCDC','10':'VDCDC','13':'VDCDC','24':'DECOUPLE','7':'HFX_I','8':'HFX_O','32':'LFX_O','31':'LFX_I','12':'RF_OUT','27':'GND','11':'GND','33':'GND',
'9':'RESETn','18':'SWCLK','19':'SWDIO','22':'BTN_A','20':'BTN_B','21':'UART_TX','23':'UART_RX','15':'IMU_INT1','17':'IMU_INT2','5':'I2C_SDA','6':'I2C_SCL','1':'LCD_SCLK','2':'LCD_SI','3':'LCD_SCS','4':'LCD_DISP','16':'LCD_EXTCOMIN','14':'LCD_VDD'}
part('EFR32BG22_QFN32','U1','mcu',50,47,u)
cap('C3','c4u7',10,34,'VBAT'); cap('C4','c100n1',17,34,'VBAT'); cap('C5','c100n1',24,34,'VBAT')
part('L','L1','l2u2',10,46,{'1':'VREGSW','2':'VDCDC'}); cap('C6','c4u7s',17,46,'VDCDC'); cap('C7','c100n',24,46,'VDCDC')
cap('C8','c100n',10,58,'VDCDC'); cap('C9','c100n',17,58,'VDCDC'); cap('C10','c1u',24,58,'DECOUPLE')
part('Crystal4','Y1','x38',15,71,{'1':'HFX_I','3':'HFX_O','2':'GND','4':'GND'})
part('Crystal2','Y2','x32',30,71,{'1':'LFX_O','2':'LFX_I'})
text('C3-C5: VREGVDD, AVDD, IOVDD.  C6-C9: L1 output, DVDD, RFVDD, PAVDD.',7,77.5,1.5)
text('Only PA and PB pins can wake the chip from EM2.',70,66,1.5); text('PA05 and PB01 can also wake it from EM4.',70,68,1.5)
text('All 18 GPIO pins are used. UART_RX needs the internal pull-up.',70,72,1.5)
text('PB02 supplies the display (max. 0.13 mW).',70,70,1.5)
text('Crystal load capacitors are inside U1.',38,75.5,1.5)
# ---- RF
frame(104,26,156,46,'Antenna matching (Silicon Labs AN930.2, T-match)')
part('L','L2','lrf',109,36,{'1':'RF_OUT','2':'RF_M1'}); part('C','C16','crf',116,36,{'1':'RF_M1','2':'GND'})
part('L','L3','lrf',124,36,{'1':'RF_M1','2':'RF_M2'}); part('C','C17','cdc',131,36,{'1':'RF_M2','2':'RF_ANT'})
part('Z','Z1','zp',137.5,36,{'1':'RF_ANT','2':'GND'},dnp=True)
part('Antenna','ANT1','ant',145,35,{'1':'RF_ANT','2':'RF_END'}); part('Z','Z2','zp',151,36,{'1':'RF_END','2':'GND'},dnp=True)
# ---- IMU
frame(58,6,120,24,'Motion sensor'); part('ADXL367','U2','imu',92,16,{'10':'VBAT','12':'VBAT','9':'IMU_VREG','8':'GND','7':'GND','11':'GND','4':'I2C_SCL','2':'I2C_SDA','3':'GND','1':'GND','5':'IMU_INT1','6':'IMU_INT2'})
text('I2C address 0x1D (ASEL low).',59,23,1.5)
cap('C11','c100n',61,15,'VBAT'); cap('C12','c100n',67,15,'VBAT'); cap('C13','c220n',73,15,'IMU_VREG')
part('R','R2','r10k',110,15,{'1':'VBAT','2':'I2C_SCL'}); part('R','R3','r10k',115,15,{'1':'VBAT','2':'I2C_SDA'})
# ---- display
frame(104,48,156,66,'Display connector'); part('LS013B7DH03','J1','fpc',128,57,{'1':'LCD_SCLK','2':'LCD_SI','3':'LCD_SCS','4':'LCD_EXTCOMIN','5':'LCD_DISP','6':'LCD_VDD','7':'LCD_VDD','8':'LCD_VDD','9':'GND','10':'GND'})
cap('C14','c1u',141,57,'LCD_VDD'); cap('C15','c100n',148,57,'LCD_VDD')
# ---- buttons, debug
frame(122,6,156,24,'Buttons'); part('Button','SW1','sw',127,15,{'1':'BTN_A','2':'GND'}); part('Button','SW2','sw',137,15,{'1':'BTN_B','2':'GND'}); part('Button','SW3','rst',147,15,{'1':'RESETn','2':'GND'}); text('Pull-ups are inside U1. SW3 is pressed through a hole in the lid.',123,23,1.5)
frame(104,68,156,79,'Programming and serial pads'); part('Pads_1x07','J2','pads',128,74.5,{'1':'VBAT','2':'SWDIO','3':'SWCLK','4':'RESETn','5':'UART_TX','6':'UART_RX','7':'GND'},bomx=False)
sheet=f'''(kicad_sch (version 20231120) (generator "eeschema") (generator_version "8.0") (uuid "{ROOT}") (paper "A3")
(title_block (title "Weartube") (date "2026-12-23") (rev "A") (comment 1 "EFR32BG22, 27 x 34 mm"))
(lib_symbols {' '.join(syms[s]('weartube:'+s) for s in syms)})
{chr(10).join(items)}
(sheet_instances (path "/" (page "1"))))'''
open(OUT+'/weartube.kicad_sch','w').write(sheet)
open(OUT+'/weartube.kicad_sym','w').write('(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor") (generator_version "8.0")\n'+'\n'.join(syms[s](s) for s in syms)+')')
open(OUT+'/sym-lib-table','w').write('(sym_lib_table (version 7) (lib (name "weartube")(type "KiCad")(uri "${KIPRJMOD}/weartube.kicad_sym")(options "")(descr "")))\n')
json.dump({'bom':bom,'nets':{k:sorted(v) for k,v in exp.items()}},open(sys.argv[3],'w'))
