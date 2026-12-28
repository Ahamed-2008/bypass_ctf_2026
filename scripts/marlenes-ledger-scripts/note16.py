# Order-9 recurrence over F257 in 11 of 15 streams: majority vote on solved coefficients, run the target backwards 96 steps.
from lib import *
import hashlib
o,e=note(16);d=e['observations.json'];p=257;C=[]
for s in d['probes']:
    E=[s[i:i+10] for i in range(len(s)-9)];c=solve([r[:9] for r in E],[r[9] for r in E],p);C.append(c and tuple(c))
print(C);c=max([x for x in C if x],key=C.count)
t=d['terminal'][:]
assert all(sum(a*b for a,b in zip(c,t[i:i+9]))%p==t[i+9] for i in range(15))
for _ in range(96): t.insert(0,(t[8]-sum(a*b for a,b in zip(c[1:],t[:8])))*pow(c[0],-1,p)%p)
a=','.join(map(str,t[:9]));print(a,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);commit(16,a)
