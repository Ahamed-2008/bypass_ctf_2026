from ar import *
import numpy as np
SV={}
def reg(*n):
    def d(f):
        for k in n:SV[k]=f
        return f
    return d
FILE=lambda q,n:next((o['json'] if 'json' in o else base64.b64decode(o['base64'])) for o in q['observations'] if o['name'].endswith(n))
def ck(d,m):
    m=m if isinstance(m,bytes) else m.encode();assert sha(m)==d['answer_sha256'],('hash',m);return m
def aff_ransac(S,P,tol):  # S: (in,out) vectors -> per-output coefs, cellwise noise
    w=len(S[0][0]);R=[]
    for k in range(len(S[0][1])):
        best=(999,)
        for _ in range(4000):
            t=random.sample(S,w+1);X=msolve([a+[1] for a,_ in t],[[b[k]] for _,b in t],P)
            if X:
                c=[v[0] for v in X];e=sum((sum(p*q for p,q in zip(a+[1],c))-b[k])%P!=0 for a,b in S)
                best=min(best,(e,c))
                if e<=tol:break
        R.append(best[1])
    return R
def aff_inv(R,y,P):
    w=len(R[0])-1;return [v[0] for v in msolve([r[:w] for r in R],[[(b-r[w])%P] for b,r in zip(y,R)],P)]
@reg('Composite Register')
def f(q):
    d=J(q);P=d['p'];R=aff_ransac([tuple(x) for x in d['probes']],P,6)
    return ck(d,bytes(v for y in d['target'] for v in aff_inv(R,y,P)).rstrip(b'\0'))
@reg('Sheared Codebook')
def f(q):
    c=FILE(q,'capture.json');t=FILE(q,'calibration.json')
    def enc(n):
        b=[0]*8;b[3],b[5],b[6],b[7]=n>>3&1,n>>2&1,n>>1&1,n&1
        b[1]=b[3]^b[5]^b[7];b[2]=b[3]^b[6]^b[7];b[4]=b[5]^b[6]^b[7];return b[1:]
    C=[enc(n) for n in range(16)]
    mp=[max((sum(C[n][k]^p==w[i] for n,w in t['training']),k,p) for k in range(7) for p in(0,1)) for i in range(7)]
    N=c['word_count'];pl={g:c['bits'][i*N:(i+1)*N] for i,g in enumerate(c['planes'])};od=[x['tag'] for x in sorted(t['plane_tags'],key=lambda x:x['actual_plane'])];ns=[]
    for w in range(N):
        b=[0]*8
        for i in range(7):b[mp[i][1]+1]=int(pl[od[i]][w])^mp[i][2]
        s=0
        for i in range(1,8):s^=i*b[i]
        if s:b[s]^=1
        ns.append(b[3]*8+b[5]*4+b[6]*2+b[7])
    B=bytes(ns[i]*16+ns[i+1] for i in range(0,N,2));assert zlib.crc32(B[:-4])==int.from_bytes(B[-4:],'big')
    return B[:-4].decode()+'|'+','.join(str(m[1]) for m in mp)+'|'+''.join(str(m[2]) for m in mp)
@reg('Projective Alphabet')
def f(q):
    d=J(q);P=257;row=lambda x,y:(lambda X,Y:[X[0]*Y[1]%P,X[1]*Y[1]%P,-X[0]*Y[0]%P,-X[1]*Y[0]%P])((1,0) if x==P else (x,1),(1,0) if y==P else (y,1))
    def ap(s,x):
        X=(1,0) if x==P else (x,1);n=(s[0]*X[0]+s[1]*X[1])%P;e=(s[2]*X[0]+s[3]*X[1])%P;return n*pow(e,-1,P)%P if e else P
    best=(0,)
    for _ in range(3000):
        N=nullsp([row(*x) for x in random.sample(d['probes'],3)],4,P)
        if len(N)==1 and (N[0][0]*N[0][3]-N[0][1]*N[0][2])%P:best=max(best,(sum(ap(N[0],x)==y for x,y in d['probes']),N[0]))
    a,b,c,e=best[1]
    for m in((e,-b%P,-c%P,a),best[1]):
        t=[ap(m,x) for x in d['target']]
        if max(t)<256 and sha(bytes(t))==d['answer_sha256']:return bytes(t)
