"""Congruence Matrix"""
from lib import *
from sympy.ntheory.modular import crt
x=load()["observations.json"];O=[]
for t in x["tables"]:
    p=t["p"];A=np.array([r[:5] for r in t["rows"]]);b=np.array([r[5] for r in t["rows"]]);S=set()
    for c in itertools.combinations(range(len(A)),5):
        if len(S)and c[0]>3:break
        s=solve_mod(A[list(c)],b[list(c)],p)
        if s is not None and (A@s%p==b).sum()==len(A)-3:S.add(tuple(map(int,s)))
    O.append(sorted(S))
print([len(o) for o in O]);ps=[t["p"] for t in x["tables"]]
for t in itertools.product(*O):
    a=",".join(str(int(crt(ps,[q[k] for q in t])[0])) for k in range(5))
    if chk(a,x["answer_sha256"]):print(a);save(a);break
