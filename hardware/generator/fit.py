import sys,re,numpy as np
A=[];y=[];k=[]
for l in open(sys.argv[1]):
    m=re.match(r'n(\d+)_f(\d+) (\S+)',l)
    if not m: continue
    n,p,v=int(m[1]),32768/round(32768/int(m[2])),float(m[3])*1e3; A.append([1,p,p*n]);y.append(v);k.append(l.split()[0])
A=np.array(A);y=np.array(y)
c,*_=np.linalg.lstsq(A/y[:,None],np.ones(len(y)),rcond=None)
print('sleep uA, update uC, line uC',c.round(4)); print({a:(round(v,1),round((p-v)/v*100,1)) for a,v,p in zip(k,y,A@c)})
