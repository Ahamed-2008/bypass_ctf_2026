# Exact monic degree-9 polynomial: roots by full field scan.
from lib import *
import hashlib
o,e=note(22);d=e['observations.json'];p=d['p']
for c in (d['coefficients'],):
    r=[]
    for x in range(p):
        v=0
        for a in reversed(c): v=(v*x+a)%p
        if v==0:r.append(x)
    a=','.join(map(str,r));print(a,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);commit(22,a)
