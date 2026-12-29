from lib import *
from functools import lru_cache
import sys
x=load(38,1)["job-shop.json"]["jobs"];nJ=5
@lru_cache(None)
def f(pg,jr,mr):
    b=None
    for j in range(nJ):
        if pg[j]<3:
            v=f(*go_(pg,jr,mr,j));b=v if b is None or v<b else b
    return max(jr) if b is None else b
def go_(pg,jr,mr,j):
    m,d=x[j][pg[j]];e=max(jr[j],mr[m])+d;L=lambda t,i,v:t[:i]+(v,)+t[i+1:]
    return L(pg,j,pg[j]+1),L(jr,j,e),L(mr,m,e)
s=((0,)*5,(0,)*5,(0,)*3);best=f(*s);q=[]
for _ in range(15):
    for j in range(nJ):
        if s[0][j]<3 and f(*go_(*s,j))==best:q.append(j);s=go_(*s,j);break
print(best,q,f.cache_info());save(38,1,f"{best}|"+",".join(map(str,q)))
x=load(38,2)["observations.json"];p=x["p"];K={};n=5
g=defaultdict(list)
for l,a,b in x["probes"]:g[l].append((a,b))
for l,t in g.items():
    i=Counter(i for a,b in t for i in range(n) if a[i]!=b[i]).most_common(1)[0][0];bst=(0,)
    for j in range(n):
        if j==i:continue
        for (a,b),(c,d) in itertools.combinations(t,2):
            if (a[j]-c[j])%p==0:continue
            u=(b[i]-a[i])-(d[i]-c[i]);A=u*pow(a[j]-c[j],-1,p)%p;B=(b[i]-a[i]-A*a[j])%p
            bst=max(bst,(sum((v[i]-w[i]-A*w[j]-B)%p==0 for w,v in t),i,j,A,B))
    print(l,len(t),bst[0],end="; ");K[l]=bst[1:]
v=x["terminal"][:]
for l in reversed(x["program"]):i,j,A,B=K[l];v[i]=(v[i]-A*v[j]-B)%p
a=",".join(map(str,v));print(a)
if chk(a,x["answer_sha256"]):save(38,2,a);nxt(39)
