"""Subset Transcript"""
from lib import *
x=load()["observations.json"];W=x["weights"];B=10**6
f=lambda i:(W[i]*B+(i+1)**3)*100+1
T=(x["sum"]*B+x["check"])*100+15
def sums(r):
    s=[0]
    for i in r:s+=[v+f(i) for v in s]
    return s
b={v:i for i,v in enumerate(sums(range(17,34)))}
for i,v in enumerate(sums(range(17))):
    if T-v in b:
        a=",".join(str(k) for k in range(34) if (i|b[T-v]<<17)>>k&1);print(a)
        if chk(a,x["answer_sha256"]):save(a)
