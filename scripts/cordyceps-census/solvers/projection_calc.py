"""Projection Calc"""
from lib import *
from ortools.sat.python import cp_model
x=load()["projection.json"];m=cp_model.CpModel();v=[m.NewIntVar(0,3,"") for _ in range(36)]
for i in range(6):
    m.Add(sum(v[6*i:6*i+6])==x["row_totals"][i]);m.Add(sum(v[i::6])==x["column_totals"][i])
F={}
for q in x["measurements"]:
    f=F[q["id"]]=m.NewBoolVar("");e=sum(a*b for a,b in zip(q["mask"],v));m.Add(e==q["reading"]).OnlyEnforceIf(f.Not());m.Add(e!=q["reading"]).OnlyEnforceIf(f)
m.Add(sum(F.values())==x["faults"])
s=cp_model.CpSolver();print(s.StatusName(s.Solve(m)));V=[s.Value(z) for z in v]
a="".join(map(str,V))+"|"+",".join(sorted(k for k in F if s.Value(F[k])));print(a)
save(a)