@reg('Interaction Ghost')
def f(q):
    d=J(q);R=d['rows'];n=d['features'];X=np.array([r['features'] for r in R]);y=np.array([r['output'] for r in R]);rng=np.random.default_rng(1)
    for _ in range(100):
        for i,k in itertools.combinations(range(n),2):
            M=np.c_[np.ones(len(R),int),X,X[:,i]*X[:,k]];S=np.array([rng.permutation(len(R))[:n+2] for _ in range(4000)])
            A=M[S].astype(float);ok=abs(np.linalg.det(A))>.5;w=np.linalg.solve(A[ok],y[S][ok][...,None])[...,0];z=np.rint(w).astype(int)
            for v in z[(abs(w-z).max(1)<1e-4)&(abs(z).max(1)<=d['bound'])]:
                bad=np.nonzero(M@v!=y)[0]
                if len(bad)==d['corrupt_rows']:return f"{i},{k}|{','.join(map(str,v))}|{','.join(sorted(R[b]['id'] for b in bad))}"
@reg('Unglossed Register')
def f(q):
    E=FILE(q,'lexicon.json');T=FILE(q,'inscription.json');sy=E['symbols'];lo,hi=E['minimum_lexeme_length'],E['maximum_lexeme_length'];rg=range(lo,hi+1)
    O=[(e['gloss'],[p for a in rg for b in rg if lo<=len(e['encoded'])-a-b<=hi for p in[(e['encoded'][:a],e['encoded'][a:a+b],e['encoded'][a+b:])]]) for e in E['examples']]
    D={c:None for c in sy};S=[]
    def prop(D,O):
        ch=True
        while ch:
            ch=False;N=[]
            for g,ps in O:
                ps=[p for p in ps if all(D[c] is None or w in D[c] for c,w in zip(g,p)) and all((g[i]==g[j])==(p[i]==p[j]) for i,j in((0,1),(0,2),(1,2)))]
                if not ps:return
                N.append((g,ps))
                for i,c in enumerate(g):
                    s={p[i] for p in ps};n=s if D[c] is None else D[c]&s
                    if n!=D[c]:D[c]=n;ch=True
            O=N
            for c in D:
                if D[c] and len(D[c])==1:
                    w=next(iter(D[c]))
                    for e in D:
                        if e!=c and D[e]:
                            n={x for x in D[e] if not x.startswith(w) and not w.startswith(x)}
                            if n!=D[e]:D[e]=n;ch=True
                            if not n:return
        return D,O
    def go(D,O):
        r=prop(dict(D),O)
        if not r:return
        D,O=r;u=[c for c in D if D[c] is None or len(D[c])>1]
        if not u:S.append({c:next(iter(D[c])) for c in D});return
        c=min(u,key=lambda c:len(D[c]))
        for w in D[c]:go({**D,c:{w}},O)
    go(D,O)
    for s in S:
        I={v:k for k,v in s.items()};m='';b=''
        for ch in T['encoded']:
            b+=ch
            if b in I:m+=I[b];b=''
        if zlib.crc32(m.encode())==T['crc32']:return m+'|'+','.join(s[c] for c in sy)
@reg('Eight-Lane Stegogram')
def f(q):
    d=J(q);pr=d['probes'];mp=[max((sum((x>>p&1)^(y>>k&1)^m^1 for x,y in pr),p,m) for p in range(8) for m in(0,1)) for k in range(8)];ns=[]
    for w in d['channel']:
        x=sum(((w>>k&1)^m)<<p for k,(_,p,m) in enumerate(mp));b=[0]+[x>>i&1 for i in range(7)];s=0
        for i in range(1,8):s^=i*b[i]
        if s:b[s]^=1
        ns.append(b[3]*8+b[5]*4+b[6]*2+b[7])
    return ck(d,bytes(ns[i]*16+ns[i+1] for i in range(0,len(ns),2)))
