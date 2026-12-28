import json,collections,zlib,hashlib,itertools,struct,random,base64,glob,os,functools
from fractions import Fraction as F
from modlib import solve,ransac,gf2solve
C=collections.Counter;S={}
def rec(n):
    def w(f):S[n]=f;return f
    return w
def J(D,n='observations.json'):return json.load(open(f'{D}/{n}'))
def sha(b):return hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def need(c,m='check'):
    if not c:raise Exception('FAILED CHECK '+m)

@rec('Phase Mesh')
def _(D):
    d=J(D,'phase-mesh.json');p=d['modulus'];E={}
    for r in d['readings']:E[r['a'],r['b']]=r['delta'];E[r['b'],r['a']]=-r['delta']%p
    N=d['nodes'];a0,v0=d['anchor'];ph={a0:v0}
    for n in N:
        if n!=a0: ph[n]=C([(v0+E[a0,n])%p]+[(v0+E[a0,m]+E[m,n])%p for m in N if m not in(a0,n)]).most_common(1)[0][0]
    for _ in range(9): ph={n:(v0 if n==a0 else C((ph[m]+E[m,n])%p for m in N if m!=n).most_common(1)[0][0]) for n in N}
    bad=sorted(r['id'] for r in d['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p);need(len(bad)==d['faults'])
    return ','.join(str(ph[n]) for n in N)+'|'+','.join(bad)

@rec('Fragment Pool')
def _(D):
    q=J(D);Fr=collections.defaultdict(lambda:collections.defaultdict(set))
    for h in q['pages']:
        b=bytes.fromhex(h)
        if len(b)>=10 and zlib.crc32(b[:-4])==struct.unpack('<I',b[-4:])[0]: Fr[b[:4],b[5]][b[4]].add(b[6:-4])
    G={}
    for (i,n),fr in Fr.items():
        if all(x in fr for x in range(n)):
            for v in itertools.product(*(fr[x] for x in range(n))):
                z=b''.join(v)
                if len(z)==38 and zlib.crc32(z[:-4])==struct.unpack('<I',z[-4:])[0] and hashlib.blake2s(z[:22],digest_size=12).digest()==z[22:34]: G[z[22:34]]=(struct.unpack('<H',z[:2])[0],z[2:14],z[14:22])
    t=next(bytes.fromhex(v) for k,v in q.items() if k not in('pages','answer_sha256') and isinstance(v,str));o=[]
    while t in G:o.append(G[t]);t=G[t][1]
    need([x[0] for x in o[::-1]]==list(range(len(o))) and o and not any(t))
    return b''.join(x[2] for x in o[::-1]).decode()

@rec('Causal Order')
def _(D):
    d=J(D,'chronology.json');pre=d['precedence'];opts=[]
    for g,G in enumerate(d['groups']):
        m=sorted(G['members']);o=[]
        for p in itertools.permutations(range(4*g,4*g+4)):
            q=dict(zip(m,p))
            if sum((i+1)*x for i,x in enumerate(p))==G['weighted'] and all(q[a]<q[b] for a,b in pre if a in q and b in q):o.append(q)
        opts.append(o)
    R=[]
    for v in itertools.product(*opts):
        q={k:x for t in v for k,x in t.items()}
        if all(q[a]<q[b] for a,b in pre):
            s=','.join(sorted(q,key=q.get))
            if zlib.crc32(s.encode())==d['order_crc32']:R.append(s)
    need(len(R)==1);return R[0]

@rec('Twofold Inventory')
def _(D):
    d=J(D,'inventory.json');I=d['items'];h=len(I)//2
    def en(it):
        r=[(0,0,0,0)]
        for i,x in enumerate(it): r+=[(a+x['mass'],b+x['flux'],c+(1<<(6*x['class'])),m|1<<i) for a,b,c,m in r]
        return r
    T=(d['total_mass'],d['total_flux'],sum(n<<(6*i) for i,n in enumerate(d['class_counts'])))
    L={(a,b,c):m for a,b,c,m in en(I[:h])};R=[]
    for a,b,c,m in en(I[h:]):
        k=(T[0]-a,T[1]-b,T[2]-c)
        if k in L:R.append(','.join(sorted([I[i]['id'] for i in range(h) if L[k]>>i&1]+[I[h+i]['id'] for i in range(len(I)-h) if m>>i&1])))
    need(len(R)==1);return R[0]

def ed(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1):q.append(min(p[j]+1,q[-1]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1]
@rec('Scarred Inscription')
def _(D):
    d=J(D,'inscriptions.json');O=[]
    for r in sorted(d['records'],key=lambda r:r['index']):
        s=set()
        for c in r['copies']:
            if len(c)==24: B={c[:i]+c[i+1:] for i in range(24)};break
        else:B={c[:i]+x+c[i:] for c in r['copies'][:1] for i in range(23) for x in d['alphabet']}
        for b in B:
            for i in range(23):
                for x in d['alphabet']:
                    z=b[:i]+x+b[i+1:]
                    if zlib.crc32(z.encode())==r['crc32'] and all(ed(z,c)<=2 for c in r['copies']):s.add(z)
        need(len(s)==1);O.append(s.pop())
    return ''.join(O)

@rec('Lane Permutation')
def _(D):
    d=J(D,'card.json');P=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in d['calibration']];M=[]
    for i in range(8):
        M.append(max((C(p[i]^l[j] for l,p in P).most_common(1)[0][::-1]+(j,) for j in range(8)),key=lambda t:t[0]))
    fs=glob.glob(D+'/*.bin');pre=lambda i:next(f for f in fs if os.path.basename(f)==f'{i}.bin')
    L=[open(pre(i),'rb').read() for i in range(8)];o=bytearray(8*len(L[0]))
    for i,(_,m,j) in enumerate(M):
        for w,v in enumerate(L[i]):o[8*w+j]=v^m
    o=bytes(o[:d['size']]);need(sha(o)==d['archive_sha256']);return o[256:304].decode()

def fsol(A):
    n=len(A[0])-1;A=[r[:] for r in A]
    for i in range(n):
        p=next((r for r in range(i,len(A)) if A[r][i]),None)
        if p is None:return
        A[i],A[p]=A[p],A[i];q=A[i][i];A[i]=[v/q for v in A[i]]
        for r in range(len(A)):
            if r!=i and A[r][i]:f=A[r][i];A[r]=[a-f*b for a,b in zip(A[r],A[i])]
    return [A[i][n] for i in range(n)]
@rec('Perspective Survey')
def _(D):
    d=J(D);P=[(x,y,F(u),F(v)) for x,y,u,v in d['control']];t=tuple(map(F,d['photograph']))
    for it in range(20000):
        A=[]
        for x,y,u,v in random.sample(P,4):
            A+=[[F(x),F(y),F(1),F(0),F(0),F(0),-u*x,-u*y,101*u],[F(0),F(0),F(0),F(x),F(y),F(1),-v*x,-v*y,101*v]]
        h=fsol(A)
        if not h:continue
        def ap(x,y):
            w=h[6]*x+h[7]*y+101
            return ((h[0]*x+h[1]*y+h[2])/w,(h[3]*x+h[4]*y+h[5])/w) if w else None
        if sum(ap(x,y)==(u,v) for x,y,u,v in P)>=7:
            for x in range(-40,41):
                for y in range(-40,41):
                    if ap(x,y)==t and sha(f'{x},{y}')==d['answer_sha256']:return f'{x},{y}'
    need(0)

@rec('Unglossed Register')
def _(DD):
    e=J(DD,'compound-lexicon.json')
    E=[(x['gloss'],x['encoded']) for x in e['examples']];sy=sorted({c for g,_ in E for c in g});D={}
    ch=True
    while ch:
        ch=False
        for g,s in E:
            op=[]
            for i in range(2,5):
                for j in range(i+2,i+5):
                    w=(s[:i],s[i:j],s[j:])
                    if 2<=len(w[2])<=4 and all(c not in D or x in D[c] for c,x in zip(g,w)) and all((a==b)==(p==q) for a,p in zip(g,w) for b,q in zip(g,w)):op.append(w)
            for k,c in enumerate(g):
                n={w[k] for w in op}
                if c in D:n&=D[c]
                if n!=D.get(c):D[c]=n;ch=True
        one={next(iter(v)):c for c,v in D.items() if len(v)==1}
        for c,v in D.items():
            n={w for w in v if all(o==c or not(w.startswith(z) or z.startswith(w)) for z,o in one.items())}
            if n!=v:D[c]=n;ch=True
    need(all(len(v)==1 for v in D.values()),str(D))
    L=J(DD,'long-inscription.json');inv={next(iter(v)):c for c,v in D.items()};o='';w=''
    for c in L['encoded']:
        w+=c
        if w in inv:o+=inv[w];w=''
    need(zlib.crc32(o.encode())==L['crc32'] and len(o)==L['symbol_count'])
    order=e.get('symbols') or e.get('alphabet') or sy
    return o+'|'+','.join(next(iter(D[c])) for c in order)

@rec('Red Dispatch')
def _(D):
    d=J(D,'schedule.json');Jb=d['jobs'];Q={(0,0):(0,())};nj=len(Jb)
    for c,Cr in enumerate(d['crews']):
        O=[]
        for a in range(nj):
            for b in range(nj):
                if a==b or d['fees'][c][a] is None or d['fees'][c][b] is None:continue
                s=max(Jb[a]['earliest'],Cr['ready']+d['initial_travel'][c][a]);f=s+Jb[a]['duration'];t=max(Jb[b]['earliest'],f+d['transfer_time'][a][b]);g=t+Jb[b]['duration']
                if f>Jb[a]['latest_finish'] or g>Jb[b]['latest_finish']:continue
                r=0;m=lambda x,y:((1<<(y-x))-1)<<x
                if Jb[a]['equipment']:r|=m(s,f)
                if Jb[b]['equipment']:
                    if r&m(t,g):continue
                    r|=m(t,g)
                O.append((1<<a|1<<b,r,d['fees'][c][a]+d['fees'][c][b]+d['transfer_fee'][a][b]+d['initial_travel'][c][a]*d['travel_charge'],(a,b)))
        N={}
        for (j,r),(co,v) in Q.items():
            for x,y,z,p in O:
                if j&x or r&y:continue
                k=(j|x,r|y);q=(co+z,v+(p,))
                if k not in N or q<N[k]:N[k]=q
        Q=N
    co,v=min(Q.values());return '|'.join(f'C{c:02}:J{a:02}>J{b:02}' for c,(a,b) in enumerate(v))+f'|{co}'

@rec('Trellis Echo')
def _(D):
    k=J(D,'known-experiments.json');par=[bin(i).count('1')&1 for i in range(32)];M=[]
    for ch in range(3):
        R=[]
        for m in range(1,32):
            for p in(0,1):
                e=0
                for t in k['training']:
                    h=0
                    for i,b in enumerate(t['input']):
                        x=h<<1|int(b);e+=(par[x&m]^p)!=int(t['output'][3*i+ch]);h=x&15
                R.append((e,m,p))
        R.sort();M.append(R[0])
    E=J(D,'capture.json')['encoded'];cost={0:0};back=[]
    for i in range(0,len(E),3):
        w=[int(z) for z in E[i:i+3]];N={};B={}
        for h,c in cost.items():
            for b in(0,1):
                x=h<<1|b;q=c+sum((par[x&m]^p)!=y for (_,m,p),y in zip(M,w));n=x&15
                if n not in N or q<N[n]:N[n]=q;B[n]=(h,b)
        cost=N;back.append(B)
    h=0;bits=[]
    for B in back[::-1]:h,b=B[h];bits.append(b)
    bits=bits[::-1][:-4];o=bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,len(bits),8));need(zlib.crc32(o[:-4])==int.from_bytes(o[-4:],'big'))
    return o[:-4].decode()+'|'+','.join(str(m) for _,m,_ in M)+'|'+''.join(str(p) for *_,p in M)

