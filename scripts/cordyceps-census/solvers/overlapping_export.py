"""Overlapping Export"""
from lib import *
from ortools.sat.python import cp_model
x=load()["observations.json"];C={};
for g,r,f in x["records"]:
    f=f[-r:]+f[:-r] if r else f
    for i,v in enumerate(f):
        assert C.setdefault((g+i)%101,v)==v
a=",".join(str(C[i]) for i in x["indices"]);print(a)
if chk(a,x["answer_sha256"]):save(a)
