"""Line of Sight"""
from lib import *
from fractions import Fraction as Fr
x=raw()["observations.json"];Y=x["rays"];C=set()
cr=lambda a,b:(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]);dt=lambda a,b:sum(p*q for p,q in zip(a,b))
for (_,p,d),(_,q,e) in itertools.combinations(Y,2):
    n=cr(d,e);w=[b-a for a,b in zip(p,q)]
    if not any(n) or dt(n,w):continue
    t=Fr(dt(cr(w,e),n),dt(n,n));C.add(tuple(a+t*b for a,b in zip(p,d)))
R=[]
for c in C:
    on=[i for i,p,d in Y if not any(cr([a-b for a,b in zip(c,p)],d)) and dt([a-b for a,b in zip(c,p)],d)>0];R.append((len(on),tuple(map(str,c)),on))
R.sort(reverse=True);print([r[:2] for r in R[:4]])
for r in R[:3]:
    if r[0]==18:put(",".join(r[1])+"|"+",".join(sorted(i for i,*_ in Y if i not in r[2])),x["answer_sha256"])