@rec('Fragmented Seating')
def _(D):
    d=J(D,'seating.json');N=d['names'];n=len(N);by=collections.defaultdict(list);R=[]
    for c in d['constraints']:by[max(N.index(c['a']),N.index(c['b']))].append(c)
    def go(i,q):
        if i==n:R.append(','.join(sorted(q,key=q.get)));return
        for p in range(n):
            if p in q.values():continue
            q[N[i]]=p;ok=1
            for c in by[i]:
                D=abs(q[c['a']]-q[c['b']]);k=c['kind'];v=c['value']
                if not {'before':q[c['a']]<q[c['b']],'distance':D==v,'parity':D%2==v,'gap':D>=v}[k]:ok=0;break
            if ok:go(i+1,q)
            del q[N[i]]
    go(0,{});need(len(R)==1);return R[0]

@rec('Hidden Dendrite')
def _(D):
    d=J(D,'echo-ranges.json');P=collections.defaultdict(list)
    for a,b,v in d['replicates']:P[tuple(sorted((a,b)))].append(v)
    M={k:C(v).most_common(1)[0] for k,v in P.items()};cl={l:frozenset([l]) for l in d['leaves']};o=[]
    for h in sorted({v for v,_ in M.values()}):
        ps=[k for k,(v,_) in M.items() if v==h];s={cl[x] for p in ps for x in p};u=frozenset().union(*s);need(len(s)==2);a,b=s;need(len(ps)==len(a)*len(b))
        for x in u:cl[x]=u
        o.append(f'{h}:'+','.join(sorted(u)))
    return ';'.join(o)

