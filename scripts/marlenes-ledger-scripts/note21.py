# Per-prime roots consistent with sum, product and both tags, then CRT and match the SHA-256.
from lib import *
import hashlib
o,e=note(21);d=e['observations.json'];cs=[]
for p,s,q,a,b,t,u in d['rows']:
    cs.append((p,[v for v in range(p) if (v*v-s*v+q)%p==0 and (a*v*v+b*v-t)%p==0 and (v**3+3*v+5-u)%p==0]))
print(cs)
for ch in itertools.product(*[c for _,c in cs]):
    x=0;M=1
    for (p,_),v in zip(cs,ch): x+=M*((v-x)*pow(M,-1,p)%p);M*=p
    if hashlib.sha256(str(x).encode()).hexdigest()==d['answer_sha256']:commit(21,str(x))
