"""Trajectory Forge"""
from lib import *
from sympy.ntheory.modular import crt
x=load()["tracks.json"];x0,y0=x["anchored_position"];F=[(f["tick"],{tuple(p) for p in f["points"]}) for f in x["frames"]];S=[]
vr=range(x["velocity_bounds"][0],x["velocity_bounds"][1]+1);ar=range(x["acceleration_bounds"][0],x["acceleration_bounds"][1]+1)
for vx,vy,ax,ay in itertools.product(vr,vr,ar,ar):
    P=[]
    for t,s in F:
        q=(x0+vx*t+ax*t*(t-1)//2,y0+vy*t+ay*t*(t-1)//2)
        if q not in s:break
        P.append(q)
    else:S.append((vx,vy,ax,ay,P))
print(len(S),S);v=S[0];assert len(S)==1
save(",".join(map(str,(x0,y0)+v[:4]))+"|"+";".join(f"{a},{b}" for a,b in v[4]))
