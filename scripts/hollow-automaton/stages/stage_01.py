from archive import *
from ortools.sat.python import cp_model
x=load(1,1)["damaged-clues.json"];N=24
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
a=solve();print(a);print(solve(a));save(1,1,a)
x=load(1,2);G=x["gate-experiments.json"];W=x["network.json"]
Sch={}
lo,hi=G["period_range"]
for g in G["gates"]:
    c=[(p,a,s) for p in range(lo,hi+1) for a in range(p) for s in range(1,p) if sum(((t-a)%p<s)!=bool(v) for t,v in g["observations"])==g["faults"]]
    print(g["gate"],c);Sch[g["gate"]]=c[0]
print({k:v for k,v in W.items() if k not in("nodes","edges")})
nodes=W["nodes"];cp=W["checkpoints"];E={}
print("forward",all(e[1]<e[2] for e in W["edges"]))
for e in W["edges"]:E.setdefault(e[1],[]).append(e)
best=None
# DP state -> best (toll, nodes, voucher)
cur={ (nodes[0],0,0,0,0,None,0,0):(0,(nodes[0],),"") } # node,t,en,risk,mask,last,vis,vstate(0 none,1 has,2 used)
fin=[]
for nd in nodes:
    layer={k:v for k,v in cur.items() if k[0]==nd}
    for k in layer:del cur[k]
    # pareto prune skipped
    for (n,t,en,rk,mask,last,vis,vs),(c,path,vid) in layer.items():
        if n==nodes[-1]:
            if vis==3 and mask==15 and vs==2:fin.append((c,t,path,vid))
            continue
        for e in E.get(n,[]):
            p,a,s=Sch[e[8]];d=t
            while (d-a)%p>=s:d+=1
            ar=d+e[4];e2=en+e[5];r2=rk+e[6]
            if ar>W["deadline"] or e2>W["energy"] or r2>W["risk"]:continue
            ch=W["change_fee"] if last is not None and last!=e[7] else 0
            v2=vis|(1 if e[2]==cp[0] else 0)|(2 if e[2]==cp[1] else 0)
            opts=[(e[3],vs,vid)]
            if vs==1 and e[7]==W["permit_color"]:opts.append((max(0,e[3]-W["permit_discount"]),2,e[0]))
            for tl_,vv,vd in opts:
                if e[2]==cp[0] and vv==0:vv=1
                k=(e[2],ar,e2,r2,mask|1<<e[7],e[7],v2,vv);val=(c+tl_+ch,path+(e[2],),vd)
                if k not in cur or val<cur[k]:cur[k]=val
fin.sort();print(len(fin),fin[:3])
c,t,path,vid=fin[0]
ans=";".join(f"{g}:{p},{a},{s}" for g,(p,a,s) in sorted(Sch.items()))+"|"+">".join(path)+f"|{vid}|{c}|{t}"
print(ans);save(1,2,ans);nxt(2)
