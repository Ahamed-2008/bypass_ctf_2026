"""Blackout Timetable"""
from lib import *
from ortools.sat.python import cp_model
x=load();G=x["gate-experiments.json"];W=x["network.json"]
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
print(ans);save(ans)