def bitaff(tr,W,maxe):return [noisy([(x|1<<W,y>>k&1) for x,y in tr],W+1,maxe)[0] for k in range(W)]
def bitinv(R,y,W):return gf2([(R[k]&((1<<W)-1),(y>>k&1)^(R[k]>>W)) for k in range(W)],W)
@reg('Binary Lattice')
def f(q):
    d=J(q);W=d['width'];R=bitaff(d['traces'],W,d['max_faults_per_output_bit']);return ','.join('%05x'%bitinv(R,y,W) for y in d['capture'])
@reg('Affine Transport')
def f(q):
    c=FILE(q,'capture.bin');j=FILE(q,'card.json');a,b=max(((a,b) for a in range(1,256,2) for b in range(256)),key=lambda t:sum((t[0]*x+t[1])%256==y for x,y in j['calibration']))
    iv=pow(a,-1,256);h=j['initial_feedback'];p=[]
    for y in c:p.append((iv*(y-b)%256)^h);h=y
    p=bytes(p);assert sha(p)==j['archive_sha256'];n,o=map(int,re.search(r'the (\d+) ASCII bytes at zero-based offset (\d+)',q['specification']).groups());return p[o:o+n]
@reg('Projection Calc')
def f(q):
    from ortools.sat.python import cp_model
    d=J(q);W,H=d['width'],d['height'];m=cp_model.CpModel();x=[m.NewIntVar(0,d['max_cell'],f'x{i}') for i in range(W*H)];bs=[]
    for r in range(H):m.Add(sum(x[r*W:r*W+W])==d['row_totals'][r])
    for k in range(W):m.Add(sum(x[k::W])==d['column_totals'][k])
    for z in d['measurements']:
        b=m.NewBoolVar(z['id']);e=sum(a*v for a,v in zip(z['mask'],x));m.Add(e==z['reading']).OnlyEnforceIf(b.Not());m.Add(e!=z['reading']).OnlyEnforceIf(b);bs.append(b)
    m.Add(sum(bs)==d['faults']);s=cp_model.CpSolver();s.parameters.num_workers=4;s.parameters.max_time_in_seconds=400;st=s.StatusName(s.Solve(m));assert st in('OPTIMAL','FEASIBLE'),st
    return ''.join(str(s.Value(v)) for v in x)+'|'+','.join(sorted(z['id'] for z,b in zip(d['measurements'],bs) if s.Value(b)))
@reg('Exponent Ledger')
def f(q):
    d=J(q);P=d['p'];g=d['calibration'][0][0];T={};v=1
    for i in range(P-1):T[v]=i;v=v*g%P
    ks=[T[y] for _,y in d['calibration']];return ck(d,''.join(chr(pow(c,pow(ks[j%len(ks)],-1,P-1),P)) for j,c in enumerate(d['target'])))
@reg('Rotated Bit Bus')
def f(q):
    d=J(q);mp=[max((sum((x>>p&1)^(y>>k&1)^m^1 for x,y in d['probes']),p,m) for p in range(32) for m in(0,1)) for k in range(32)]
    return ck(d,b''.join(sum(((w>>k&1)^m)<<p for k,(_,p,m) in enumerate(mp)).to_bytes(4,'little') for w in d['target']))
@reg('Textile Codec')
def f(q):
    card=FILE(q,'card.json');cal=FILE(q,'calibration.json');T=[None]*len(cal['witnesses']);B={}
    for w in cal['witnesses']:T[w['index']]=Counter(w['observations']).most_common(1)[0][0]
    for o in q['observations']:
        if 'base64' not in o:continue
        b=base64.b64decode(o['base64']);crc,n,tag=struct.unpack('>IHB',b[:7]);r=b[7:]
        if len(r)%2 or n>500:continue
        t=T[:];out=[];bad=0
        for c,i in zip(r[::2],r[1::2]):
            if c==0 or i>=len(t):bad=1;break
            ch=t.pop(i);t.insert(0,ch);out.append(ch)
            if c>1:out+=[t[0]]*0
            for _ in range(c-1):ch=t.pop(i);t.insert(0,ch);out.append(ch)
            if len(out)>n:break
        if bad or len(out)!=n:continue
        od=sorted(range(n),key=lambda i:out[i])
        for p in range(n):
            x=p;s=[]
            for _ in range(n):x=od[x];s.append(out[x])
            s=bytes(s)
            if zlib.crc32(s)==crc:B.setdefault(int(s[:2]),set()).add((s,tag,crc))
    prev=0;P=[]
    for i in range(card['parts']):
        c=[k for k in B[i] if k[1]==prev];assert len({k[0] for k in c})==1,(i,c);P.append(c[0][0]);prev=c[0][2]&255
    assert zlib.crc32(P[-1])==card['terminal_crc32'];return b''.join(p[3:] for p in P)
