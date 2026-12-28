# Recover the prime by majority vote, the affine tag relabelling, then split two polynomials from their symmetric sum and product.
from lib import *
o,e=note(4);b=e['bench.json'];m=e['mirrors.json'];random.seed(1)
c=sorted(((sum((x*y+z-r)%p==0 for x,y,z,r in b['register_tests']),p) for p in range(65000,66001)),reverse=True)[:3];print(c);p=c[0][1]
best=(0,)
for (x,t),(y,u) in itertools.combinations(b['tag_calibration'],2):
    g=(t-u)*pow(x-y,-1,p)%p;h=(t-g*x)%p
    best=max(best,(sum((g*a+h-v)%p==0 for a,v in b['tag_calibration']),g,h))
print(best);_,g,h=best;n=m['degree']
R=[((r['tag']-h)*pow(g,-1,p)%p,sum(r['pair'])%p,r['pair'][0]*r['pair'][1]%p) for r in m['rows']]
ev=lambda c,x:sum(a*pow(x,k,p) for k,a in enumerate(c))%p
fit=lambda C,j,n:solve([[pow(r[0],k,p) for k in range(n+1)] for r in C],[r[j] for r in C],p)
while 1:
    S=fit(random.sample(R,n+1),1,n)
    if S is None: continue
    bad=[r[0] for r in R if ev(S,r[0])!=r[1]]
    if len(bad)<=m['corrupted_pairs']:break
G=[r for r in R if r[0] not in bad];P=fit(G,2,2*n);print(len(bad),P is not None)
def mul(a,b):
    r=[0]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b): r[i+j]=(r[i+j]+x*y)%p
    return r
D2=[(a-4*q)%p for a,q in zip(mul(S,S),P)]
q=[0]*(n+1);q[n]=next(i for i in range(p) if i*i%p==D2[2*n])
for k in range(n-1,-1,-1):
    s=sum(q[i]*q[n+k-i] for i in range(k+1,n))%p
    q[k]=(D2[n+k]-s)*pow(2*q[n],-1,p)%p
assert mul(q,q)==D2
i2=pow(2,-1,p);F=sorted([[(a+b)*i2%p for a,b in zip(S,q)],[(a-b)*i2%p for a,b in zip(S,q)]])
j=lambda v:','.join(map(str,v))
commit(4,f'{p},{g},{h}|{j(F[0])}|{j(F[1])}|{j(sorted(bad))}')
