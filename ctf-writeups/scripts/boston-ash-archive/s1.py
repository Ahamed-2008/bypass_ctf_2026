import sqlite3,json,collections,zlib,hashlib,itertools,sys
c=sqlite3.connect('file:a.db?mode=ro&immutable=1',uri=True)
M=65521
ap=c.execute('select * from address_probe').fetchall()
best=(0,)
for (l1,t1),(l2,t2) in itertools.combinations(ap,2):
    if (l1-l2)%M==0: continue
    a=(t1-t2)*pow(l1-l2,-1,M)%M; b=(t1-a*l1)%M
    s=sum((a*l+b)%M==t for l,t in ap); best=max(best,(s,a,b))
print('addr',best); _,a,b=best
def mul(x,y):
    r=0
    while y:
        if y&1: r^=x
        x=(x<<1)^(0x11b if x&128 else 0); y>>=1
    return r
T=[[mul(x,y) for y in range(256)] for x in range(256)]
inv=[0]*256
for x in range(1,256):
    for y in range(1,256):
        if T[x][y]==1: inv[x]=y
fp=collections.defaultdict(dict)
for s,p,v in c.execute('select * from field_probe'): fp[s][p]=v
X={}
for s in fp:
    sc=[]
    for x in range(1,256):
        v=1;n=0
        for p in range(8): n+=fp[s].get(p)==v; v=T[v][x]
        sc.append((n,x))
    sc.sort(reverse=True); X[s]=sc[0][1]; print('st',s,sc[:2])
assert len(set(X.values()))==12
bp=c.execute('select * from bus_probe').fetchall(); perm=[];mask=[]
for i in range(8):
    sc=sorted(((collections.Counter(P[i]^L[j]^i for L,P in bp).most_common(1)[0][::-1]+(j,)) for j in range(8)),reverse=True)
    print('bus',i,sc[:2]); perm.append(sc[0][2]); mask.append(sc[0][1])
def dec(body,tag,st):
    o=bytearray(128)
    for w in range(0,128,8):
        for i in range(8): o[w+perm[i]]=body[w+i]^mask[i]^((tag*17+st*11+w+i)&255)
    return bytes(o)
H=dict(c.execute('select * from stripe_hash').fetchall())
S=collections.defaultdict(lambda:collections.defaultdict(set)); bad=0
for t,s,cp,body,ck in c.execute('select * from sectors'):
    if zlib.crc32(body)!=ck: bad+=1; continue
    S[t][s].add(dec(body,t,s))
def invmat(xs):
    n=8;A=[]
    for r,x in enumerate(xs):
        v=1;row=[]
        for _ in range(n): row.append(v); v=T[v][x]
        A.append(row+[int(r==k) for k in range(n)])
    for i in range(n):
        p=next(r for r in range(i,n) if A[r][i]); A[i],A[p]=A[p],A[i]
        q=inv[A[i][i]]; A[i]=[T[q][v] for v in A[i]]
        for r in range(n):
            if r!=i and A[r][i]:
                f=A[r][i]; A[r]=[u^T[f][v] for u,v in zip(A[r],A[i])]
    return [r[n:] for r in A]
tr=[[bytes(T[k])][0] for k in range(256)]
cache={}
def solve(sts,vals):
    if sts not in cache: cache[sts]=invmat([X[s] for s in sts])
    out=[]
    for row in cache[sts]:
        z=0
        for k,v in zip(row,vals): z^=int.from_bytes(v.translate(tr[k]),'big')
        out.append(z.to_bytes(128,'big'))
    return b''.join(out)
res={};fail=[]
ia=pow(a,-1,M)
for t in H:
    lg=(t-b)*ia%M; ok=None;n=0
    for sts in itertools.combinations(sorted(S[t]),8):
        for vals in itertools.product(*(S[t][s] for s in sts)):
            n+=1; d=solve(sts,vals)
            if hashlib.sha256(d).digest()==H[t]: ok=d;break
            if n>6000: break
        if ok or n>6000: break
    if ok: res[lg]=ok
    else: fail.append((lg,t,{s:len(v) for s,v in S[t].items()},n))
print('crc bad',bad,'ok',len(res),'fail',fail[:5],len(fail),'range',min(res),max(res))
j=json.loads(c.execute('select value from volume').fetchone()[0])
z=b''.join(res[k] for k in sorted(res))[:j['compressed_bytes']]
o=zlib.decompress(z); print(len(o),hashlib.sha256(o).hexdigest()==j['inner_sha256']); open('b.db','wb').write(o)