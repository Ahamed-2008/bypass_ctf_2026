"""Residue Mirror"""
from lib import *
from sympy.ntheory.modular import crt
from sympy.ntheory.modular import crt
x=load()["observations.json"];O=[]
for p,S,P,a,b,q,c in x["rows"]:
    O.append([v for v in range(p) if (v*v-S*v+P)%p==0 and (a*v*v+b*v)%p==q and (v**3+3*v+5)%p==c])
print([len(o) for o in O])
for t in itertools.product(*O):
    N=int(crt([r[0] for r in x["rows"]],list(t))[0])
    if N<2**105 and chk(str(N),x["answer_sha256"]):print(N);save(str(N))
