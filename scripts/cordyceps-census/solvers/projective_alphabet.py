"""Projective Alphabet"""
from lib import *
from sympy import isprime
from sympy import isprime
x=load()["observations.json"];p=257;Q=[(u,v) for u,v in x["probes"] if u<p and v<p]
s=ransac([[u,1,-v] for u,v in Q],[u*v for u,v in Q],p,len(Q)-9);a,b,d=map(int,s)
def f(u):
    if u==p:return a
    z=(u+d)%p;return p if z==0 else (a*u+b)*pow(z,-1,p)%p
inv={f(u):u for u in range(p+1)};o="".join(chr(inv[t]) for t in x["target"]);print(o)
if chk(o,x["answer_sha256"]):save(o)
