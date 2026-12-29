from sv import *
js=lambda l:','.join(map(str,l))
@reg('Field of Mirrors')
def f(q):
    d=FILE(q,'bench.json');mr=FILE(q,'mirrors.json');lo,hi=d['prime_interval']
    P=max((p for p in range(lo,hi+1) if isprime(p)),key=lambda p:sum((a*b+c-r)%p==0 for a,b,c,r in d['register_tests']));T=d['tag_calibration'];best=(0,)
    for (x,y),(u,v) in itertools.combinations(T,2):
        g=(y-v)*pow(x-u,-1,P)%P;b=(y-g*x)%P;best=max(best,(sum((g*s+b-t)%P==0 for s,t in T),g,b))
    _,g,b=best;f1,f2,bad=twin([((r['tag']-b)*pow(g,-1,P)%P,*r['pair']) for r in mr['rows']],mr['degree'],P,mr['corrupted_pairs'])
    return f"{P},{g},{b}|{js(f1)}|{js(f2)}|{js(bad)}"
@reg('Parity Cathedral: Twin Choirs')
def f(q):
    d=J(q);return '|'.join(js(l) for l in twin([(r['x'],*r['unordered_pair']) for r in d['rows'] if r['unordered_pair']],d['degree_each'],d['modulus'],d['bad_pairs']))
@reg('Broken Telegraph: Lost Codebook')
def f(q):
    d=J(q);t=d['transmitted_bits'];n=len(t);L=d['lanes'];pos=[i for l in range(L) for i in range(l,n,L)];miss=sorted(k for k,v in d['partial_lengths'].items() if v is None)
    W=[[(s,l) for l in d['burst_lengths'] for s in range(a,b-l+1)] for a,b in d['burst_windows']]
    for pm in set(itertools.permutations(d['erased_length_multiset'])):
        ln={**d['partial_lengths'],**dict(zip(miss,pm))};S=sorted((l,c) for c,l in ln.items());D={};c=0;pl=S[0][0]
        for i,(l,ch) in enumerate(S):
            if i:c=(c+1)<<(l-pl)
            D[format(c,'0%db'%l)]=ch;pl=l
        mx=max(ln.values())
        for bs in itertools.product(*W):
            u=list(t)
            for s,l in bs:
                for i in range(s,s+l):u[i]='10'[int(u[i])]
            r=['']*n
            for k,i in enumerate(pos):r[i]=u[k]
            o=[];w=''
            for x in r:
                w+=x
                if w in D:o.append(D[w]);w=''
                elif len(w)>mx:break
            if not w and len(o)==d['plaintext_length'] and zlib.crc32(''.join(o).encode())==d['crc32']:
                return ''.join(o)+'|'+','.join(f'{s}:{l}' for s,l in bs)+'|'+','.join(f"{k}:{ln[k]}" for k in miss)
@reg('Extension Field Bus')
def f(q):
    X_=[1]*510;Lg=[0]*256;x=1
    for i in range(255):
        X_[i]=X_[i+255]=x;Lg[x]=i;x^=x<<1
        if x>255:x^=0x11b
    mul=lambda a,b:X_[Lg[a]+Lg[b]] if a and b else 0
    def gs(rows,m):
        M=[r[:] for r in rows]
        for c in range(m):
            p=next((i for i in range(c,len(M)) if M[i][c]),None)
            if p is None:return
            M[c],M[p]=M[p],M[c];v=X_[255-Lg[M[c][c]]];M[c]=[mul(v,z) for z in M[c]]
            for i in range(len(M)):
                if i!=c and M[i][c]:h=M[i][c];M[i]=[a^mul(h,b) for a,b in zip(M[i],M[c])]
        return [M[i][m] for i in range(m)]
    def dot(s,x):
        r=0
        for u,v in zip(s,x):r^=mul(u,v)
        return r
    d=J(q);w=len(d['probes'][0][0]);R=[]
    for k in range(w):
        b=(99,)
        for _ in range(3000):
            s=gs([x+[1,y[k]] for x,y in random.sample(d['probes'],w+1)],w+1)
            if s:
                b=min(b,(sum(dot(s,x+[1])!=y[k] for x,y in d['probes']),s))
                if b[0]<=4:break
        R.append(b[1])
    return ck(d,b''.join(bytes(gs([R[k][:w]+[y[k]^R[k][w]] for k in range(w)],w)) for y in d['target']).rstrip(b'\0'))
