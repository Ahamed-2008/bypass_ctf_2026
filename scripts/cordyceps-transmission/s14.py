import sys;sys.path.insert(0,'.')
from lib import *
q=load(14);d=J(q[0]);t=d['terminals'];n=len(t);V=sys.argv[1]
T={}
for i in range(n):T[i,i+1]={s:(d['leaf_costs'][s][t[i]],f"{s}({t[i] if V=='t' else i})") for s in d['symbols']}
for w in range(2,n+1):
    for i in range(n-w+1):
        b={}
        for m in range(i+1,i+w):
            L=T[i,m];R=T[m,i+w]
            for p,l,r,c in d['rules']:
                if l in L and r in R:
                    e=(c+L[l][0]+R[r][0],f"{p}({L[l][1]},{R[r][1]})")
                    if p not in b or e<b[p]:b[p]=e
        T[i,i+w]=b
c,s=T[0,n][d['root']];A=f"{c}|{s}";print(A)
d=J(q[1]);rows=[(1<<int(k),v) for k,v in d['known'].items()]+[(sum(1<<c for c in p['cells']),p['parity']) for p in d['parities']]
W=d['width'];x=gf2(rows,W*W);B=''.join(str(x>>i&1) for i in range(W*W));print(B,zlib.crc32(B.encode())==d['checksum'])
save(14,A,B)