@reg('Archive of Echoes: Broken Directory')
def f(q):
    card=FILE(q,'card.json');N=card['blocks'];C=set()
    for o in q['observations']:
        if 'base64' not in o:continue
        b=base64.b64decode(o['base64'])
        for rev in 'AB':
            if rev=='A':tag,od,ln,crc=struct.unpack('<BBHI',b[:8])
            else:crc,od,tag,ln=struct.unpack('>IBBH',b[:8])
            w=(tag^(od*29))&255;y=bytes(v^w for v in b[8:])
            if len(y)%2:continue
            d=bytearray()
            for i in range(0,len(y),2):
                c,v=(y[i],y[i+1]) if rev=='A' else (y[i+1],y[i])
                if c==0:break
                d+=bytes([v])*c
            else:
                p=0;r=bytearray()
                for v in d:p^=v;r.append(p)
                if zlib.crc32(r)==crc:C.add((od,tag,crc,bytes(r)))
    idx=defaultdict(list)
    for c in C:idx[(c[0],c[2]&255)].append(c)
    def back(pos,cur,ch):
        if pos==0:
            m=b''.join(ch);return m if cur[1]==0 and sha(m)==card['archive_sha256'] else None
        for c in idx[((pos-1)%8,cur[1])]:
            r=back(pos-1,c,[c[3]]+ch)
            if r:return r
    for t in C:
        if t[2]==card['terminal_crc32'] and t[0]==(N-1)%8:
            r=back(N-1,t,[t[3]])
            if r:return r
@reg('Parity-Coupled Permutation')
def f(q):
    d=J(q);R=bitaff(d['probes'],32,5);return ck(d,b''.join(bitinv(R,y,32).to_bytes(4,'little') for y in d['target']))
@reg('Latent Channel')
def f(q):
    d=J(q);T=d['transition_cost'];Em=d['emission_cost'];S=len(d['states']);b={d['start']:(0,())}
    for o in d['observations']:b={j:min((c+T[i][j]+Em[j][o],p+(j,)) for i,(c,p) in b.items()) for j in range(S)}
    c,p=b[d['terminal']];return f"{c}|{''.join(d['states'][i] for i in p)}"
@reg('Feedback Alphabet')
def f(q):
    d=J(q);p=251
    for P in range(5,11):
        for a in range(p):
            cl=[Counter() for _ in range(P)];st=Counter()
            for m,c in d['probes']:
                st[(c[0]-m[0])%p]+=1
                for i in range(1,len(m)):cl[i%P][(c[i]-m[i]-a*c[i-1])%p]+=1
            if sum(x.most_common(1)[0][1] for x in cl)>=sum(sum(x.values()) for x in cl)-4:
                k=[x.most_common(1)[0][0] for x in cl];s=st.most_common(1)[0][0];t=d['target'];m=bytes([(t[0]-s)%p]+[(t[i]-k[i%P]-a*t[i-1])%p for i in range(1,len(t))])
                if sha(m)==d['answer_sha256']:return m
@reg('Column Cipher')
def f(q):
    d=J(q);w=7;bl=[(p[i:i+w],c[i:i+w]) for p,c in d['probes'] for i in range(0,len(p),w)];pm=[];S={}
    for j in range(w):
        for p in range(w):
            mp={}
            if all(mp.setdefault(x[p],y[j])==y[j] for x,y in bl):pm.append(p);S.update(mp)
    I={v:k for k,v in S.items()};o=''
    for i in range(0,len(d['target']),w):
        b=['?']*w
        for j in range(w):b[pm[j]]=I.get(d['target'][i+j],'?')
        o+=''.join(b)
    return ck(d,o[:d['length']])
