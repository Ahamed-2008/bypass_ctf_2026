"""Drifted Public Clocks"""
from lib import *
from fractions import Fraction as Fr
x=raw()["observations.json"];g=defaultdict(list)
for c,t,l in x["tie_points"]:g[c].append((t,l))
K={}
for c,L in g.items():
    b=(0,)
    for (a,p),(d,q),(e,r) in itertools.combinations(L,3):
        if len({a,d,e})<3:continue
        A=(Fr(r-p,e-a)-Fr(q-p,d-a))/(e-d)
        if A<=0 or A.denominator>1:continue
        B=Fr(q-p,d-a)-A*(a+d);C_=p-A*a*a-B*a
        b=max(b,(sum(A*t*t+B*t+C_==l for t,l in L),A,B,C_))
    K[c]=b;print(c,len(L),b[0],end="; ")
o=[]
for c,l in x["targets"]:
    _,A,B,C_=K[c];A,B,C_=int(A),int(B),int(C_);t=np.arange(100000,dtype=np.int64);h=np.nonzero(A*t*t+B*t+C_==l)[0];o.append(str(h[0]) if len(h)==1 else str(h))
print(o);put(",".join(o),x["answer_sha256"])
