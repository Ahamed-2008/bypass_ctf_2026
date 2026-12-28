from lib import *
from sympy import isprime
x=load(42,1)["observations.json"];p=257;Q=[(u,v) for u,v in x["probes"] if u<p and v<p]
s=ransac([[u,1,-v] for u,v in Q],[u*v for u,v in Q],p,len(Q)-9);a,b,d=map(int,s)
def f(u):
    if u==p:return a
    z=(u+d)%p;return p if z==0 else (a*u+b)*pow(z,-1,p)%p
inv={f(u):u for u in range(p+1)};o="".join(chr(inv[t]) for t in x["target"]);print(o)
if chk(o,x["answer_sha256"]):save(42,1,o)
r=raw(42,2);B=r["bench.json"];M=r["mirrors.json"]
lo,hi=B["prime_interval"];c=[q for q in range(lo,hi+1) if isprime(q) and sum((a*b+c-z)%q==0 and z<q for a,b,c,z in B["register_tests"])==len(B["register_tests"])-5];print(c);p=c[0]
g,b=map(int,ransac([[u,1] for u,_ in B["tag_calibration"]],[t for _,t in B["tag_calibration"]],p,12));print(g,b)
rows=[((q["tag"]-b)*pow(g,-1,p)%p,*q["pair"]) for q in M["rows"]];dg=M["degree"]
V=lambda t,d:[pow(t,i,p) for i in range(d+1)]
S=[int(v) for v in ransac([V(t,dg) for t,_,_ in rows],[a+b for _,a,b in rows],p,len(rows)-8)]
ev=lambda f,t:sum(c*pow(t,i,p) for i,c in enumerate(f))%p
good=[r for r in rows if ev(S,r[0])==(r[1]+r[2])%p];bad=sorted(r[0] for r in rows if r not in good)
K=2*dg+1;P=[int(v) for v in solve_mod([V(t,2*dg) for t,_,_ in good[:K]],[a*b for _,a,b in good[:K]],p)]
D=[-4*c for c in P]
for i in range(dg+1):
    for j in range(dg+1):D[i+j]+=S[i]*S[j]
D=[c%p for c in D];qn=next(v for v in range(1,p) if v*v%p==D[2*dg]);q=[0]*(dg+1);q[dg]=qn
for k in range(dg-1,-1,-1):
    s=sum(q[i]*q[dg+k-i] for i in range(k+1,dg));q[k]=(D[dg+k]-s)*pow(2*qn,-1,p)%p
h=pow(2,-1,p);F=[(a+b)*h%p for a,b in zip(S,q)];G=[(a-b)*h%p for a,b in zip(S,q)]
print(len(good),len(bad),all({ev(F,t),ev(G,t)}=={a,b} for t,a,b in good));F,G=sorted([F,G])
save(42,2,f"{p},{g},{b}|"+"|".join(",".join(map(str,z)) for z in(F,G,bad)));nxt(43)
