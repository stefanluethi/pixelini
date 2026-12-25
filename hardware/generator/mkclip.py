import struct, zlib, sys
# independent generator: frames alternate so that exactly `n` lines change per frame
def upd(screen, ls):
    return b'\1'+b''.join(bytes([y+1])+screen[y]+b'\0' for y in ls)+b'\0'
def clip(states, period, L=0):
    N=len(states); ups=[list(range(128))]
    seq=states+[states[L]]
    for i in range(1,N+1): ups.append([y for y in range(128) if seq[i][y]!=seq[i-1][y]])
    off=32+8*(N+1); tab=b''; data=b''
    for s,u in zip(seq,ups):
        if u:
            tab+=struct.pack('<IHH',off+len(data),len(u),0); data+=upd(s,u)
        else: tab+=struct.pack('<IHH',0,0,0)
    body=tab+data; tot=32+len(body)
    return struct.pack('<4sHHIIHHHHHHI',b'WTUB',1,32,tot,zlib.crc32(body),128,128,N,period,L,0,32)+body
def states(n, count=2):
    a=[bytes([0x55,0xAA][y&1] for _ in range(16)) for y in range(128)]
    b=[bytes(v^255 for v in r) if y<n else r for y,r in enumerate(a)]
    return [[a,b][i&1] for i in range(count)]
out=sys.argv[1]
for n,fps in [(8,10),(64,10),(128,10),(32,15),(128,15),(8,30),(64,5),(128,5),(48,12)]:
    open(f'{out}/n{n}_f{fps}.bin','wb').write(clip(states(n),round(32768/fps)))
# moving bar with loop start > 0, for looking at
fr=[[bytes([0 if (y//8)==(i%16) else 255])*16 for y in range(128)] for i in range(32)]
open(f'{out}/bar.bin','wb').write(clip(fr,3277,16))
