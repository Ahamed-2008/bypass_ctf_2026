"""Ivory Mosaic: Missing Runs"""
from lib import *
from ortools.sat.python import cp_model
from ortools.sat.python import cp_model
x=load()["damaged-clues.json"];N=24
def solve(excl=None):
    m=cp_model.CpModel();g=[[m.NewBoolVar("") for _ in range(N)] for _ in range(N)]
    def line(c,cl):
        m.Add(sum(c)==cl["total"]);prev=None;iv=[]
        cover=[[] for _ in range(N)]
        for r in cl["runs"]:
            s=m.NewIntVar(0,N-1,"");L=m.NewIntVar(1,N,"") if r is None else r
            e=m.NewIntVar(1,N,"");m.Add(e==s+L)
            if prev is not None:m.Add(s>=prev+1)
            prev=e
            for i in range(N):
                a=m.NewBoolVar("");b=m.NewBoolVar("");c2=m.NewBoolVar("")
                m.Add(s<=i).OnlyEnforceIf(a);m.Add(s>i).OnlyEnforceIf(a.Not())
                m.Add(e>i).OnlyEnforceIf(b);m.Add(e<=i).OnlyEnforceIf(b.Not())
                m.Add(a+b==c2+1)
                cover[i].append(c2)
        for i in range(N):m.Add(sum(cover[i])==c[i])
    for i in range(N):line(g[i],x["rows"][i]);line([g[r][i] for r in range(N)],x["columns"][i])
    h=N//2
    for q,(a,b) in enumerate([(0,0),(0,h),(h,0),(h,h)]):m.Add(sum(g[a+i][b+j] for i in range(h) for j in range(h))==x["quadrants"][q])
    m.Add(sum(g[i][i] for i in range(N))==x["diagonals"][0]);m.Add(sum(g[i][N-1-i] for i in range(N))==x["diagonals"][1])
    if excl:m.Add(sum((1-g[i//N][i%N]) if ch=="1" else g[i//N][i%N] for i,ch in enumerate(excl))>=1)
    s=cp_model.CpSolver();s.parameters.num_workers=2;st=s.Solve(m)
    return "".join(str(s.Value(g[i//N][i%N])) for i in range(N*N)) if st in(2,4) else s.StatusName(st)
a=solve();print(a);print(solve(a));save(a)
