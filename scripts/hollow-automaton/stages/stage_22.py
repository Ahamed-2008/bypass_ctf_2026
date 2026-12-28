from lib import *
import subprocess
x=load(22,1)["placement.json"]
i="11 "+" ".join(str(-1 if v is None else v) for M in(x["distance"],x["placement"],x["interaction"]) for r in M for v in r)
o=subprocess.run("./qap",input=i,capture_output=True,text=True).stdout.split();print(o);save(22,1,o[0])
x=load(22,2)["paired-shares.json"];p=x["modulus"];rows=[(r["x"],*r["unordered_pair"]) for r in x["rows"] if r.get("unordered_pair") and None not in r["unordered_pair"]];print(len(rows))
V=lambda t,d:[pow(t,i,p) for i in range(d+1)]
S=[int(v) for v in ransac([V(t,7) for t,_,_ in rows],[a+b for _,a,b in rows],p,len(rows)-9)]
ev=lambda f,t:sum(c*pow(t,i,p) for i,c in enumerate(f))%p
good=[r for r in rows if ev(S,r[0])==(r[1]+r[2])%p];bad=sorted(r[0] for r in rows if r not in good);print(len(good))
P=[int(v) for v in solve_mod([V(t,14) for t,_,_ in good[:15]],[a*b for _,a,b in good[:15]],p)]
print(sum(ev(P,t)==a*b%p for t,a,b in good))
D=[-4*c for c in P]
for i in range(8):
    for j in range(8):D[i+j]+=S[i]*S[j]
D=[c%p for c in D]
for q7 in range(1,p):
    if q7*q7%p==D[14]:break
q=[0]*8;q[7]=q7
for k in range(6,-1,-1):
    s=sum(q[i]*q[7+k-i] for i in range(k+1,7) if 0<=7+k-i<=7)%p
    q[k]=(D[7+k]-s)*pow(2*q7,-1,p)%p
h=pow(2,-1,p);f=[(a+b)*h%p for a,b in zip(S,q)];g=[(a-b)*h%p for a,b in zip(S,q)]
print(all({ev(f,t),ev(g,t)}=={a,b} for t,a,b in good));f,g=sorted([f,g])
save(22,2,"|".join(",".join(map(str,z)) for z in(f,g,bad)));nxt(23)
