"""Twofold Inventory"""
from lib import *
from fractions import Fraction
x=load()["inventory.json"];I=x["items"]
B=10**13;val=lambda i:i["mass"]+B*(i["flux"]+B*(100**i["class"]))
T=x["total_mass"]+B*(x["total_flux"]+B*sum(c*100**k for k,c in enumerate(x["class_counts"])))
def sums(l):
    s=[0]
    for i in l:s+=[v+val(i) for v in s]
    return s
a=sums(I[:18]);b={v:i for i,v in enumerate(sums(I[18:]))};S=[]
for i,v in enumerate(a):
    if T-v in b:S.append(",".join(sorted([I[k]["id"] for k in range(18) if i>>k&1]+[I[18+k]["id"] for k in range(18) if b[T-v]>>k&1])))
print(S);assert len(S)==1;save(S[0])
