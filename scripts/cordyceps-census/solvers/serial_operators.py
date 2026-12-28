"""Serial Operators"""
from lib import *
x=load()["observations.json"];p=x["p"];K={}
g=defaultdict(list)
for l,a,b in x["probes"]:g[l].append((a,b))
for l,t in g.items():
    best=(0,)
    for (a,b),(c,d) in itertools.combinations(t,2):
        m=(b-d)*pow(a-c,-1,p)%p;q=(b-m*a)%p;best=max(best,(sum((m*u+q)%p==w for u,w in t),m,q))
    print(l,len(t),best);K[l]=best[1:]
v=x["terminal"]
for l in reversed(x["program"]):m,q=K[l];v=(v-q)*pow(m,-1,p)%p
print(v)
if chk(str(v),x["answer_sha256"]):save(str(v))
