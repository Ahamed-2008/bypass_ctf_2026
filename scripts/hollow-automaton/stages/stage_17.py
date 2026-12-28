from lib import *
x=load(17,1)["observations.json"];p=x["p"];X=np.arange(p,dtype=np.int64);v=np.zeros(p,dtype=np.int64)
for c in reversed(x["coefficients"]):v=(v*X+c)%p
r=np.nonzero(v==0)[0];a=",".join(map(str,r));print(a)
if chk(a,x["answer_sha256"]):save(17,1,a)
x=load(17,2)["recurrence.json"];p=x["modulus"];n=x["order"]
A=[t[:n][::-1] for t in x["traces"]];b=[t[n] for t in x["traces"]]
s=[int(z) for z in ransac(A,b,p,45)];nb=Counter()
for t in x["traces"]:
    q=t[:n]
    for i in range(7):q.append(sum(c*w for c,w in zip(s,q[::-1]))%p)
    nb[sum(u!=w for u,w in zip(q,t))]+=1
print(nb);q=x["terminal_seed"][:]
for i in range(x["forecast_count"]):q.append(sum(c*w for c,w in zip(s,q[::-1]))%p)
save(17,2,",".join(map(str,s))+"|"+",".join(map(str,q[n:])));nxt(18)
