from lib1 import *
@rec('Archive of Echoes: Broken Directory')
def _(D):
    d=J(D,'directory-card.json');B=collections.defaultdict(set)
    for f in glob.glob(D+'/*.bin')+glob.glob(D+'/*.dat'):
        b=open(f,'rb').read()
        for rev in 'AB':
            if rev=='A':pt,od,L,c=struct.unpack('<BBHI',b[:8])
            else:c,od,pt,L=struct.unpack('>IBBH',b[:8])
            z=b[8:]
            if L!=len(z) or L%2:continue
            z=bytes(v^((pt^(od*29))&255) for v in z);o=bytearray();ok=1
            for i in range(0,L,2):
                n,v=(z[i],z[i+1]) if rev=='A' else (z[i+1],z[i])
                if not n:ok=0;break
                o+=bytes([v])*n
            if not ok:continue
            p=0
            for i in range(len(o)):p^=o[i];o[i]=p
            if zlib.crc32(o)==c:B[c].add((od,pt,bytes(o)))
    al=[(c,)+x for c,s in B.items() for x in s];n=d['blocks'];lay=[[x for x in al if x[1]==0 and x[2]==0]]
    for i in range(1,n):
        pr={x[0]&255 for x in lay[-1]};lay.append([x for x in al if x[1]==i%8 and x[2] in pr])
    R=[]
    def go(i,ch):
        if R:return
        if i<0:
            s=b''.join(x[3] for x in ch[::-1])
            if sha(s)==d['archive_sha256']:R.append(s)
            return
        for x in lay[i]:
            if (i==n-1 and x[0]==d['terminal_crc32']) or (i<n-1 and x[0]&255==ch[-1][2]) :go(i-1,ch+[x])
    go(n-1,[]);need(R);return R[0].decode()

@rec('Factory Interlock')
def _(D):
    d=J(D,'job-shop.json');Jb=d['jobs'];n=len(Jb);k3=[len(x) for x in Jb]
    @functools.lru_cache(None)
    def f(c,j,m):
        if sum(c)==sum(k3):return (max(m),())
        b=None
        for i in range(n):
            if c[i]==k3[i]:continue
            k,dd=Jb[i][c[i]];t=max(j[i],m[k])+dd
            r=f(c[:i]+(c[i]+1,)+c[i+1:],j[:i]+(t,)+j[i+1:],m[:k]+(t,)+m[k+1:]);r=(r[0],(i,)+r[1])
            if b is None or r<b:b=r
        return b
    r=f((0,)*n,(0,)*n,(0,)*d['machines']);return f'{r[0]}|'+','.join(map(str,r[1]))

@rec('Directory Rollback')
def _(DD):
    d=J(DD);D={k:bytes.fromhex(v) for k,v in d['initial'].items()};K={}
    for r in sorted(d['journal']):
        k=r[1]
        if k=='checkpoint':K[r[2]]=dict(D)
        elif k=='rollback':D=dict(K[r[2]])
        elif k=='rename':D[r[3]]=D.pop(r[2])
        else:
            b=bytearray(D[r[2]])
            for i,x in enumerate(bytes.fromhex(r[4])):b[r[3]+i]^=x
            D[r[2]]=bytes(b)
    return D[d['target']].hex()

@rec('Redundant Delta Log')
def _(D):
    d=J(D);G=collections.defaultdict(list);o=''
    for s,k,p,b,c in d['rows']:G[s,k,p,c].append(b)
    for (s,k,p,c),R in sorted(G.items()):
        for w in itertools.product(*[[v for v,_ in C(x).most_common()] for x in zip(*R)]):
            q=p;t=bytearray()
            for v in w:q=v^q^k;t.append(q)
            if zlib.crc32(t)==c:break
        else:need(0)
        o+=t.decode('latin1')
    return o

