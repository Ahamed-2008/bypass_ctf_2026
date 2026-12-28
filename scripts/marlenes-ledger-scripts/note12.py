# Five unknowns from linear congruences with 3 false rows per prime: RANSAC per prime, then CRT the solutions.
from lib import *
import hashlib
o,e=note(12);d=e['observations.json'];random.seed(1);X=[0]*5;M=1
for t in d['tables']:
    p=t['p'];S=set()
    for _ in range(3000):
        C=random.sample(t['rows'],5);s=solve([r[:5] for r in C],[r[5] for r in C],p)
        if s and sum(sum(a*b for a,b in zip(r,s))%p==r[5] for r in t['rows'])>=15:S.add(tuple(s))
    print(p,S);s=S.pop()
    X=[x+M*((v-x)*pow(M,-1,p)%p) for x,v in zip(X,s)];M*=p
a=','.join(map(str,X));print(hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);commit(12,a)
