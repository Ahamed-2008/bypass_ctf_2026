import json,hashlib,random,zlib,base64,struct,itertools,re
from collections import Counter,defaultdict
par=lambda x:bin(x).count('1')&1
sha=lambda b:hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def load(n):return json.load(open(f'r{n}.json'))['cryptograms']
def J(q,name=None,i=0):
    for ob in q['observations']:
        if name and ob['name'].endswith(name):return ob['json'] if 'json' in ob else base64.b64decode(ob['base64'])
    return q['observations'][i]['json']
def save(n,*a):
    open(f'a{n}.txt','wb').write(b'\n'.join(x if isinstance(x,bytes) else x.encode() for x in a));print('saved',n)
def gf2(rows,nv,full=True):
    """rows (mask,rhs) -> solution int or None"""
    pv={}
    for m,b in rows:
        for p,(pm,pb) in pv.items():
            if m>>p&1:m^=pm;b^=pb
        if m:
            q=m.bit_length()-1
            for p in pv:
                if pv[p][0]>>q&1:pv[p]=(pv[p][0]^m,pv[p][1]^b)
            pv[q]=(m,b)
        elif b:return None
        if len(pv)==nv and not full:break
    if len(pv)<nv:return None
    return sum(v[1]<<p for p,v in pv.items())
def noisy(rows,nv,maxe,extra=5,tries=200000):
    for _ in range(tries):
        s=gf2(random.sample(rows,min(len(rows),nv+extra)),nv,False)
        if s is None:continue
        e=sum(par(m&s)!=b for m,b in rows)
        if e<=maxe:return s,e
    raise Exception('noisy fail')
def msolve(A,B,p):
    """solve A X = B mod p, A list rows (n x m, rank m) ; B rows vectors. returns X (m x k) or None"""
    n=len(A);m=len(A[0]);M=[list(a)+list(b) for a,b in zip(A,B)];r=0
    for c in range(m):
        q=next((i for i in range(r,n) if M[i][c]%p),None)
        if q is None:return None
        M[r],M[q]=M[q],M[r];iv=pow(M[r][c],-1,p);M[r]=[v*iv%p for v in M[r]]
        for i in range(n):
            if i!=r and M[i][c]%p:
                f=M[i][c];M[i]=[(u-f*v)%p for u,v in zip(M[i],M[r])]
        r+=1
    if any(v%p for row in M[r:] for v in row):return None
    return [row[m:] for row in M[:m]]
def isprime(n):
    if n<2:return False
    for q in (2,3,5,7,11,13,17,19,23,29,31,37):
        if n%q==0:return n==q
    d=n-1;s=0
    while d%2==0:d//=2;s+=1
    for a in (2,3,5,7,11,13,17,19,23,29,31,37):
        x=pow(a,d,n)
        if x in(1,n-1):continue
        for _ in range(s-1):
            x=x*x%n
            if x==n-1:break
        else:return False
    return True
def sqrtmod(a,p):
    a%=p
    if a==0:return 0
    if pow(a,(p-1)//2,p)!=1:return None
    q=p-1;s=0
    while q%2==0:q//=2;s+=1
    z=2
    while pow(z,(p-1)//2,p)!=p-1:z+=1
    m,c,t,r=s,pow(z,q,p),pow(a,q,p),pow(a,(q+1)//2,p)
    while t!=1:
        i=0;u=t
        while u!=1:u=u*u%p;i+=1
        b=pow(c,1<<(m-i-1),p);m=i;c=b*b%p;t=t*c%p;r=r*b%p
    return r
ev=lambda f,x,p:__import__('functools').reduce(lambda a,c:(a*x+c)%p,f[::-1],0)
def twin(R,D,P,maxbad):
    while 1:
        t=random.sample(R,D+1);X=msolve([[pow(r[0],i,P) for i in range(D+1)] for r in t],[[r[1]+r[2]] for r in t],P)
        s=[v[0] for v in X];bad=[r[0] for r in R if (ev(s,r[0],P)-r[1]-r[2])%P]
        if len(bad)<=maxbad:break
    G=[r for r in R if r[0] not in bad];K=2*D+1
    pr=[v[0] for v in msolve([[pow(r[0],i,P) for i in range(K)] for r in G],[[r[1]*r[2]] for r in G],P)]
    ds=[-4*c%P for c in pr]
    for i in range(D+1):
        for j in range(D+1):ds[i+j]=(ds[i+j]+s[i]*s[j])%P
    h=[0]*(D+1);h[D]=sqrtmod(ds[2*D],P);i2=pow(2*h[D],-1,P)
    for k in range(D-1,-1,-1):h[k]=(ds[D+k]-sum(h[i]*h[D+k-i] for i in range(k+1,D)))*i2%P
    v2=pow(2,-1,P);f=[(u+v)*v2%P for u,v in zip(s,h)];g=[(u-v)*v2%P for u,v in zip(s,h)]
    assert all({ev(f,x,P),ev(g,x,P)}=={y,z} for x,y,z in G)
    return sorted([f,g])+[sorted(bad)]
