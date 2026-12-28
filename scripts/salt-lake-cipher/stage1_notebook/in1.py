from lib import *
j=json.load(open('inner.json'));B=j['bench']
c=Counter({p:sum((a*b+c-r)%p==0 for a,b,c,r in B) for p in range(40000,70000) if isprime(p)});print(c.most_common(3),len(B));P=c.most_common(1)[0][0]
inv=lambda a:pow(a,-1,P)
def aff(T):
    b=(0,)
    for (x,y),(u,v) in itertools.combinations(T,2):
        if (x-u)%P:
            g=(y-v)*inv(x-u)%P;k=(y-g*x)%P;b=max(b,(sum((g*s+k-t)%P==0 for s,t in T),g,k))
    return b
D=j['degree'];polys=[]
def fit(R,K):
    best=(0,)
    for _ in range(60000):
        t=random.sample(R,K);X=msolve([[pow(r[0],i,P) for i in range(K)] for r in t],[[r[1]] for r in t],P)
        c=[v[0] for v in X];n=sum(ev(c,x,P)==y for x,y in R)
        if n>K+3:return n,c
    raise Exception('fit')
for s in j['streams']:
    a=aff([(r[0],r[1]) for r in s['calibration']]);b=aff([(r[2],r[3]) for r in s['calibration']]);print(a,b)
    S=[((t-a[2])*inv(a[1])%P,(u-b[2])*inv(b[1])%P,(v-b[2])*inv(b[1])%P) for t,u,v in s['samples']]
    n,su=fit([(x,y) for x,y,_ in S],D+1);G=[r for r in S if ev(su,r[0],P)==r[1]];print('sum good',n,len(S))
    n,pr=fit([(x,y) for x,_,y in G],2*D+1);print('prod good',n)
    ds=[-4*c%P for c in pr]
    for i in range(D+1):
        for k in range(D+1):ds[i+k]=(ds[i+k]+su[i]*su[k])%P
    h=[0]*(D+1);h[D]=sqrtmod(ds[2*D],P);i2=inv(2*h[D])
    for k in range(D-1,-1,-1):h[k]=(ds[D+k]-sum(h[i]*h[D+k-i] for i in range(k+1,D)))*i2%P
    v2=inv(2);f=[(u+v)*v2%P for u,v in zip(su,h)];g=[(u-v)*v2%P for u,v in zip(su,h)]
    assert pmul(f,g,P)==pr;polys.append((f,g));print(max(f+g))
pk=lambda f:struct.pack('>%dH'%len(f),*f)
for f,g in polys:print(pk(f),pk(g))
for o in itertools.permutations([pk(f) for t in polys for f in t]):
  for r in (1,2,3,4):
    b=b''.join(o[:r]);n=int.from_bytes(b[:2],'big')
    if n+6<=len(b) and zlib.crc32(b[2:2+n])==int.from_bytes(b[2+n:6+n],'big'):print('FRAME',b[2:2+n]);open('disp.bin','wb').write(b[2:2+n])
