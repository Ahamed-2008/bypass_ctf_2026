"""Factory Interlock"""
from lib import *
from functools import lru_cache
import sys
from functools import lru_cache
import sys
x=load()["job-shop.json"]["jobs"];nJ=5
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
print(best,q,f.cache_info());save(f"{best}|"+",".join(map(str,q)))
