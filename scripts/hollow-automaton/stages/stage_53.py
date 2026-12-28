from lib import *
x=load(53,1)["observations.json"];p=257
s=ransac([[pow(a,i,p) for i in range(9)] for a,_ in x["observations"]],[(b-pow(a,9,p))%p for a,b in x["observations"]],p,22)
rt=[v for v in range(p) if (sum(int(c)*pow(v,i,p) for i,c in enumerate(s))+pow(v,9,p))%p==0];a=",".join(map(str,rt));print(a)
if chk(a,x["answer_sha256"]):save(53,1,a)
x=load(53,2)["observations.json"];C={};
for g,r,f in x["records"]:
    f=f[-r:]+f[:-r] if r else f
    for i,v in enumerate(f):
        assert C.setdefault((g+i)%101,v)==v
a=",".join(str(C[i]) for i in x["indices"]);print(a)
if chk(a,x["answer_sha256"]):save(53,2,a);nxt(54)
