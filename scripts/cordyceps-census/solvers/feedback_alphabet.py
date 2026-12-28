"""Feedback Alphabet"""
from lib import *
x=load()["observations.json"];p=251;best=(0,)
for a in range(p):
    for per in range(5,11):
        C=[Counter() for _ in range(per)];c0=Counter()
        for m,c in x["probes"]:
            c0[(c[0]-m[0])%p]+=1
            for i in range(1,len(m)):C[i%per][(c[i]-m[i]-a*c[i-1])%p]+=1
        t=[q.most_common(1)[0] for q in C];s=sum(q[1] for q in t)
        if s>best[0]:best=(s,a,per,[q[0] for q in t],c0.most_common(1)[0][0])
print(best);_,a,per,k,c0=best;T=x["target"]
o="".join(chr((T[i]-(c0 if i==0 else k[i%per]+a*T[i-1]))%p) for i in range(len(T)));print(o)
if chk(o,x["answer_sha256"]):save(o)
