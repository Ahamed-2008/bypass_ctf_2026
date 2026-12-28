"""Signed Road Register"""
from lib import *
x=raw()["observations.json"];K=x["constraints"];V=sorted({s for a,b,_ in K for s in(a,b)});print(len(V),{k:v for k,v in x.items() if k!="constraints"});rg=random.Random(1);best=(0,)
for _ in range(20000):
    rg.shuffle(K);p={V[0]:0};ch=1
    while ch:
        ch=0
        for a,b,v in K:
            if a in p and b not in p:p[b]=p[a]+v;ch=1
            elif b in p and a not in p:p[a]=p[b]-v;ch=1
    g=sum(p[b]-p[a]==v for a,b,v in K if a in p and b in p)
    if g>best[0]:best=(g,p)
    if g>=len(K)-6:break
print(best[0],len(K),len(best[1]))
o=sorted(best[1],key=best[1].get)
for z in(o,o[::-1]):
    if put(",".join(z),x["answer_sha256"]):break
