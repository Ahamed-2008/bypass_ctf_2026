"""Hidden Dendrite"""
from lib import *
from sympy.ntheory.modular import crt
from sympy.ntheory.modular import crt
x=load()["echo-ranges.json"];d=defaultdict(list)
for a,b,h in x["replicates"]:d[min(a,b),max(a,b)].append(h)
D={}
for k,v in d.items():
    c=Counter(v).most_common(2);assert len(v)==7 and c[0][1]>=5,(k,v);D[k]=c[0][0]
cl={l:frozenset([l]) for l in x["leaves"]};out=[]
for h in sorted(set(D.values())):
    S=set()
    for (a,b),v in D.items():
        if v==h:S|={cl[a],cl[b]}
    assert len(S)==2;A,B=S
    assert all(D[min(a,b),max(a,b)]==h for a in A for b in B)
    U=A|B;out.append(f"{h}:"+",".join(sorted(U)))
    for l in U:cl[l]=U
print(len(out));save(";".join(out))
