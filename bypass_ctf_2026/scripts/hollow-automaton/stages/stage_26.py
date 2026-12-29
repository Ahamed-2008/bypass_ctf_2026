from lib import *
from sympy.ntheory.modular import crt
x=load(26,1)["observations.json"];p=257;M=[];C=[]
for i in range(6):
    s=ransac([u+[1] for u,_ in x["probes"]],[v[i] for _,v in x["probes"]],p,25);M.append(s[:6]);C.append(int(s[6]))
o=b"".join(bytes(int(z) for z in solve_mod(M,[a-c for a,c in zip(t,C)],p)) for t in x["target"]).rstrip(b"\0").decode();print(o)
if chk(o,x["answer_sha256"]):save(26,1,o)
x=load(26,2)["observations.json"];O=[]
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
    if chk(a,x["answer_sha256"]):print(a);save(26,2,a);nxt(27);break