@reg('Prism Matrix')
def f(q):
    d=FILE(q,'calibration.json');c=FILE(q,'capture.json');P=d['modulus'];w=6
    pm=Counter(tuple(l['canonical'].index(e) if e in l['canonical'] else -1 for e in l['exported']) for l in d['channel_labels']).most_common(1)[0][0]
    def can(e):
        r=[0]*w
        for j,p in enumerate(pm):r[p]=e[j]
        return r
    S=[(s['id'],s['stimulus']+[1],can(s['exported'])) for s in d['samples']]
    while 1:
        t=random.sample(S,w+1);X=msolve([a[1] for a in t],[a[2] for a in t],P)
        if X:
            bad=[i for i,a,b in S if [sum(a[i]*X[i][k] for i in range(w+1))%P for k in range(w)]!=b]
            if len(bad)<=d['sample_faults']:break
    Mt=[[X[i][k] for i in range(w)] for k in range(w)];prev=c['initial_feedback'];m=''
    for b in c['blocks']:
        y=can(b);x=[v[0] for v in msolve(Mt,[[(y[k]-X[w][k])%P] for k in range(w)],P)];m+=''.join(c['alphabet'][(u-v)%P] for u,v in zip(x,prev));prev=y
    assert zlib.crc32(m.encode())==c['crc32'];return m+'|'+','.join(sorted(bad))
@reg('Root Register')
def f(q):
    d=J(q);p=d['p'];x=np.arange(p,dtype=np.int64);v=np.zeros(p,dtype=np.int64)
    for a in d['coefficients'][::-1]:v=(v*x+a)%p
    return ck(d,','.join(map(str,np.nonzero(v==0)[0])))
@reg('Anonymous Erasure Rows')
def f(q):
    d=J(q);P=d['p'];L=dict(map(tuple,d['lane_calibration']));S=defaultdict(list);A=b''
    for s,l,y in d['packets']:S[s].append((L[l],y))
    for s in sorted(S):A+=bytes(v[0] for v in msolve([[pow(x,i,P) for i in range(6)] for x,y in S[s]],[[y] for x,y in S[s]],P))
    return ck(d,A)
@reg('Phase Mesh')
def f(q):
    d=J(q);p=d['modulus'];D={};n=d['nodes'];r0,v0=d['anchor'];ph={r0:v0}
    for r in d['readings']:D[r['a'],r['b']]=r['delta'];D[r['b'],r['a']]=-r['delta']%p
    for b in n:
        if b!=r0:ph[b]=(v0+Counter([(D[r0,k]+D[k,b])%p for k in n if k not in(r0,b)]+[D[r0,b]]).most_common(1)[0][0])%p
    for _ in range(5):
        for b in n:
            if b!=r0:ph[b]=Counter((ph[k]+D[k,b])%p for k in n if k!=b).most_common(1)[0][0]
    bad=sorted(r['id'] for r in d['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p);assert len(bad)==d['faults'];return ','.join(str(ph[k]) for k in n)+'|'+','.join(bad)
@reg('Carry Cipher')
def f(q):
    d=J(q);P=257;inv=lambda a:pow(a,-1,P);print(q['specification'][:150])
    for a in range(1,P):
        x,y=d['probes'][0];c0=(y[0]-a*x[0])%P;b=(3*c0+a*x[1]+5*x[0]+y[0]-y[1])*inv(2)%P;S0=(c0-b)%P
        def enc(xs):
            S=S0;o=[]
            for v in xs:w=(a*v+b+S)%P;S=(3*S+5*v+w)%P;o.append(w)
            return o
        if all(enc(x)==y for x,y in d['probes']):
            S=S0;m=[]
            for w in d['target']:v=(w-b-S)*inv(a)%P;S=(3*S+5*v+w)%P;m.append(v)
            return ck(d,bytes(m))
