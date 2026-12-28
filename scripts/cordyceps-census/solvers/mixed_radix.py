"""Mixed Radix"""
from lib import *
x=load()["observations.json"];B=x["bases"];n=len(B);c=[set(range(n)) for _ in range(n)]
def dg(v):
    o=[]
    for b in B:v,r=divmod(v,b);o.append(r)
    return o
for v,e in x["probes"]:
    d=dg(v)
    for j in range(n):c[j]&={i for i in range(n) if d[i]==e[j]}
print(c);d=[0]*n
for j in range(n):d[min(c[j])]=x["target"][j]
v=0
for b,q in zip(reversed(B),reversed(d)):v=v*b+q
if chk(str(v),x["answer_sha256"]):save(str(v))
