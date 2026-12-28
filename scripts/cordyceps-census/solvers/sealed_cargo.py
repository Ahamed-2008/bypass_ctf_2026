"""Sealed Cargo"""
from lib import *
from functools import lru_cache
x=raw()["cargo.json"];w=x["weights"];n=len(w);bad=[1<<a|1<<b for a,b in x["incompatibilities"]]
ok=[m for m in range(1,1<<n) if sum(w[i] for i in range(n) if m>>i&1)<=x["capacity"] and not any(m&b==b for b in bad)]
by=defaultdict(list)
for m in ok:by[(m&-m).bit_length()-1].append(m)
t=lambda m:tuple(i for i in range(n) if m>>i&1)
for v in by.values():v.sort(key=t)
@lru_cache(None)
def f(r):
    if not r:return 0
    return 1+min(f(r&~m) for m in by[(r&-r).bit_length()-1] if m&~r==0)
r=(1<<n)-1;k=f(r);o=[]
while r:
    for m in by[(r&-r).bit_length()-1]:
        if m&~r==0 and f(r&~m)==f(r)-1:o.append(t(m));r&=~m;break
print(k,o);put(f"{k}|"+";".join(",".join(map(str,c)) for c in o))
