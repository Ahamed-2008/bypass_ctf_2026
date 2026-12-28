"""Cipher Cages"""
from lib import *
from ortools.sat.python import cp_model
from ortools.sat.python import cp_model
x=load()["cages.json"];m=cp_model.CpModel();v=[m.NewIntVar(1,8,"") for _ in range(64)]
for i in range(8):m.AddAllDifferent(v[8*i:8*i+8]);m.AddAllDifferent(v[i::8])
for c in x["cages"]:m.Add(sum(v[i] for i in c["cells"])==c["sum"])
for i,d in x["givens"]:m.Add(v[i]==d)
class C(cp_model.CpSolverSolutionCallback):
    S=[]
    def on_solution_callback(s):s.S.append("".join(str(s.Value(z)) for z in v))
s=cp_model.CpSolver();s.parameters.enumerate_all_solutions=True;c=C();s.Solve(m,c);print(c.S);assert len(c.S)==1;save(c.S[0])
