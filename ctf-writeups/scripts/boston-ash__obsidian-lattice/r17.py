import json,sys,functools,itertools;sys.path.insert(0,'.')
from modlib import solve
d=json.load(open('rec17_0/fractional.json'));P=d['prime'];R=d['rows']
# NE (deg17) - y*DE (deg16 monic) = 0
s=solve([[pow(x,i,P) for i in range(18)]+[-y*pow(x,i,P) for i in range(16)]+[y*pow(x,16,P)] for x,y in R],P)
assert s,'no unique solution'
NE=s[:18];DE=s[18:]+[1];ev=lambda c,x:sum(a*pow(x,i,P) for i,a in enumerate(c))%P
bad=sorted(x for x,y in R if ev(DE,x)==0);good=[(x,y) for x,y in R if x not in bad]
t=solve([[pow(x,i,P) for i in range(6)]+[-y*pow(x,i,P) for i in range(4)]+[y*pow(x,4,P)] for x,y in good],P)
N=t[:6];D=t[6:]+[1];print(len(bad),N,D,all(ev(N,x)==y*ev(D,x)%P for x,y in good),all(ev(N,x)!=y*ev(D,x)%P for x,y in R if x in bad))
A='|'.join(','.join(map(str,v)) for v in(N,D,bad))
d=json.load(open('rec17_1/cargo.json'));W=d['weights'];C=d['capacity'];I={frozenset(p) for p in d['incompatibilities']};n=len(W)
def subs(rem):
    o=[]
    def go(c,w,rest):
        o.append(tuple(c))
        for k,i in enumerate(rest):
            if w+W[i]<=C and all(frozenset((i,j)) not in I for j in c):go(c+[i],w+W[i],rest[k+1:])
    go([rem[0]],W[rem[0]],rem[1:]);return sorted(o)
@functools.lru_cache(None)
def f(rem,k):
    if not rem:return () if k==0 else None
    if k==0 or sum(W[i] for i in rem)>C*k:return None
    for s in subs(rem):
        r=f(tuple(i for i in rem if i not in s),k-1)
        if r is not None:return (s,)+r
for k in range(1,16):
    r=f(tuple(range(n)),k)
    if r:break
B=f'{k}|'+';'.join(','.join(map(str,s)) for s in r);print(B)
json.dump([A,B],open('ans17.json','w'))