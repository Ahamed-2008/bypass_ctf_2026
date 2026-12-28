from lib import *
x=load(40,1)["observations.json"];p=x["p"];mp={((v*v+17*v+9)%p,(v**3+3*v)%p):v for v in range(1,101)}
R=[(mp[a,b],c) for a,b,c in x["shares"] if (a,b) in mp];print(len(R))
s=ransac([[pow(v,i,p) for i in range(12)] for v,_ in R],[c for _,c in R],p,len(R)-9);a=",".join(map(str,s))
if chk(a,x["answer_sha256"]):save(40,1,a)
r=raw(40,2);fx=[(f["logical"],bytes.fromhex(f["packed"])) for f in r["assembler-fixtures.json"]["fixtures"]]
F=[Counter((i,l[i]^k[j]) for l,k in fx for i in range(3)).most_common(1)[0][0] for j in range(3)];print(F)
def dc(b):
    o=[]
    for z in range(0,len(b),3):
        q=[0]*3
        for j,(i,m) in enumerate(F):q[i]=b[z+j]^m
        o.append(q)
    return o
T=[(bytes.fromhex(t["before"]),dc(bytes.fromhex(t["packed_stream"])),bytes.fromhex(t["exported_after"])) for t in r["compound-traces.json"]["traces"]];R=16
pm=[Counter(i for u,_,v in T for i in range(R) if u[i]==v[j]).most_common(1)[0][0] for j in range(R)];print(pm);assert sorted(pm)==list(range(R))
src=open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)),"stage_33.py")).read();exec(src[src.index("rol=lambda"):src.index('pr=r["program')])
pr=dc(r["program.bin"]);ops=sorted({q[0] for q in pr}|{q[0] for t in T for q in t[1]});print(ops)
exec(src[src.index("def ok("):src.index("for j,v in enumerate(bytes.fromhex")])
for j,v in enumerate(bytes.fromhex(r["terminal.json"]["exported"])):s[pm[j]]=v
for o,a,b in reversed(pr):un(s,mp[o],a,b)
save(40,2,"|".join([s.hex(),",".join(str(i) for i,_ in F),",".join(str(m) for _,m in F),",".join(map(str,pm)),",".join(f"{o}:{N[mp[o]]}" for o in ops)]));nxt(41)