@rec('Circular Bloom: Repeated Islands')
def _(D):
    q=J(D,'short-reads.json');br=J(D,'paired-reads.json')['bridges']
    rc=lambda s:s[::-1].translate(str.maketrans('ACGT','TGCA'));can=lambda s:min(s,rc(s))
    c=C(can(r) for r in q['reads']);m={k:round(v/q['nominal_depth']) for k,v in c.items()};m={k:v for k,v in m.items() if v};L=q['length'];K=q['k'];need(sum(m.values())==L,'mult')
    a=q['anchor'];R=set();rem=dict(m);rem[can(a)]-=1;s=list(a);st=[iter('ACGT')];used=[]
    def ok(z):
        zz=z+z[:200]
        return all(any(zz.startswith(l,i) and zz.startswith(r,i+b['start_distance']) for l,r in((b['left'],b['right']),(rc(b['right']),rc(b['left']))) for i in range(L)) for b in br)
    while st:
        adv=False
        if len(used)+1==L:
            z=''.join(s)
            if z[L:]==z[:K-1] and ok(z[:L]):R.add(z[:L])
        else:
            for b in st[-1]:
                k=can(''.join(s[1-K:])+b)
                if rem.get(k,0)>0:
                    rem[k]-=1;used.append(k);s.append(b);st.append(iter('ACGT'));adv=True;break
        if not adv:
            st.pop()
            if used:rem[used.pop()]+=1;s.pop()
    need(len(R)==1,f'{len(R)} assemblies');return R.pop()

@rec('Sequence Alignment')
def _(D):
    d=J(D,'alignment.json');A,B=d['first'],d['second'];n,w=len(A),len(B);G=[[0]*(w+1) for _ in range(n+1)]
    def opts(i,j):
        o=[]
        if i<n:o.append((d['deletion'][A[i]]+G[i+1][j],'D'))
        if j<w:o.append((d['insertion'][B[j]]+G[i][j+1],'I'))
        if i<n and j<w:o.append((d['substitution'][A[i]][B[j]]+G[i+1][j+1],'M'))
        return o
    for i in range(n,-1,-1):
        for j in range(w,-1,-1):
            if (i,j)!=(n,w):G[i][j]=min(opts(i,j))[0]
    i=j=0;o=''
    while (i,j)!=(n,w):
        x=min(opts(i,j))[1];o+=x;i+=x in'DM';j+=x in'IM'
    return f'{G[0][0]}|{o}'

@rec('Drifted Public Clocks')
def _(D):
    d=J(D);T=collections.defaultdict(list);Q={}
    for c,u,l in d['tie_points']:T[c].append((u,l))
    for c,P in T.items():
        b=(0,)
        for (x,p),(y,q),(z,r) in itertools.combinations(P,3):
            if len({x,y,z})<3:continue
            a=(F(r-p,z-x)-F(q-p,y-x))/(z-y)
            if a.denominator!=1 or a<=0:continue
            B=F(q-p,y-x)-a*(x+y)
            if B.denominator!=1:continue
            K=p-a*x*x-B*x;b=max(b,(sum(a*u*u+B*u+K==l for u,l in P),int(a),int(B),int(K)))
        Q[c]=b[1:]
    o=[]
    for c,l in d['targets']:
        a,b,e=Q[c];h=[t for t in range(100000) if a*t*t+b*t+e==l];need(len(h)==1);o.append(h[0])
    return ','.join(map(str,o))

