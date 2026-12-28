# Triangular quadratic map over GF(2): solve each output bit's linear and pairwise coefficients, then invert bit by bit.
from lib import *
import hashlib
o,e=note(8);d=e['observations.json'];F=[]
def mon(x,i): return [1]+[x>>j&1 for j in range(i)]+[(x>>j&1)&(x>>k&1) for j in range(i) for k in range(j)]
def gf2(rows,n): # rows ints with rhs at bit n
    piv={}
    for r in rows:
        for c in sorted(piv):
            if r>>c&1: r^=piv[c]
        if r&((1<<n)-1)==0:
            assert r==0;continue
        c=(r&-r).bit_length()-1
        for k in piv:
            if piv[k]>>c&1: piv[k]^=r
        piv[c]=r
    assert len(piv)==n; return [piv[c]>>n&1 for c in range(n)]
for i in range(24):
    n=len(mon(0,i));R=[sum(b<<k for k,b in enumerate(mon(x,i)+[((x^y)>>i)&1])) for x,y in d['probes']]
    F.append(gf2(R,n))
out=b''
for y in d['target']:
    x=0
    for i in range(24): x|=((y>>i&1)^sum(a&b for a,b in zip(F[i],mon(x,i)))%2)<<i
    out+=x.to_bytes(3,'little')
a=out.rstrip(b'\0').decode();print(out,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256'])
commit(8,a)
