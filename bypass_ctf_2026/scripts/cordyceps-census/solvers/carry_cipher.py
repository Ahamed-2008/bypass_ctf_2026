"""Carry Cipher"""
from lib import *
x=load()["observations.json"];p=257;S=[]
for a in range(1,p):
    for b in range(1,p):
        s0=(x["probes"][0][1][0]-a*x["probes"][0][0][0]-b)%p;ok=True
        for u,v in x["probes"]:
            s=s0
            for i,j in zip(u,v):
                if (a*i+b+s)%p!=j:ok=False;break
                s=(3*s+5*i+j)%p
            if not ok:break
        if ok:S.append((a,b,s0))
print(S)
for a,b,s in S:
    o=[]
    for y in x["target"]:
        i=(y-b-s)*pow(a,-1,p)%p;o.append(i);s=(3*s+5*i+y)%p
    if max(o)<256:
        o=bytes(o).rstrip(b"\0").decode("latin1");print(o)
        if chk(o,x["answer_sha256"]):save(o);break
