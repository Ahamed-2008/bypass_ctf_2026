from lib import *
from ortools.sat.python import cp_model
x=load(36,1)["cages.json"];m=cp_model.CpModel();v=[m.NewIntVar(1,8,"") for _ in range(64)]
for i in range(8):m.AddAllDifferent(v[8*i:8*i+8]);m.AddAllDifferent(v[i::8])
for c in x["cages"]:m.Add(sum(v[i] for i in c["cells"])==c["sum"])
for i,d in x["givens"]:m.Add(v[i]==d)
class C(cp_model.CpSolverSolutionCallback):
    S=[]
    def on_solution_callback(s):s.S.append("".join(str(s.Value(z)) for z in v))
s=cp_model.CpSolver();s.parameters.enumerate_all_solutions=True;c=C();s.Solve(m,c);print(c.S);assert len(c.S)==1;save(36,1,c.S[0])
x=load(36,2)["spectrum-graph.json"];K=x["costs"];n=len(K);A=[[] for _ in K]
for a,b in x["edges"]:A[max(a,b)].append(min(a,b))
mn=[0]*(n+1)
for i in range(n-1,-1,-1):mn[i]=mn[i+1]+min(K[i])
best=(10**9,);a=[0]*n;cnt=0
def r(i,c):
    global best
    if c+mn[i]>best[0]:return
    if i==n:best=min(best,(c,tuple(a)));return
    for k in range(4):
        if all(a[j]!=k for j in A[i]):a[i]=k;r(i+1,c+K[i][k])
r(0,0);print(best);save(36,2,f"{best[0]}|"+"".join(map(str,best[1])));nxt(37)