@reg('Residue Chronicle')
def f(q):
    c=FILE(q,'captures.json');d=FILE(q,'calibration.json');cap={r['channel']:r['captured'] for r in c['records']};R=[]
    for h in d['channels']:
        p=h['modulus'];b=(0,)
        for (x,y),(u,v) in itertools.combinations(h['test_vectors'],2):
            if (x-u)%p:g=(y-v)*pow(x-u,-1,p)%p;k=(y-g*x)%p;b=max(b,(sum((g*s+k-t)%p==0 for s,t in h['test_vectors']),g,k))
        R.append((h['channel'],p,(cap[h['channel']]-b[2])*pow(b[1],-1,p)%p))
    M=1
    for _,p,_r in R:M*=p
    S=sum(r*(M//p)*pow(M//p,-1,p) for _,p,r in R)%M
    for bad in itertools.combinations(range(len(R)),c['faults']):
        m=M
        for i in bad:m//=R[i][1]
        x=S%m
        if x>>c['bit_limit']==0 and sha(x.to_bytes((c['bit_limit']+7)//8,'big'))==c['sha256']:return f"{x}|{','.join(sorted(r[0] for r in R if (x-r[2])%r[1]))}"
@reg('Circular Multiplication')
def f(q):
    d=J(q);P=d['p'];K=Counter()
    for x,y in d['probes']:
        n=len(x);X=msolve([[x[(i-j)%n] for j in range(n)] for i in range(n)],[[v] for v in y],P)
        if X:K[tuple(v[0] for v in X)]+=1
    k=K.most_common(1)[0][0];return ck(d,b''.join(bytes(v[0] for v in msolve([[k[(i-j)%n] for j in range(n)] for i in range(n)],[[v] for v in y],P)) for y in d['target']).rstrip(b'\0'))
@reg('Weighted Syntax')
def f(q):
    d=J(q);t=d['terminals'];n=len(t);T={}
    for i in range(n):T[i,i+1]={s:(d['leaf_costs'][s][t[i]],f"{s}({t[i]})") for s in d['symbols']}
    for w in range(2,n+1):
        for i in range(n-w+1):
            b={}
            for m in range(i+1,i+w):
                L=T[i,m];R=T[m,i+w]
                for p,l,r,c in d['rules']:
                    if l in L and r in R:
                        e=(c+L[l][0]+R[r][0],f"{p}({L[l][1]},{R[r][1]})")
                        if p not in b or e<b[p]:b[p]=e
            T[i,i+w]=b
    return '|'.join(map(str,T[0,n][d['root']]))
@reg('Unwritten Parities')
def f(q):
    d=J(q);W=d['width'];x=gf2([(1<<int(k),v) for k,v in d['known'].items()]+[(sum(1<<c for c in p['cells']),p['parity']) for p in d['parities']],W*W)
    B=''.join(str(x>>i&1) for i in range(W*W));assert zlib.crc32(B.encode())==d['checksum'];return B
@reg('Triangular Function')
def f(q):
    d=J(q);W=d['width'];F=[]
    for i in range(W):
        lo=(1<<i)-1;fd=[]
        for a,b in ([(0,0)] if i<2 else itertools.combinations(range(i),2)):
            pv={}
            for x,y in d['probes']:
                m=(x&lo)|1<<i;r=((x>>i^y>>i)&1)^((x>>a&x>>b&1) if i>=2 else 0)
                for p,(pm,pb) in pv.items():
                    if m>>p&1:m^=pm;r^=pb
                if m:
                    k=m.bit_length()-1
                    for p in pv:
                        if pv[p][0]>>k&1:pv[p]=(pv[p][0]^m,pv[p][1]^r)
                    pv[k]=(m,r)
                elif r:break
            else:fd.append((a,b,sum(v[1]<<p for p,v in pv.items())))
        assert len(fd)==1,(i,len(fd));F.append(fd[0])
    o=b''
    for y in d['target']:
        x=0
        for i,(a,b,s) in enumerate(F):x|=((y>>i&1)^(s>>i&1)^par(x&s&((1<<i)-1))^((x>>a&x>>b&1) if i>=2 else 0))<<i
        o+=x.to_bytes(W//8,'little')
    return ck(d,o.rstrip(b'\0'))
@reg('Scarred Inscription')
def f(q):
    d=J(q);n=d['original_length'];al=d['alphabet'];out=[]
    def lev(a,b):
        p=list(range(len(b)+1))
        for i,x in enumerate(a,1):
            c=[i]
            for j,y in enumerate(b,1):c.append(min(p[j]+1,c[-1]+1,p[j-1]+(x!=y)))
            p=c
        return p[-1]
    for r in sorted(d['records'],key=lambda r:r['index']):
        S=set()
        for c in sorted(r['copies'],key=len,reverse=True):
            if len(c)==n+1:Z={c[:i]+c[i+1:] for i in range(n+1)}
            else:Z={c[:i]+h+c[i:] for i in range(n) for h in al}
            for z in Z:
                for i in range(n):
                    for h in al:
                        w=z[:i]+h+z[i+1:]
                        if zlib.crc32(w.encode())==r['crc32']:S.add(w)
            S={w for w in S if all(lev(w,k)<=2 for k in r['copies'])}
            if S:break
        assert len(S)==1;out.append(S.pop())
    return ''.join(out)
@reg('Stripe Morgue')
def f(q):
    P=257;G=defaultdict(list);bad=[];C={}
    for o in q['observations']:
        if 'base64' in o:b=base64.b64decode(o['base64']);G[b[:10]].append((o['name'].split('/')[-1].rsplit('.',1)[0],b[10],struct.unpack('>20H',b[11:])))
    for S in G.values():
        for t in itertools.combinations(S,8):
            X=msolve([[pow(s[1],i,P) for i in range(8)] for s in t],[s[2] for s in t],P)
            if not X:continue
            b=[s[0] for s in S if any((sum(pow(s[1],i,P)*X[i][c] for i in range(8))-s[2][c])%P for c in range(20))]
            if len(b)<=2:break
        F=bytes(v for r in X for v in r);n=F[1];assert zlib.crc32(F[:2+n])==int.from_bytes(F[2+n:6+n],'big');C[F[0]]=F[2:2+n].decode();bad+=b
    return ''.join(C[k] for k in sorted(C))+'|'+','.join(sorted(bad))
@reg('Sequence Alignment')
def f(q):
    d=J(q);a,b=d['first'],d['second'];n,m=len(a),len(b);I=10**9;T=[[I]*(m+2) for _ in range(n+2)];T[n][m]=0
    for i in range(n,-1,-1):
        for j in range(m,-1,-1):
            if i<n:T[i][j]=min(T[i][j],d['deletion'][a[i]]+T[i+1][j])
            if j<m:T[i][j]=min(T[i][j],d['insertion'][b[j]]+T[i][j+1])
            if i<n and j<m:T[i][j]=min(T[i][j],d['substitution'][a[i]][b[j]]+T[i+1][j+1])
    i=j=0;s=''
    while i<n or j<m:
        if i<n and T[i][j]==d['deletion'][a[i]]+T[i+1][j]:s+='D';i+=1
        elif j<m and T[i][j]==d['insertion'][b[j]]+T[i][j+1]:s+='I';j+=1
        else:s+='M';i+=1;j+=1
    return f"{T[0][0]}|{s}"
@reg('Fractional Press')
def f(q):
    from fractions import Fraction as Fr
    d=J(q);t=Fr(int(d['tag_hex'],16),1<<d['denominator_power']);S=sum(d['weights']);m=''
    for _ in range(d['length']):
        v=t*S;c=0
        for a,w in zip(d['alphabet'],d['weights']):
            if v<c+w:break
            c+=w
        m+=a;t=(v-c)/w
    assert zlib.crc32(m.encode())==d['crc32'];return m
@reg('Resonance Kernel')
def f(q):
    d=FILE(q,'calibration.json');r=FILE(q,'ring.json');P=1000003;K=d['kernel_length'];T=[(x[1:]+[1],y-x[0]) for x,y in d['trials']]
    while 1:
        t=random.sample(T,K);X=msolve([a for a,_ in t],[[b] for _,b in t],P)
        if X:
            k=[(v[0]+P//2)%P-P//2 for v in X]
            if sum(sum(a*b for a,b in zip(x,k))!=y for x,y in T)<=d['faults']:break
    S=r['samples']
    for s in range(len(S)):
        h=r['history_oldest_first'][:];m=[]
        for y in S[s:]+S[:s]:
            v=y-k[-1]-sum(k[i]*h[-1-i] for i in range(K-1))
            if not 0<v<128:break
            m.append(v);h.append(v)
        else:
            if zlib.crc32(bytes(m))==r['message_crc32']:return bytes(m).decode()+'|'+js([1]+k)
@reg('Frozen Recurrence')
def f(q):
    d=J(q);P=d['modulus'];n=d['order'];Q=[(t[:n][::-1],t[n]) for t in d['traces']]
    while 1:
        t=random.sample(Q,n);X=msolve([a for a,_ in t],[[b] for _,b in t],P)
        if X:
            c=[v[0] for v in X]
            if sum(sum(a*b for a,b in zip(x,c))%P==y for x,y in Q)>len(Q)//2:break
    h=d['terminal_seed'][:]
    for _ in range(d['forecast_count']):h.append(sum(a*b for a,b in zip(c,h[::-1]))%P)
    return js(c)+'|'+js(h[n:])
@reg('Mixed Radix')
def f(q):
    d=J(q);bs=d['bases'];n=len(bs)
    def dg(v):
        r=[]
        for b in bs:r.append(v%b);v//=b
        return r
    D=[(dg(v),e) for v,e in d['probes']];S=[max((sum(a[i]==e[j] for a,e in D),i) for i in range(n))[1] for j in range(n)];r=[0]*n
    for j,i in enumerate(S):r[i]=d['target'][j]
    v=0
    for b,x in zip(bs[::-1],r[::-1]):v=v*b+x
    return ck(d,str(v))
