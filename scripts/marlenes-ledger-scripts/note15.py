# Affine map over GF(2^8) (AES polynomial) with one false cell per probe: RANSAC per output, then invert.
from lib import *
import hashlib
o,e=note(15);d=e['observations.json'];random.seed(2)
E=[1]
for _ in range(254):
    v=E[-1];v=v^(v<<1);v^=0x11b if v>255 else 0;E.append(v)
Lg={v:i for i,v in enumerate(E)}
mu=lambda a,b:E[(Lg[a]+Lg[b])%255] if a and b else 0
inv=lambda a:E[-Lg[a]%255]
def gs(A,b):
    M=[r[:]+[y] for r,y in zip(A,b)];n=len(A)
    for j in range(n):
        k=next((i for i in range(j,n) if M[i][j]),None)
        if k is None:return None
        M[j],M[k]=M[k],M[j];q=inv(M[j][j]);M[j]=[mu(q,x) for x in M[j]]
        for i in range(n):
            if i!=j and M[i][j]:f=M[i][j];M[i]=[x^mu(f,y) for x,y in zip(M[i],M[j])]
    return [r[n] for r in M]
def dot(a,b):
    r=0
    for x,y in zip(a,b):r^=mu(x,y)
    return r
W=[];tot=0
for k in range(7):
    while 1:
        C=random.sample(d['probes'],8);w=gs([x+[1] for x,_ in C],[y[k] for _,y in C])
        if w is None: continue
        n=sum(dot(w,x+[1])!=y[k] for x,y in d['probes'])
        if n<=11:break
    W.append(w);tot+=n
print(tot);out=[]
for t in d['target']: out+=gs([w[:7] for w in W],[v^w[7] for v,w in zip(t,W)])
s=bytes(out);a=s.rstrip(b'\0').decode();print(s,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);commit(15,a)
