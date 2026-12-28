"""Mosaic of Salt: Damaged Tesserae"""
from lib import *
from ortools.sat.python import cp_model
r=raw();card=r["mural-card.json"];T={}
for k,b in r.items():
    if k.endswith(".ppm"):
        h=b.split(b"\n",3) if b[3:8]==b"24 24" else None
        px=np.frombuffer(b[-24*24*3:],dtype=np.uint8).reshape(24,24,3).astype(int);T[k[6:-4]]=px
ids=sorted(T)
def edges(p):return [p[0,1:23],p[1:23,23],p[23,1:23][::-1],p[1:23,0][::-1]]
E={}
for t in ids:
    for k in range(4):E[t,k]=edges(np.rot90(T[t],-k))
dark={s:[e.max()<=6 for e in E[s]] for s in E}
th=card["threshold"];S=list(E);N=7
def fit(a,b):return np.abs(a-b[::-1]).sum()<=th
R={a:{b for b in S if b[0]!=a[0] and not dark[a][1] and not dark[b][3] and fit(E[a][1],E[b][3])} for a in S}
Dn={a:{b for b in S if b[0]!=a[0] and not dark[a][2] and not dark[b][0] and fit(E[a][2],E[b][0])} for a in S}
print("avg",np.mean([len(q) for q in R.values()]))
okd=lambda s,i,j:dark[s]==[i==0,j==6,i==6,j==0]
sol=[];g=[]
def rec():
    p=len(g)
    if p==49:sol.append(list(g));return
    i,j=divmod(p,7)
    c=set(s for s in S if okd(s,i,j)) 
    if p==0:c={s for s in c if s[0]==card["anchor"]}
    if j:c&=R[g[-1]]
    if i:c&=Dn[g[p-7]]
    u={q[0] for q in g}
    for s in sorted(c):
        if s[0] not in u:g.append(s);rec();g.pop()
rec();print(len(sol));a=",".join(f"{t}:{k}" for t,k in sol[0]);save(a)
