from sv2 import *
@reg('Two Half-Rounds')
def f(q):
    d=J(q);F=defaultdict(Counter);G=defaultdict(Counter)
    for x,y in d['probes']:L,R=x>>4,x&15;l,r=y>>4,y&15;F[R][L^l]+=1;G[l][R^r]+=1
    F={k:v.most_common(1)[0][0] for k,v in F.items()};G={k:v.most_common(1)[0][0] for k,v in G.items()};o=[]
    for y in d['target']:l,r=y>>4,y&15;R=r^G[l];o.append((l^F[R])<<4|R)
    return ck(d,bytes(o))
@reg('Cipher Cages')
def f(q):
    from ortools.sat.python import cp_model
    d=J(q);n=d['size'];m=cp_model.CpModel();x=[m.NewIntVar(1,n,f'x{i}') for i in range(n*n)]
    for i in range(n):m.AddAllDifferent(x[i*n:i*n+n]);m.AddAllDifferent(x[i::n])
    for c in d['cages']:m.Add(sum(x[i] for i in c['cells'])==c['sum'])
    for i,v in d['givens']:m.Add(x[i]==v)
    s=cp_model.CpSolver();s.Solve(m);return ''.join(str(s.Value(v)) for v in x)
@reg('Split Codeword')
def f(q):
    d=J(q);P=d['p'];R=d['observations'];n=9
    c,_=ransac([(x,(y-pow(x,n,P))%P) for x,y in R],n,P,5);c=c+[1];return ck(d,js([x for x in range(P) if ev(c,x,P)==0]))
@reg('Adjacent Powers')
def f(q):
    d=J(q);I={c:b for _,b,c in d['probes']};return ck(d,js([I[t] for t in d['target']]))
@reg('Orphan Recurrence')
def f(q):
    d=J(q);P=d['p'];n=9;K=Counter()
    for s in d['probes']:
        X=msolve([s[i:i+n] for i in range(len(s)-n)],[[s[i+n]] for i in range(len(s)-n)],P)
        if X:K[tuple(v[0] for v in X)]+=1
    if not K:
        S=[[(s[i:i+n],s[i+n]) for i in range(len(s)-n)] for s in d['probes']]
        for s in S:
            for _ in range(300):
                t=random.sample(s,n);X=msolve([a for a,_ in t],[[b] for _,b in t],P)
                if X:c=tuple(v[0] for v in X);K[c]=max(K[c],sum(sum(a*b for a,b in zip(r,c))%P==y for r,y in s))
    print(K.most_common(2));c=K.most_common(1)[0][0];h=d['terminal'][:];iv=pow(c[0],-1,P)
    assert all(sum(a*b for a,b in zip(c,h[i:i+n]))%P==h[i+n] for i in range(len(h)-n))
    while len(h)<120:h.insert(0,(h[n-1]-sum(c[i]*h[i-1] for i in range(1,n)))*iv%P)
    return ck(d,js(h[:n]))
