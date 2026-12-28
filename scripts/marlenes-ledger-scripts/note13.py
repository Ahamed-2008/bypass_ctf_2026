# Stateful affine stream over F257: get a from two probes, brute-force b, check the state recurrence, decrypt.
from lib import *
import hashlib
o,e=note(13);d=e['observations.json'];p=257;P=d['probes']
(x,y),(u,v)=P[0],P[1];a=(y[0]-v[0])*pow(x[0]-u[0],-1,p)%p;q=(y[0]-a*x[0])%p
for b in range(p):
    s0=(q-b)%p
    def run(x,y,s):
        for i,j in zip(x,y):
            if (a*i+b+s-j)%p: return 0
            s=(3*s+5*i+j)%p
        return 1
    if all(run(x,y,s0) for x,y in P):
        s=s0;r=[]
        for j in d['target']:
            i=(j-b-s)*pow(a,-1,p)%p;r.append(i);s=(3*s+5*i+j)%p
        t=''.join(map(chr,r));print(a,b,s0,t,hashlib.sha256(t.encode()).hexdigest()==d['answer_sha256']);commit(13,t)
