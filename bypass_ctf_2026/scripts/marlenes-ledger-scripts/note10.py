# Periodic additive stream mod 251 with feedback: grid search over a and the period with per-position key voting.
from lib import *
from collections import Counter
import hashlib
o,e=note(10);d=e['observations.json'];p=251;print({k:v for k,v in d.items() if k!='probes'},len(d['probes']))
best=(0,)
for a in range(1,p):
  for T in range(5,11):
    C=[Counter() for _ in range(T)]
    for m,c in d['probes']:
        for i in range(1,len(m)): C[i%T][(c[i]-m[i]-a*c[i-1])%p]+=1
    k=[x.most_common(1)[0] for x in C];best=max(best,(sum(x[1] for x in k),-T,a,[x[0] for x in k]))
print(best);_,T,a,k=best;T=-T
k0=Counter((c[0]-m[0])%p for m,c in d['probes']).most_common(1)[0][0]
t=d['target'];t=t if isinstance(t,list) else list(bytes.fromhex(t))
s=bytes([(t[0]-k0)%p]+[(t[i]-k[i%T]-a*t[i-1])%p for i in range(1,len(t))]);print(s)
x=s.decode();print(hashlib.sha256(x.encode()).hexdigest()==d.get('answer_sha256'));commit(10,x)
