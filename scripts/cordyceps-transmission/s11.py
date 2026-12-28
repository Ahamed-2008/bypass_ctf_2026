import sys;sys.path.insert(0,'.')
from lib import *
q=load(11);d=J(q[0]);P=257;A=None;inv=lambda a:pow(a,-1,P)
for a in range(1,257):
    x,y=d['probes'][0];c0=(y[0]-a*x[0])%P
    b=(3*c0+a*x[1]+5*x[0]+y[0]-y[1])*inv(2)%P;S0=(c0-b)%P
    def enc(xs):
        S=S0;o=[]
        for v in xs:w=(a*v+b+S)%P;S=(3*S+5*v+w)%P;o.append(w)
        return o
    if all(enc(x)==y for x,y in d['probes']):
        S=S0;m=[]
        for w in d['target']:v=(w-b-S)*inv(a)%P;S=(3*S+5*v+w)%P;m.append(v)
        A=bytes(m);print(a,b,A,sha(A)==d['answer_sha256'])
d=J(q[1]);mr=J(q[1],'mirrors.json');lo,hi=d['prime_interval']
P=max((p for p in range(lo,hi+1) if isprime(p)),key=lambda p:sum((a*b+c-r)%p==0 for a,b,c,r in d['register_tests']))
print(P,sum((a*b+c-r)%P==0 for a,b,c,r in d['register_tests']))
T=d['tag_calibration'];best=(0,)
for (x,y),(u,v) in itertools.combinations(T,2):
    g=(y-v)*pow(x-u,-1,P)%P;b=(y-g*x)%P;best=max(best,(sum((g*s+b-t)%P==0 for s,t in T),g,b))
_,g,b=best;print(best);D=mr['degree']
R=[((r['tag']-b)*pow(g,-1,P)%P,*r['pair']) for r in mr['rows']]
while 1:
    t=random.sample(R,D+1);X=msolve([[pow(r[0],i,P) for i in range(D+1)] for r in t],[[r[1]+r[2]] for r in t],P)
    s=[v[0] for v in X];bad=[r[0] for r in R if (ev(s,r[0],P)-r[1]-r[2])%P]
    if len(bad)<=mr['corrupted_pairs']:break
G=[r for r in R if r[0] not in bad];K=2*D+1
pr=[v[0] for v in msolve([[pow(r[0],i,P) for i in range(K)] for r in G],[[r[1]*r[2]] for r in G],P)]
ds=[-4*c%P for c in pr]
for i in range(D+1):
    for j in range(D+1):ds[i+j]=(ds[i+j]+s[i]*s[j])%P
h=[0]*(D+1);h[D]=sqrtmod(ds[2*D],P);i2=pow(2*h[D],-1,P)
for k in range(D-1,-1,-1):
    h[k]=(ds[D+k]-sum(h[i]*h[D+k-i] for i in range(k+1,D)))*i2%P
f=[(u+v)*pow(2,-1,P)%P for u,v in zip(s,h)];gg=[(u-v)*pow(2,-1,P)%P for u,v in zip(s,h)]
assert all({ev(f,x,P),ev(gg,x,P)}=={y,z} for x,y,z in G)
j=lambda l:','.join(map(str,l));f,gg=sorted([f,gg])
B=f"{P},{g},{b}|{j(f)}|{j(gg)}|{j(sorted(bad))}";print(B);save(11,A,B)
