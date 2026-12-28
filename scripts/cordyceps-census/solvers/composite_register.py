"""Composite Register"""
from lib import *
from sympy.ntheory.modular import crt
from sympy.ntheory.modular import crt
x=load()["observations.json"];p=257;M=[];C=[]
for i in range(6):
    s=ransac([u+[1] for u,_ in x["probes"]],[v[i] for _,v in x["probes"]],p,25);M.append(s[:6]);C.append(int(s[6]))
o=b"".join(bytes(int(z) for z in solve_mod(M,[a-c for a,c in zip(t,C)],p)) for t in x["target"]).rstrip(b"\0").decode();print(o)
if chk(o,x["answer_sha256"]):save(o)
