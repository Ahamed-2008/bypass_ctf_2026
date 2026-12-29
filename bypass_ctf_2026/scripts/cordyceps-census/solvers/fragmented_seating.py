"""Fragmented Seating"""
from lib import *
x=load()["seating.json"];N=x["names"];ix={n:i for i,n in enumerate(N)};K=[(ix[c["a"]],ix[c["b"]],c["kind"],c["value"]) for c in x["constraints"]];S=[]
print(Counter((k,str(v)) for *_,k,v in K))
def ck(p,a,b,k,v):
    d=abs(p[a]-p[b]);return {"distance":d==v,"before":p[a]<p[b],"parity":d%2==v,"gap":d>=(v or 0)}[k]
def rec(i,p,u):
    if i==10:S.append(p[:]);return
    for s in range(10):
        if not u>>s&1:
            p.append(s)
            if all(ck(p,*c) for c in K if max(c[0],c[1])==i):rec(i+1,p,u|1<<s)
            p.pop()
rec(0,[],0);print(len(S));save(",".join(N[S[0].index(s)] for s in range(10)))