@rec('Affine Transport')
def _(D):
    d=J(D,'card.json');Ca=d['calibration'];s,a,b=max((sum((a*x+b)%256==y for x,y in Ca),a,b) for a in range(1,256,2) for b in range(256))
    e=open(glob.glob(D+'/*.bin')[0],'rb').read();p=d['initial_feedback'];o=bytearray();ai=pow(a,-1,256)
    for y in e:o.append((y-b)*ai%256^p);p=y
    need(sha(bytes(o))==d['archive_sha256']);return bytes(o)[256:304].decode()

@rec('Composite Register')
def _(D):
    d=J(D);P=d['p'];X=[x+[1] for x,_ in d['probes']];R=[ransac(X,[y[i] for _,y in d['probes']],P,25) for i in range(6)]
    m=[]
    for t in d['target']:m+=solve([r[1][:6]+[t[i]-r[1][6]] for i,r in enumerate(R)],P)
    return ''.join(map(chr,m)).rstrip('\0')

@rec('Sheared Codebook')
def _(D):
    def enc(n):
        b=[n>>3&1,n>>2&1,n>>1&1,n&1];c=[0]*8;c[3],c[5],c[6],c[7]=b
        c[1]=c[3]^c[5]^c[7];c[2]=c[3]^c[6]^c[7];c[4]=c[5]^c[6]^c[7];return c[1:]
    d=J(D,'codebook-calibration.json');T=d['training'];M=[max((sum((enc(n)[j]^p)==o[i] for n,o in T),j,p) for j in range(7) for p in(0,1)) for i in range(7)]
    q=J(D,'capture.json');t={x['tag']:x['actual_plane'] for x in d['plane_tags']};W=q['word_count'];pl={t[g]:q['bits'][k*W:k*W+W] for k,g in enumerate(q['planes'])};N=[]
    for w in range(W):
        c=[0]*8
        for i,(_,j,p) in enumerate(M):c[j+1]=int(pl[i][w])^p
        y=0
        for z in range(1,8):y^=z*c[z]
        if y:c[y]^=1
        N.append(c[3]<<3|c[5]<<2|c[6]<<1|c[7])
    o=bytes(a<<4|b for a,b in zip(N[::2],N[1::2]));need(zlib.crc32(o[:-4])==int.from_bytes(o[-4:],'big'))
    return o[:-4].decode()+'|'+','.join(str(j) for _,j,_ in M)+'|'+''.join(str(p) for *_,p in M)

@rec('Binary Lattice')
def _(D):
    d=J(D,'binary-calibration.json');n=d['width'];par=lambda v:bin(v).count('1')&1;R=[]
    for b in range(n):
        X=[(x|1<<n,y>>b&1) for x,y in d['traces']]
        while 1:
            h=gf2solve([x|y<<(n+1) for x,y in random.sample(X,n+1)],n+1)
            if h is not None and sum(par(h&x)!=y for x,y in X)<=d['max_faults_per_output_bit']:break
        R.append(h)
    return ','.join('%05x'%gf2solve([(h&((1<<n)-1))|((y>>b&1)^(h>>n&1))<<n for b,h in enumerate(R)],n) for y in d['capture'])