from lib import *
from ortools.sat.python import cp_model
x=load(7,1)["foundry.json"];W,H=x["width"],x["height"];ho={tuple(h) for h in x["holes"]}
m=cp_model.CpModel();cov=defaultdict(list);V={}
for k,p in x["pieces"].items():
    sh=set()
    for f in range(8):
        q=[(a,b) if f<4 else (b,a) for a,b in p]
        q=[((-a if f&1 else a),(-b if f&2 else b)) for a,b in q]
        sh.add(tuple(sorted((a-min(c[0] for c in q),b-min(c[1] for c in q)) for a,b in q)))
    L=[]
    for q in sh:
        for dx in range(W):
            for dy in range(H):
                c=[(a+dx,b+dy) for a,b in q]
                if all(a<W and b<H and (a,b) not in ho for a,b in c) and tuple(x["anchors"][k]) in c:
                    v=m.NewBoolVar("");L.append(v);V[k,tuple(sorted(c,key=lambda z:(z[1],z[0])))]=v
                    for z in c:cov[z].append(v)
    m.AddExactlyOne(L)
for a in range(W):
    for b in range(H):
        if (a,b) not in ho:m.AddExactlyOne(cov[a,b])
s=cp_model.CpSolver();print(s.StatusName(s.Solve(m)))
so=[k for k in V if s.Value(V[k])];m.Add(sum(V[k] for k in so)<len(so));
a="|".join(f"{k}:"+",".join(f"{p}.{q}" for p,q in c) for k,c in sorted(so));print(a,s.StatusName(cp_model.CpSolver().Solve(m)));save(7,1,a)
x=load(7,2)["observations.json"];C={};
for g,r,f in x["records"]:
    f=f[-r:]+f[:-r] if r else f
    for i,v in enumerate(f):
        assert C.setdefault((g+i)%101,v)==v
a=",".join(str(C[i]) for i in x["indices"]);print(a)
if chk(a,x["answer_sha256"]):save(7,2,a);nxt(8)