@reg('Residue Mirror')
def f(q):
    d=J(q);C=[]
    for p,s,r,a,b,u,c in d['rows']:
        v=[x for x in range(p) if (x*x-s*x+r)%p==0 and (a*x*x+b*x-u)%p==0 and (x**3+3*x+5-c)%p==0];C.append((p,v))
    print([len(v) for _,v in C]);C=[(p,v) for p,v in C if v];M=1
    for p,_ in C:M*=p
    for t in itertools.product(*[[x*(M//p)*pow(M//p,-1,p) for x in v] for p,v in C]):
        x=sum(t)%M
        if x<2**105 and sha(str(x))==d['answer_sha256']:return str(x)
@reg('Serial Operators')
def f(q):
    d=J(q);P=d['p'];G=defaultdict(list);A={}
    for l,x,y in d['probes']:G[l].append((x,y))
    for l,T in G.items():
        b=(0,)
        for (x,y),(u,v) in itertools.combinations(T,2):
            if (x-u)%P:g=(y-v)*pow(x-u,-1,P)%P;k=(y-g*x)%P;b=max(b,(sum((g*s+k-t)%P==0 for s,t in T),g,k))
        A[l]=b[1:]
    v=d['terminal']
    for l in d['program'][::-1]:v=(v-A[l][1])*pow(A[l][0],-1,P)%P
    return ck(d,str(v))
@reg('Sparse Quadratic Instrument')
def f(q):
    d=J(q);P=d['p'];R=[]
    for x,y in d['probes']:R.append(([1]+x+[a*b%P for a,b in itertools.combinations(x,2)],y))
    A=np.array([r for r,_ in R]);Y=np.array([y for _,y in R]);n=A.shape[1]
    while 1:
        t=random.sample(range(len(R)),n);M=np.c_[A[t],Y[t]].copy()
        for c in range(n):
            z=np.nonzero(M[c:,c])[0]
            if len(z)==0:break
            k=c+z[0];M[[c,k]]=M[[k,c]];M[c]=M[c]*pow(int(M[c,c]),-1,P)%P;h=M[:,c].copy();h[c]=0;M=(M-np.outer(h,M[c]))%P
        else:
            if ((A@M[:,n]-Y)%P!=0).sum()<=18:return ck(d,js(M[:,n].tolist()))
@reg('Numbered Shares')
def f(q):
    d=J(q);P=d['p'];L={((x*x+17*x+9)%P,(x**3+3*x)%P):x for x in range(1,101)}
    return ck(d,js(ransac([(L[a,b],y) for a,b,y in d['shares']],12,P,9)[0]))
def solve2(A,B,M):
    n=len(A);R=[a[:]+b[:] for a,b in zip(A,B)]
    for c in range(n):
        k=next((i for i in range(c,n) if R[i][c]&1),None)
        if k is None:return
        R[c],R[k]=R[k],R[c];iv=pow(R[c][c],-1,M);R[c]=[v*iv%M for v in R[c]]
        for i in range(n):
            if i!=c and R[i][c]:h=R[i][c];R[i]=[(a-h*b)%M for a,b in zip(R[i],R[c])]
    return [r[n:] for r in R]
@reg('Composite-Ring Cipher')
def f(q):
    d=J(q);M=d['modulus'];S=d['probes'];w=6;R=[]
    for k in range(w):
        while 1:
            t=random.sample(S,w+1);X=solve2([a+[1] for a,_ in t],[[b[k]] for _,b in t],M)
            if X:
                c=[v[0] for v in X]
                if sum((sum(p*z for p,z in zip(a+[1],c))-b[k])%M!=0 for a,b in S)<=4:R.append(c);break
    o=b''
    for y in d['target']:
        for v in solve2([r[:w] for r in R],[[(b-r[w])%M] for b,r in zip(y,R)],M):o+=v[0].to_bytes(2,'big')
    return ck(d,o.rstrip(b'\0'))
@reg('Trellis Echo')
def f(q):
    c=FILE(q,'capture.json');d=FILE(q,'experiments.json');K=d['memory'];n=d['output_channels'];W=1<<K;xs=[];out=[[] for _ in range(n)]
    for t in d['training']:
        h=0
        for i,b in enumerate(t['input']):
            x=(h<<1)|int(b);h=x&(W-1);xs.append(x)
            for k in range(n):out[k].append(int(t['output'][i*n+k]))
    mp=[max((sum(par(x&m)^p==o for x,o in zip(xs,out[k])),m,p) for m in range(1,2*W) for p in(0,1)) for k in range(n)];print(mp,len(xs))
    e=[tuple(par(x&m)^p for _,m,p in mp) for x in range(2*W)];E=c['encoded'];N=len(E)//n;pay=c['payload_bytes']*8;st={0:0};bk=[]
    for i in range(N):
        r=[int(z) for z in E[i*n:i*n+n]];ns={};b_={}
        for h,co in st.items():
            for b in((0,1) if i<pay else (0,)):
                x=(h<<1)|b;k=co+sum(u!=v for u,v in zip(e[x],r));g=x&(W-1)
                if g not in ns or k<ns[g]:ns[g]=k;b_[g]=(h,b)
        st=ns;bk.append(b_)
    h=0;o=[]
    for b_ in bk[::-1]:h,b=b_[h];o.append(b)
    s=''.join(map(str,o[::-1]))[:pay];B=int(s,2).to_bytes(pay//8,'big');print(st[0]);assert zlib.crc32(B[:-4])==int.from_bytes(B[-4:],'big')
    return B[:-4].decode()+'|'+js([m[1] for m in mp])+'|'+''.join(str(m[2]) for m in mp)
@reg('Integer Lifts')
def f(q):
    d=J(q);v=[int(x) for x in d['terminal']]
    for i,j,c in d['operations'][::-1]:v[i]-=c*v[j]**2
    return ck(d,js(v))
