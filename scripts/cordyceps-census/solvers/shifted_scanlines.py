"""Shifted Scanlines"""
from lib import *
x=raw()["observations.json"];w=x["width"];o="";M=[]
for a,b,c in x["scans"]:
    q=sorted(((sum(b[j]==a[(j+s)%w] for j in range(w)),s) for s in range(w)),reverse=True)[:2];M.append(q);o+=x["alphabet"][q[0][1]-1] if 0<q[0][1]<=32 else "?"
print(M[:4],o);put(o,x["answer_sha256"])