@rec('Residue Chronicle')
def _(D):
    k=J(D,'channel-calibration.json');q=J(D,'captures.json');cap={r['channel']:r['captured'] for r in q['records']};R=[]
    for c in k['channels']:
        p=c['modulus'];V=c['test_vectors'];b=(0,)
        for (x,y),(u,v) in itertools.combinations(V,2):
            if (x-u)%p:
                g=(y-v)*pow(x-u,-1,p)%p;h=(y-g*x)%p;b=max(b,(sum((g*s+h)%p==t for s,t in V),g,h))
        need(b[0]==len(V)-k['faults_per_channel']);R.append((c['channel'],p,(cap[c['channel']]-b[2])*pow(b[1],-1,p)%p))
    bl=q['bit_limit']
    while 1:
        x=0;M=1
        for _,p,r in random.sample(R,16):x+=M*((r-x)*pow(M,-1,p)%p);M*=p
        if x<1<<bl:
            bad=[c for c,p,r in R if x%p!=r]
            if len(bad)==q['faults']:break
    need(sha(x.to_bytes((bl+7)//8,'big'))==q['sha256']);return f'{x}|'+','.join(sorted(bad))

@rec('Differential Stream')
def _(D):
    d=J(D,'card.json');G={}
    for f in glob.glob(D+'/*.dat'):
        b=open(f,'rb').read();s,p,l,c=struct.unpack('>HIHI',b[:12]);z=b[12:]
        if len(z)!=l:continue
        q=0;o=bytearray()
        for v in z:q=v^q^((p^(s*41))&255);o.append(q)
        if zlib.crc32(o)==c:G[s,p]=(c,bytes(o))
    s=p=0;o=b''
    while (s,p) in G:p,b=G[s,p];o+=b;s+=1
    need(sha(o)==d['archive_sha256']);return o[256:304].decode()

@rec('Adjacent Powers')
def _(D):
    d=J(D);inv={}
    for _,a,b in d['probes']:inv[b]=a
    return ','.join(str(inv[t]) for t in d['target'])

@rec('Sable Grammar: Fractured Dialects')
def _(D):
    d=J(D,'parallel-corpus.json');E=d['examples'];n=len(E)
    # infer verb slot per tense: the affix structure is learned from the corpus
    def cp(ws,k):
        w=ws[0]
        return w[:k] if all(x[:k]==w[:k] for x in ws) else None
    ts=sorted({e['gloss'][5] for e in E});W={t:[[e['utterance'].split()[p] for e in E if e['gloss'][5]==t] for p in range(3)] for t in ts}
    lp=lambda ws:os.path.commonprefix(ws);ls=lambda ws:os.path.commonprefix([w[::-1] for w in ws])[::-1]
    A={t:[(lp(W[t][p]),ls(W[t][p])) for p in range(3)] for t in ts};print('affixes',A)
    # the role affixes are the (prefix,suffix) shared by all tenses; verb affix differs
    # correlate positions with glosses
    def mi(f,g):
        a=collections.defaultdict(C)
        for x,y in zip(f,g):
            if y!='?':a[x][y]+=1
        return sum(c.most_common(1)[0][1] for c in a.values())/max(1,sum(sum(c.values()) for c in a.values()))
    pos={}
    for t in ts:
        GE=[e['gloss'] for e in E if e['gloss'][5]==t]
        best=max(itertools.permutations(range(3)),key=lambda p:sum(mi(W[t][p[i]],[g[k] for g in GE]) for i,k in enumerate((0,2,3))))
        pos[t]=best
    print('order',pos)
    def strip(w,a):return w[len(a[0]):len(w)-len(a[1])]
    N=collections.defaultdict(C);V=collections.defaultdict(C)
    for e in E:
        t=e['gloss'][5];w=e['utterance'].split();s,v,o=pos[t];g=e['gloss']
        N[strip(w[s],A[t][s])][g[0],g[1]]+=1;N[strip(w[o],A[t][o])][g[3],g[4]]+=1;V[strip(w[v],A[t][v])][g[2]]+=1
    nm={}
    for f,c in N.items():
        k={x for x in c if x[0]!='?'};need(len(k)==1,f'{f} {c}');nm[f]=k.pop()
    vb={f:next(x for x in c if x!='?') for f,c in V.items()};o=[]
    for q in d['queries']:
        w=q.split();h=[]
        for t in ts:
            s,v,b=pos[t];x=[strip(w[p],A[t][p]) for p in(s,v,b)]
            if all(w[p].startswith(A[t][p][0]) and w[p].endswith(A[t][p][1]) for p in range(3)) and x[0] in nm and x[1] in vb and x[2] in nm:h.append('-'.join([*nm[x[0]],vb[x[1]],*nm[x[2]],t]))
        need(len(h)==1,f'{q} {h}');o.append(h[0])
    return '|'.join(o)

@rec('Numbered Shares')
def _(D):
    d=J(D);P=d['p'];X=[];Y=[]
    for u,v,y in d['shares']:
        x=[x for x in range(1,101) if (x*x+17*x+9)%P==u and (x**3+3*x)%P==v];need(len(x)==1)
        X.append([pow(x[0],i,P) for i in range(12)]);Y.append(y)
    return ','.join(map(str,ransac(X,Y,P,len(Y)-9)[1]))

@rec('Carved Record Trail')
def _(D):
    d=J(D);b=base64.b64decode(d['image']);G={};i=0
    while (i:=b.find(b'\x9dSR',i))>=0:
        try:
            L=b[i+25];e=i+26+L
            if zlib.crc32(b[i+3:e+16])==struct.unpack('>I',b[e+16:e+20])[0] and hashlib.sha256(b[i+3:e]).digest()[:16]==b[e:e+16]:G[b[e:e+16]]=(struct.unpack('>H',b[i+3:i+5])[0],b[i+9:i+25],b[i+26:e])
        except (IndexError,struct.error):pass
        i+=1
    t=bytes.fromhex(d['terminal']);o=[]
    while t in G:o.append(G[t]);t=G[t][1]
    need(not any(t));return b''.join(x[2] for x in o[::-1]).decode()

@rec('Anonymous Erasure Rows')
def _(D):
    d=J(D);X=dict(d['lane_calibration']);P=d['p'];Z=collections.defaultdict(list)
    for s,l,y in d['packets']:Z[s].append((X[l],y))
    return ''.join(''.join(map(chr,solve([[pow(x,k,P) for k in range(6)]+[y] for x,y in Z[s]],P))) for s in sorted(Z)).rstrip('\0')

@rec('Masked Parity Volume')
def _(D):
    d=J(D);P=d['probes'];M=[max((C(y[i]^x[j] for x,y in P).most_common(1)[0][::-1]+(j,) for j in range(7))) for i in range(7)];o=[]
    for t in d['target']:
        r=[None]*7
        for i,(_,m,j) in enumerate(M):
            if t[i] is not None:r[j]=t[i]^m
        k=r.index(None);r[k]=functools.reduce(lambda a,b:a^b,[v for v in r if v is not None]);o+=r[:6]
    return bytes(o).decode('latin1')

@rec('Drift Register')
def _(D):
    d=J(D,'clock-register.json');T=collections.defaultdict(list);K={}
    for r in d['calibration']:T[r['device']].append((r['reference'],r['raw']))
    for dv,R in T.items():
        b=[]
        for g in range(1,30):
            for p in range(2,1500):
                v,n=C(y-g*t-t//p for t,y in R).most_common(1)[0]
                if n>=len(R)-d['bad_per_device']:b.append((g,v,p))
        need(len(b)==1,f'{dv} {b}');K[dv]=b[0]
    ev=[]
    for e in d['events']:
        g,b,p=K[e['device']];c=(e['raw']-b)*p//(g*p+1);h=[t for t in range(max(0,c-9),c+10) if g*t+b+t//p==e['raw']];need(len(h)==1);ev.append((h[0],e['id']))
    return ','.join(i for _,i in sorted(ev))+'|'+';'.join(f'{v}:{g},{b},{p}' for v,(g,b,p) in sorted(K.items()))

@rec('Rational Refraction')
def _(D):
    d=J(D,'fractional.json');P=d['prime'];R=d['rows'];n=d['numerator_degree'];m=d['denominator_degree'];f=d['faults'];a=n+f+1;b=m+f
    s=solve([[pow(x,i,P) for i in range(a)]+[-y*pow(x,i,P) for i in range(b)]+[y*pow(x,b,P)] for x,y in R],P);need(s)
    ev=lambda c,x:sum(v*pow(x,i,P) for i,v in enumerate(c))%P
    DE=s[a:]+[1];bad=sorted(x for x,y in R if ev(DE,x)==0)
    t=solve([[pow(x,i,P) for i in range(n+1)]+[-y*pow(x,i,P) for i in range(m)]+[y*pow(x,m,P)] for x,y in R if x not in bad],P);need(t and len(bad)==f)
    return '|'.join(','.join(map(str,v)) for v in(t[:n+1],t[n+1:]+[1],bad))

@rec('Sealed Cargo')
def _(D):
    d=J(D,'cargo.json');W=d['weights'];K=d['capacity'];I={frozenset(p) for p in d['incompatibilities']};n=len(W)
    def subs(rem):
        o=[]
        def go(c,w,rest):
            o.append(tuple(c))
            for k,i in enumerate(rest):
                if w+W[i]<=K and all(frozenset((i,j)) not in I for j in c):go(c+[i],w+W[i],rest[k+1:])
        go([rem[0]],W[rem[0]],rem[1:]);return sorted(o)
    @functools.lru_cache(None)
    def f(rem,k):
        if not rem:return () if k==0 else None
        if k==0 or sum(W[i] for i in rem)>K*k:return None
        for s in subs(rem):
            r=f(tuple(i for i in rem if i not in s),k-1)
            if r is not None:return (s,)+r
    for k in range(1,n+1):
        r=f(tuple(range(n)),k)
        if r:return f'{k}|'+';'.join(','.join(map(str,s)) for s in r)

@rec('Unwritten Parities')
def _(D):
    d=J(D,'parity-card.json');n=d['width']**2;rows=[1<<int(k)|v<<n for k,v in d['known'].items()]
    for r in d['parities']:rows.append(sum(1<<i for i in r['cells'])|r['parity']<<n)
    x=gf2solve(rows,n);A=''.join(str(x>>i&1) for i in range(n));need(zlib.crc32(A.encode())==d['checksum']);return A

@rec('Textile Codec')
def _(D):
    W=J(D,'codec-calibration.json');T=[None]*95
    for w in W['witnesses']:T[w['index']]=C(w['observations']).most_common(1)[0][0]
    card=J(D,'archive-card.json');G=set()
    for f in glob.glob(D+'/*.dat')+glob.glob(D+'/*.bin'):
        b=open(f,'rb').read();c,L,pt=struct.unpack('>IHB',b[:7]);z=b[7:]
        if len(z)%2 or any(v==0 for v in z[::2]) or any(v>94 for v in z[1::2]) or sum(z[::2])!=L:continue
        t=list(T);o=[]
        for k,i in zip(z[::2],z[1::2]):
            v=t.pop(i);t.insert(0,v);o.append(v)
            for _ in range(k-1):v=t.pop(i);t.insert(0,v);o.append(v)
        nx=sorted(range(L),key=lambda i:(o[i],i))
        for r in range(L):
            s=[];q=r
            for _ in range(L):q=nx[q];s.append(o[q])
            s=bytes(s)
            if zlib.crc32(s)==c:G.add((int(s[:2]),pt,c,s));break
    N=card['parts'];R=[]
    def go(i,p,ch):
        if i==N:
            q=b''.join(c[3:] for c in ch)
            if p==card['terminal_crc32'] and sha(q)==card['archive_sha256']:R.append(q)
            return
        for g in G:
            if g[0]==i and g[1]==p&255:go(i+1,g[2],ch+[g[3]])
    go(0,0,[]);need(R);return R[0].decode()

@rec('Fractional Press')
def _(D):
    d=J(D,'press.json');w=d['weights'];Z=sum(w);x=F(int(d['tag_hex'],16),1<<d['denominator_power']);A='';cum=[0]
    for v in w:cum.append(cum[-1]+v)
    for _ in range(d['length']):
        y=x*Z;i=max(k for k in range(len(w)) if cum[k]<=y);A+=d['alphabet'][i];x=(y-cum[i])/w[i]
    need(zlib.crc32(A.encode())==d['crc32']);return A

@rec('Stripe Morgue')
def _(D):
    G=collections.defaultdict(list);P=257;bad=[];K={}
    for f in glob.glob(D+'/*.bin'):
        b=open(f,'rb').read();G[b[:10]].append((os.path.basename(f)[:-4],b[10],struct.unpack('>20H',b[11:])))
    for g,R in G.items():
        ok=None
        for B in itertools.combinations(range(len(R)),2):
            Q=[r for i,r in enumerate(R) if i not in B];s=[]
            for c in range(20):
                z=solve([[pow(r[1],e,P) for e in range(8)]+[r[2][c]] for r in Q],P)
                if not z:break
                s.append(z)
            if len(s)==20:ok=(B,s);break
        need(ok);B,s=ok;bad+=[R[i][0] for i in B];fr=bytes(s[c][e] for e in range(8) for c in range(20));L=fr[1];h=fr[:2+L];need(zlib.crc32(h)==int.from_bytes(fr[2+L:6+L],'big'));K[fr[0]]=h[2:].decode()
    return ''.join(K[k] for k in sorted(K))+'|'+','.join(sorted(bad))