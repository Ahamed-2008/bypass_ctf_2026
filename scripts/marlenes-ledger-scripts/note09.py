# Subset with 15 of 34 bits matching a weighted sum and a cube-index sum: meet in the middle, 2^17 per half.
from lib import *
import hashlib
o,e=note(9);d=e['observations.json'];w=d['weights']
def half(idx):
    L=[(0,0,0,())]
    for i in idx: L+=[(a+w[i],b+(i+1)**3,c+1,s+(i,)) for a,b,c,s in L]
    return L
H={}
for a,b,c,s in half(range(17)):H.setdefault((a,b,c),[]).append(s)
for a,b,c,s in half(range(17,34)):
    for q in H.get((d['sum']-a,d['check']-b,15-c),[]):
        x=','.join(map(str,q+s));print(x,hashlib.sha256(x.encode()).hexdigest()==d['answer_sha256']);commit(9,x)
