import json,itertools,hashlib,random
o=json.load(open('r1.json'))['cryptograms']
d=o[0]['observations'][0]['json'];P=257;pr=d['probes']
inv=lambda a:pow(a,-1,P)
def solve3(pts):
    # a x + b - y c x - y d=0 ; y=inf: c x+d=0
    M=[]
    for x,y in pts:
        M.append([x,1,-y*x%P,-y%P] if y<257 else [0,0,x,1])
    r=0;pv=[]
    for c in range(4):
        p=next((i for i in range(r,3) if M[i][c]%P),None)
        if p is None:continue
        M[r],M[p]=M[p],M[r];iv=inv(M[r][c]);M[r]=[v*iv%P for v in M[r]]
        for i in range(3):
            if i!=r:M[i]=[(a-M[i][c]*b)%P for a,b in zip(M[i],M[r])]
        pv.append(c);r+=1
        if r==3:break
    if r<3:return None
    f=[c for c in range(4) if c not in pv][0];s=[0]*4;s[f]=1
    for i,c in enumerate(pv):s[c]=-M[i][f]%P
    return s
def ap(s,x):
    a,b,c,e=s
    if x==257:return a*inv(c)%P if c else 257
    q=(c*x+e)%P;return (a*x+b)*inv(q)%P if q else 257
best=None
for _ in range(3000):
    s=solve3(random.sample(pr,3))
    if not s or (s[0]*s[3]-s[1]*s[2])%P==0:continue
    n=sum(ap(s,x)==y for x,y in pr)
    if not best or n>best[0]:best=(n,s)
a,b,c,e=best[1];I=(e,-b%P,-c%P,a)
print(best,len(pr))
for m in (I,best[1]):
    t=[ap(m,x) for x in d['target']];
    if max(t)<256:
        t=bytes(t);print(t,hashlib.sha256(t).hexdigest()==d['answer_sha256'])
        if hashlib.sha256(t).hexdigest()==d['answer_sha256']:A1=t.decode()
d=o[1]['observations'][0]['json'];R=d['rows'];n=d['features'];print(len(R),d['corrupt_rows'])
import numpy as np
X=np.array([r['features'] for r in R]);y=np.array([r['output'] for r in R]);rng=np.random.default_rng(1);sol=set()
for i,k in itertools.combinations(range(n),2):
    M=np.c_[np.ones(len(R),int),X,X[:,i]*X[:,k]]
    for _ in range(40):
        S=np.array([rng.permutation(len(R))[:8] for _ in range(4000)])
        A=M[S].astype(float);ok=abs(np.linalg.det(A))>.5
        w=np.linalg.solve(A[ok],y[S][ok][...,None])[...,0]
        q=np.rint(w).astype(int);g=(abs(w-q).max(1)<1e-4)&(abs(q).max(1)<=d['bound'])
        for v in q[g]:
            bad=np.nonzero(M@v!=y)[0]
            if len(bad)==d['corrupt_rows']:sol.add((i,k,tuple(map(int,v)),tuple(R[b]['id'] for b in bad)))
        if any(s[:2]==(i,k) for s in sol):break
print(sol);i,k,v,b=sol.pop()
open('a1.txt','w').write(A1+'\n'+f"{i},{k}|{','.join(map(str,v))}|{','.join(sorted(b))}")
