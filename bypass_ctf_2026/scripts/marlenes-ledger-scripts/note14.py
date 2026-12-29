# Monic degree-9 polynomial with 5 false samples: RANSAC interpolation, then find roots by full field scan.
from lib import *
import hashlib
o,e=note(14);d=e['observations.json'];p=257;R=d['observations'];random.seed(2)
ev=lambda c,x:(sum(a*pow(x,k,p) for k,a in enumerate(c)))%p
while 1:
    C=random.sample(R,9);c=solve([[pow(x,k,p) for k in range(9)] for x,_ in C],[(y-pow(x,9,p))%p for x,y in C],p)+[1]
    if sum(ev(c,x)==y for x,y in R)>=22:break
r=[x for x in range(p) if ev(c,x)==0];a=','.join(map(str,r));print(a,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);commit(14,a)
