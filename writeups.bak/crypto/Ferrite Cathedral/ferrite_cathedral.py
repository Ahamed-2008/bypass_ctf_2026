#!/usr/bin/env python3
"""
Ferrite Cathedral (BYPASS CTF) - full solver

Usage:  python3 ferrite_cathedral.py Ferrite_Cathedral.json
Needs:  Python 3.8+, numpy
Runtime: about 2 minutes.

Stage 1 recovers the DISPATCH key from bench/streams.
Stage 2 decrypts the 61-entry archive chain, solving two puzzles per folio;
entry 61 holds the flag.
"""
import sys,json,random,hashlib,itertools,zlib,struct,ast,base64


# ===== ff helpers =====
import random,hashlib,itertools
def solve(M,b,p):
    """Solve M x = b mod p; return one solution or None (least squares not). Handles overdetermined consistent."""
    n=len(M[0]);A=[row[:]+[bb] for row,bb in zip(M,b)];r=0;piv=[]
    for c in range(n):
        pr=next((i for i in range(r,len(A)) if A[i][c]%p),None)
        if pr is None: continue
        A[r],A[pr]=A[pr],A[r];iv=pow(A[r][c],p-2,p)
        A[r]=[v*iv%p for v in A[r]]
        for i in range(len(A)):
            if i!=r and A[i][c]%p:
                f=A[i][c];A[i]=[(a-f*bq)%p for a,bq in zip(A[i],A[r])]
        piv.append(c);r+=1
    for i in range(r,len(A)):
        if A[i][n]%p: return None
    x=[0]*n
    for i,c in enumerate(piv): x[c]=A[i][n]
    return x
def rank(M,p):
    A=[row[:] for row in M];r=0
    for c in range(len(A[0])):
        pr=next((i for i in range(r,len(A)) if A[i][c]%p),None)
        if pr is None: continue
        A[r],A[pr]=A[pr],A[r];iv=pow(A[r][c],p-2,p);A[r]=[v*iv%p for v in A[r]]
        for i in range(len(A)):
            if i!=r and A[i][c]%p:
                f=A[i][c];A[i]=[(a-f*bq)%p for a,bq in zip(A[i],A[r])]
        r+=1
    return r
def ev(c,x,p):
    r=0
    for a in reversed(c): r=(r*x+a)%p
    return r
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()


# ===== rat helpers =====
def rational(j):
    p=j['prime'];dn=j['numerator_degree'];dd=j['denominator_degree'];rows=j['rows'];F=j['faults']
    need=dn+1+dd
    best=None
    for it in range(20000):
        sub=random.sample(rows,need)
        M=[[pow(x,k,p) for k in range(dn+1)]+[(-y*pow(x,k,p))%p for k in range(dd)] for x,y in sub]
        b=[y*pow(x,dd,p)%p for x,y in sub]
        s=solve(M,b,p)
        if s is None: continue
        N=s[:dn+1];D=s[dn+1:]+[1]
        bad=[x for x,y in rows if ev(D,x,p)==0 or ev(N,x,p)*pow(ev(D,x,p),p-2,p)%p!=y]
        if len(bad)==F: return N,D,sorted(bad)
        if best is None or len(bad)<len(best[2]): best=(N,D,sorted(bad))
    return best
def fmt(N,D,bad): return ','.join(map(str,N))+'|'+','.join(map(str,D))+'|'+','.join(map(str,bad))


# ===== press helpers =====
from fractions import Fraction as Fr
import zlib
def press(j):
    al=j['alphabet'];w=j['weights'];W=sum(w);T=Fr(int(j['tag_hex'],16),2**j['denominator_power'])
    lo=Fr(0);wd=Fr(1);out=''
    cum=[0]
    for x in w: cum.append(cum[-1]+x)
    for _ in range(j['length']):
        pos=(T-lo)/wd*W
        k=max(i for i in range(len(w)) if cum[i]<=pos)
        out+=al[k];lo+=wd*Fr(cum[k],W);wd*=Fr(w[k],W)
    assert zlib.crc32(out.encode())==j['crc32'],'crc'
    return out


# ===== mirrors helpers =====
def isprime(n):
    if n<2: return False
    i=2
    while i*i<=n:
        if n%i==0: return False
        i+=1
    return True
def interp(pts,p):
    n=len(pts); M=[[pow(x,k,p) for k in range(n)] for x,_ in pts]
    return solve(M,[y for _,y in pts],p)
def ransac(pts,deg,p,iters=3000,target=None):
    best=(None,[])
    for _ in range(iters):
        sub=random.sample(pts,deg+1);c=interp(sub,p)
        if c is None: continue
        ok=[i for i,(x,y) in enumerate(pts) if ev(c,x,p)==y]
        if len(ok)>len(best[1]): best=(c,ok)
        if target and len(ok)>=target: break
    return best
def sqrt_mod(a,p):
    a%=p
    if a==0: return 0
    if pow(a,(p-1)//2,p)!=1: return None
    q,s=p-1,0
    while q%2==0: q//=2;s+=1
    z=2
    while pow(z,(p-1)//2,p)!=p-1: z+=1
    m,c,t,r=s,pow(z,q,p),pow(a,q,p),pow(a,(q+1)//2,p)
    while t!=1:
        i=0;tt=t
        while tt!=1: tt=tt*tt%p;i+=1
        b=pow(c,1<<(m-i-1),p);m=i;c=b*b%p;t=t*c%p;r=r*b%p
    return r
def pmul(a,b,p):
    r=[0]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b): r[i+j]=(r[i+j]+x*y)%p
    return r
def psqrt(D,p):
    while D and D[-1]==0: D=D[:-1]
    n=(len(D)-1)//2;R=[0]*(n+1);R[n]=sqrt_mod(D[-1],p)
    for k in range(n-1,-1,-1):
        idx=n+k;s=0
        for i in range(n+1):
            jj=idx-i
            if 0<=jj<=n and i!=k and jj!=k: s+=R[i]*R[jj]
        R[k]=(D[idx]-s)*pow(2*R[n],p-2,p)%p
    assert pmul(R,R,p)==D
    return R
def find_prime(tests,faults,lo,hi):
    for p in range(lo,hi+1):
        if not isprime(p): continue
        if sum((a*b+c)%p==r for a,b,c,r in tests)==len(tests)-faults: return p
def mirrors(bench,mir):
    lo,hi=bench['prime_interval'];p=find_prime(bench['register_tests'],bench['register_faults'],lo,hi)
    (g0,b0),ok=ransac(bench['tag_calibration'],1,p,500,len(bench['tag_calibration'])-bench['tag_faults'])
    assert len(ok)==len(bench['tag_calibration'])-bench['tag_faults']
    gain,bias=b0,g0  # tag = bias + gain*x
    deg=mir['degree'];ig=pow(gain,p-2,p)
    pts=[((r['tag']-bias)*ig%p,r['pair']) for r in mir['rows']]
    S,okS=ransac([(x,(a+b)%p) for x,(a,b) in pts],deg,p,5000,len(pts)-mir['corrupted_pairs'])
    good=[pts[i] for i in okS]
    Pr=interp([(x,a*b%p) for x,(a,b) in good[:2*deg+1]],p)
    assert all(ev(Pr,x,p)==a*b%p for x,(a,b) in good)
    D=[(u-4*v)%p for u,v in zip(pmul(S,S,p),Pr)];R=psqrt(D,p)
    A=[(s+r)*pow(2,p-2,p)%p for s,r in zip(S,R)];B=[(s-r)*pow(2,p-2,p)%p for s,r in zip(S,R)]
    A,B=sorted([A,B])
    bad=sorted(pts[i][0] for i in range(len(pts)) if i not in okS)
    assert len(bad)==mir['corrupted_pairs']
    return f"{p},{gain},{bias}|"+','.join(map(str,A))+'|'+','.join(map(str,B))+'|'+','.join(map(str,bad))


# ===== puzzle solvers (one per record type) =====
REG={};NAMES=[];SPEC=''
def reg(name):
    def d(f): REG[name]=f;return f
    return d
reg('Rational Refraction')(lambda j:fmt(*rational(j)))
reg('Field of Mirrors')(mirrors)
reg('Fractional Press')(press)
@reg('Circular Multiplication')
def circ(j):
    p=j['p'];n=len(j['probes'][0][0]);M=[];b=[]
    for x,y in j['probes']:
        for i in range(n): M.append([x[(i-jj)%n] for jj in range(n)]);b.append(y[i])
    k=solve(M,b,p);C=[[k[(i-jj)%n] for jj in range(n)] for i in range(n)];msg=[]
    for y in j['target']: msg+=solve(C,y,p)
    return bytes(msg).rstrip(b'\0').decode()
import itertools
OPS=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX']
def vm_step(r,op,a,b):
    if op=='XOR': r[a]^=b
    elif op=='ADD': r[a]=(r[a]+b)&255
    elif op=='ROL': s=b%8;r[a]=((r[a]<<s)|(r[a]>>(8-s)))&255
    elif op=='SWAP': r[a],r[b]=r[b],r[a]
    elif op=='MIX': r[a]=(r[a]+r[b])&255
    elif op=='MUL': r[a]=(r[a]*(b|1))&255
    elif op=='XORMIX': r[a]^=r[b]
def vm_inv(r,op,a,b):
    if op=='XOR': r[a]^=b
    elif op=='ADD': r[a]=(r[a]-b)&255
    elif op=='ROL': s=b%8;r[a]=((r[a]>>s)|(r[a]<<(8-s)))&255
    elif op=='SWAP': r[a],r[b]=r[b],r[a]
    elif op=='MIX': r[a]=(r[a]-r[b])&255
    elif op=='MUL': r[a]=(r[a]*pow(b|1,-1,256))&255
    elif op=='XORMIX': r[a]^=r[b]
def match_perm(cands):
    # cands: list of sets per slot; find perfect matching
    n=len(cands);match={}
    def try_(s,seen):
        for c in cands[s]:
            if c in seen: continue
            seen.add(c)
            if c not in match or try_(match[c],seen): match[c]=s;return True
        return False
    for s in range(n):
        if not try_(s,set()): return None
    perm=[None]*n
    for c,s in match.items(): perm[s]=c
    return perm
@reg('Clockwork Oracle: Scrambled Register Bus')
def clockwork(cal,prog):
    R=cal['registers'];T=cal['compound_traces']
    codes=sorted({i[0] for t in T for i in t['instructions']}|{i[0] for i in prog['instructions']})
    assert len(codes)==7
    # operand constraints
    allins=[i for t in T for i in t['instructions']]+prog['instructions']
    rr_ok={c:all(b<R and b!=a for o,a,b in allins if o==c) for c in codes}
    sols=[]
    for perm in itertools.permutations(OPS):
        m=dict(zip(codes,perm))
        if any(m[c] in('SWAP','MIX','XORMIX') and not rr_ok[c] for c in codes): continue
        cands=[set(range(R)) for _ in range(R)]
        for t in T:
            r=list(bytes.fromhex(t['before']))
            for o,a,b in t['instructions']: vm_step(r,m[o],a,b)
            e=bytes.fromhex(t['exported_after'])
            for s in range(R):
                cands[s]&={i for i in range(R) if r[i]==e[s]}
            if any(not c for c in cands): break
        else:
            P=match_perm(cands)
            if P: sols.append((m,P,cands))
    assert len(sols)==1,len(sols)
    m,P,cands=sols[0]
    assert all(len(c)==1 for c in cands),'ambiguous perm'
    e=bytes.fromhex(prog['exported_terminal']);r=[0]*R
    for s in range(R): r[P[s]]=e[s]
    for o,a,b in reversed(prog['instructions']): vm_inv(r,m[o],a,b)
    return bytes(r).hex()+'|'+','.join(map(str,P))+'|'+','.join(f'{c}:{m[c]}' for c in codes)
@reg('Interference Spectrum')
def spectrum(j):
    C=j['costs'];n=len(C);k=len(C[0]);adj=[set() for _ in range(n)]
    for a,b in j['edges']: adj[a].add(b);adj[b].add(a)
    suf=[0]*(n+1)
    for v in range(n-1,-1,-1): suf[v]=suf[v+1]+min(C[v])
    best=[10**18,None];col=[None]*n
    sys.setrecursionlimit(10000)
    def dfs(v,cost):
        if cost+suf[v]>=best[0]: 
            if not(cost+suf[v]==best[0] and best[1] is None): return
        if v==n:
            if cost<best[0]: best[0]=cost;best[1]=col[:]
            return
        for c in range(k):
            if any(col[u]==c for u in adj[v] if u<v): continue
            col[v]=c;dfs(v+1,cost+C[v][c])
        col[v]=None
    dfs(0,0)
    return f"{best[0]}|"+''.join(map(str,best[1]))
import zlib
def gf2_solve(rows,n):
    # rows: list of (mask,bit). returns particular solution mask and nullspace basis masks
    piv={}
    for m,b in rows:
        for c,(pm,pb) in piv.items():
            if m>>c&1: m^=pm;b^=pb
        if m==0:
            assert b==0,'inconsistent';continue
        c=m.bit_length()-1
        for cc in list(piv):
            pm,pb=piv[cc]
            if pm>>c&1: piv[cc]=(pm^m,pb^b)
        piv[c]=(m,b)
    x=0
    for c,(m,b) in piv.items():
        if b: x|=1<<c
    free=[i for i in range(n) if i not in piv];basis=[]
    for f in free:
        v=1<<f
        for c,(m,b) in piv.items():
            if m>>f&1: v|=1<<c
        basis.append(v)
    return x,basis
@reg('Unwritten Parities')
def parities(j):
    w=j['width'];n=w*j.get('height',w);rows=[]
    for k,v in j['known'].items(): rows.append((1<<int(k),v))
    for p in j['parities']:
        m=0
        for c in p['cells']: m^=1<<c
        rows.append((m,p['parity']))
    x,basis=gf2_solve(rows,n)
    sols=[]
    for combo in range(1<<len(basis)):
        y=x
        for i,bv in enumerate(basis):
            if combo>>i&1: y^=bv
        s=''.join(str(y>>i&1) for i in range(n))
        ck=j.get('crc32',j.get('checksum'))
        if ck is None or zlib.crc32(s.encode())==ck: sols.append(s)
    assert len(sols)==1,(len(sols),len(basis))
    return sols[0]
import hashlib
@reg('Affine Transport')
def affine_transport(cap,card):
    cal=card['calibration'];F=card['faults'];best=None
    for m in range(1,256,2):
        for b in range(256):
            k=sum((m*x+b)&255==y for x,y in cal)
            if k==len(cal)-F: best=(m,b)
    m,b=best;mi=pow(m,-1,256);out=[];prev=card['initial_feedback']
    for c in cap:
        out.append(((c-b)*mi&255)^prev);prev=c
    out=bytes(out);assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
interp_p=interp
@reg('Stripe Morgue')
def stripe(card,*shards):
    p=card['field'];deg=card['degree'];tb=card['classification_tag_bytes'];nc=card['value_columns']
    groups={}
    for name,b in zip(NAMES[1:],shards):
        sid=name.split('/')[-1].rsplit('.',1)[0]
        tag=b[:tb].decode();x=b[tb];vals=[int.from_bytes(b[tb+1+2*i:tb+3+2*i],'big') for i in range(nc)]
        groups.setdefault(tag,[]).append((sid,x,vals))
    chunks={};bad=[]
    for tag,sh in groups.items():
        found=None
        for rm in itertools.combinations(range(len(sh)),card['corrupt_per_group']):
            keep=[s for i,s in enumerate(sh) if i not in rm];coefs=[]
            okall=True
            for col in range(nc):
                pts=[(s[1],s[2][col]) for s in keep];c=interp_p(pts[:deg+1],p)
                if c is None or any(ev(c,x,p)!=y for x,y in pts): okall=False;break
                coefs.append(c)
            if okall: found=(rm,coefs);break
        rm,coefs=found;bad+=[sh[i][0] for i in rm]
        data=bytes(coefs[col][k] for k in range(deg+1) for col in range(nc))
        idx=data[0];L=data[1];txt=data[2:2+L];crc=int.from_bytes(data[2+L:6+L],'big')
        assert zlib.crc32(data[:2+L])==crc,('crc',tag)
        chunks[idx]=txt.decode()
    return ''.join(chunks[i] for i in sorted(chunks))+'|'+','.join(sorted(bad))
@reg('Coupled Placement')
def placement(j):
    D=j['distance'];C=j['placement'];I=j['interaction'];n=len(C)
    INF=float('inf');best=[INF,None,0];asg=[-1]*n;used=[False]*n
    order=sorted(range(n),key=lambda i:sum(c is not None for c in C[i]))
    def lb(k):
        s=0
        for t in range(k,n):
            i=order[t];m=min((C[i][s_] for s_ in range(n) if not used[s_] and C[i][s_] is not None),default=None)
            if m is None: return INF
            s+=m
        return s
    def dfs(k,cost):
        if cost+lb(k)>best[0]: return
        if k==n:
            if cost<best[0]: best[0]=cost;best[1]=asg[:];best[2]=1
            elif cost==best[0]: best[2]+=1
            return
        i=order[k]
        for s in range(n):
            if used[s] or C[i][s] is None: continue
            add=C[i][s]+sum(I[i][order[t]]*D[s][asg[order[t]]] for t in range(k))
            used[s]=True;asg[i]=s;dfs(k+1,cost+add);used[s]=False;asg[i]=-1
    dfs(0,0)
    assert best[2]==1,best
    return ','.join(map(str,best[1]))+'|'+str(best[0])
def _cells(x,w): return [(x>>i)&1 for i in range(w)]
def _int(c): return sum(b<<i for i,b in enumerate(c))
def _F(c,rule,w): return [(rule>>(4*c[(i-1)%w]+2*c[i]+c[(i+1)%w]))&1 for i in range(w)]
@reg('Reversible Loom')
def loom(j):
    w=j['width'];sols=[]
    for rule in range(256):
        for k in range(w):
            for conv in (0,1):
                ok=True
                for cal in j['calibration']:
                    A,B=_cells(cal['initial'][0],w),_cells(cal['initial'][1],w)
                    for _ in range(cal['steps']): A,B=B,[a^f for a,f in zip(A,_F(B,rule,w))]
                    rot=(lambda c:[c[(i+k)%w] for i in range(w)]) if conv==0 else (lambda c:[c[(i-k)%w] for i in range(w)])
                    if [_int(rot(A)),_int(rot(B))]!=cal['exported']: ok=False;break
                if ok: sols.append((rule,k,conv))
    assert sols,'none'
    rule,k,conv=sols[0]
    E=[_cells(x,w) for x in j['exported_terminal']]
    unrot=(lambda c:[c[(i-k)%w] for i in range(w)]) if conv==0 else (lambda c:[c[(i+k)%w] for i in range(w)])
    A,B=unrot(E[0]),unrot(E[1])
    for _ in range(j['main_steps']): A,B=[b^f for b,f in zip(B,_F(A,rule,w))],A
    kk=k if conv==1 else (w-k)%w
    return f"{rule},{kk},{_int(A)},{_int(B)}"
@reg('Serial Operators')
def serial_ops(j):
    p=j['p'];by={}
    for L,x,y in j['probes']: by.setdefault(L,[]).append((x,y))
    f={}
    for L,pts in by.items():
        (x1,y1),(x2,y2)=pts[:2];a=(y1-y2)*pow(x1-x2,p-2,p)%p;b=(y1-a*x1)%p
        assert all((a*x+b)%p==y for x,y in pts);f[L]=(a,b)
    v=j['terminal']
    for L in reversed(j['program']): a,b=f[L];v=(v-b)*pow(a,p-2,p)%p
    return str(v)
def crt(rs,ms):
    x,M=0,1
    for r,m in zip(rs,ms):
        t=((r-x)*pow(M,-1,m))%m;x+=M*t;M*=m
    return x%M,M
@reg('Residue Mirror')
def residue_mirror(j):
    rs=[];ms=[]
    for p,S,P_,a,b,qt,ct in j['rows']:
        c=[v for v in range(p) if (v*v-S*v+P_)%p==0 and (a*v*v+b*v)%p==qt and (v**3+3*v+5)%p==ct]
        assert len(c)==1,(p,c);rs.append(c[0]);ms.append(p)
    return str(crt(rs,ms)[0])
@reg('Unglossed Register')
def unglossed(lex,ins):
    lo,hi=lex['minimum_lexeme_length'],lex['maximum_lexeme_length'];ex=[(e['gloss'],e['encoded']) for e in lex['examples']]
    def splits(g,e,D):
        out=[]
        def rec(i,pos,cur):
            if i==len(g):
                if pos==len(e): out.append(dict(cur))
                return
            s=g[i]
            for L in range(lo,hi+1):
                piece=e[pos:pos+L]
                if len(piece)<L: break
                if s in cur and cur[s]!=piece: continue
                if s not in cur and piece in cur.values(): continue
                nc=dict(cur);nc[s]=piece;rec(i+1,pos+L,nc)
        rec(0,0,{k:v for k,v in D.items() if k in g})
        return out
    def solve_(D):
        changed=True
        while changed:
            changed=False
            for g,e in ex:
                ss=splits(g,e,D)
                ss=[s for s in ss if all(v not in [D[k] for k in D if k!=kk] for kk,v in s.items())]
                if not ss: return None
                if len(ss)==1:
                    for k,v in ss[0].items():
                        if k not in D: D[k]=v;changed=True
        # branch
        for g,e in ex:
            ss=splits(g,e,D)
            if len(ss)>1:
                for s in ss:
                    D2=dict(D);D2.update(s);r=solve_(D2)
                    if r: return r
                return None
        return D
    D=solve_({})
    inv={v:k for k,v in D.items()};enc=ins['encoded'];out='';i=0
    while i<len(enc):
        for L in range(lo,hi+1):
            if enc[i:i+L] in inv: out+=inv[enc[i:i+L]];i+=L;break
        else: raise Exception('decode')
    assert len(out)==ins['symbol_count'] and zlib.crc32(out.encode())==ins['crc32']
    return out+'|'+','.join(D[s] for s in lex['symbols'])
from collections import Counter
@reg('Feedback Alphabet')
def feedback_alpha(j):
    q=251;best=None
    for a in range(q):
        for per in range(5,11):
            cls={}
            for m,c in j['probes']:
                for i in range(len(c)):
                    key=('z',) if i==0 else i%per
                    v=(c[i]-m[i]-(a*c[i-1] if i else 0))%q
                    cls.setdefault(key,[]).append(v)
            mism=0;mode={}
            for k,vs in cls.items():
                v,cnt=Counter(vs).most_common(1)[0];mode[k]=v;mism+=len(vs)-cnt
            if best is None or mism<best[0]: best=(mism,a,per,mode)
    mism,a,per,mode=best;t=j['target'];out=[]
    for i in range(len(t)):
        if i==0: out.append((t[0]-mode[('z',)])%q)
        else: out.append((t[i]-mode[i%per]-a*t[i-1])%q)
    return bytes(out).rstrip(b'\0').decode()
import base64 as _b64
@reg('Reordered Alphabet')
def reordered(card,recs):
    al=card['canonical_alphabet'];mp={}
    for e in card['examples']:
        std=_b64.b32encode(bytes.fromhex(e['raw'])).decode().rstrip('=')
        for a,b in zip(e['encoded'],std):
            assert mp.get(a,b)==b;mp[a]=b
    good={}
    for r in recs:
        if zlib.crc32(r['content'].encode())==r['crc32']: good[r['order']]=r['content']
    s=''.join(good[i] for i in sorted(good));t=''.join(mp[ch] for ch in s)
    t+='='*((-len(t))%8);out=_b64.b32decode(t)
    assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
@reg('Carry Cipher')
def carry(j):
    p=j['p'];pr=j['probes'];sol=None
    x0,y0=pr[0][0][0],pr[0][1][0]
    for a in range(1,p):
        for S0 in range(p):
            b=(y0-a*x0-S0)%p
            if b==0: continue
            ok=True
            for xs,ys in pr:
                S=S0
                for x,y in zip(xs,ys):
                    if (a*x+b+S)%p!=y: ok=False;break
                    S=(3*S+5*x+y)%p
                if not ok: break
            if ok: sol=(a,b,S0)
    a,b,S=sol;ia=pow(a,p-2,p);out=[]
    for y in j['target']:
        x=(y-b-S)*ia%p;out.append(x);S=(3*S+5*x+y)%p
    return bytes(out).rstrip(b'\0').decode()
@reg('State Echo')
def state_echo(ct,rec):
    S=ct['states'];I=ct['input_symbols'];tr=ct['traces']
    O={};T={}
    for t in tr: O[(t['start'],t['inputs'][0])]=t['outputs'][0]
    missing=[(s,i) for s in S for i in I if (s,i) not in O]
    def walk(t):
        s=t['start']
        for k,ch in enumerate(t['inputs']):
            if k>=2 or (k==1 and False):
                pass
            if (s,ch) in O and k!=1 and O[(s,ch)]!=t['outputs'][k]: return 'bad',None
            if (s,ch) not in T: return 'unk',(s,ch,k)
            s=T[(s,ch)]
        return ('ok' if s==t['end'] else 'bad'),None
    sys.setrecursionlimit(100000)
    def dfs():
        unk=None
        for t in tr:
            st,info=walk(t)
            if st=='bad': return False
            if st=='unk' and unk is None: unk=(info,t)
        if unk is None: return True
        (s,ch,k),t=unk
        nxt=t['inputs'][k+1] if k+1<len(t['inputs']) else None
        for c in S:
            if nxt is not None and k+1!=1 and (c,nxt) in O and O[(c,nxt)]!=t['outputs'][k+1]: continue
            if nxt is None and c!=t['end']: continue
            T[(s,ch)]=c
            if dfs(): return True
            del T[(s,ch)]
        return False
    assert not missing,missing
    assert dfs()
    assert len(T)==len(S)*len(I),len(T)
    s=rec['initial'];out=''
    for b in rec['encoded']:
        ch=[i for i in I if O[(s,i)]==b];assert len(ch)==1;out+=ch[0];s=T[(s,ch[0])]
    assert s==rec['terminal'] and zlib.crc32(out.encode())==rec['crc32']
    tab='\n'.join(f"{s},{i},{O[(s,i)]},{T[(s,i)]}" for s in sorted(S) for i in I)
    return out+'|'+hashlib.sha256(tab.encode()).hexdigest()
@reg('Serpentine Film')
def serpentine(j):
    w=j['width'];img={}
    for y,px,m in j['rows']:
        mask=m^17;row=[v^mask for v in px]
        if y%2==1: row=row[::-1]
        img[y]=row
    flat=[v for y in sorted(img) for v in img[y]]
    return ''.join(j['alphabet'][flat[i]] for i in j['indices'])
@reg('Two Half-Rounds')
def half_rounds(j):
    for hiL in (True,False):
        sp=(lambda v:(v>>4,v&15)) if hiL else (lambda v:(v&15,v>>4))
        jn=(lambda L,R:(L<<4)|R) if hiL else (lambda L,R:(R<<4)|L)
        F={};G={};ok=True
        for a,b in j['probes']:
            L,R=sp(a);L2,R2=sp(b)
            if F.setdefault(R,L^L2)!=L^L2 or G.setdefault(L2,R^R2)!=R^R2: ok=False;break
        if not ok: continue
        try:
            out=[]
            for c in j['target']:
                L2,R2=sp(c);R=R2^G[L2];L=L2^F[R];out.append(jn(L,R))
            s=bytes(out).rstrip(b'\0').decode()
            if 'answer_sha256' not in j or hashlib.sha256(s.encode()).hexdigest()==j['answer_sha256']: return s
        except KeyError: pass
    raise Exception('half rounds')
@reg('Lane Permutation')
def lanes(card,*lanes_):
    w=card['width'];cal=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in card['calibration']]
    names=[n.split('/')[-1].split('.')[0] for n in NAMES[1:]];L={int(n):b for n,b in zip(names,lanes_)}
    pos={};mask={}
    for s in range(w):
        best=None
        for p in range(w):
            c=Counter(e[s]^o[p] for o,e in cal).most_common(1)[0]
            if best is None or c[1]>best[0]: best=(c[1],p,c[0])
        pos[s]=best[1];mask[s]=best[2]
    n=len(L[0]);out=bytearray()
    for i in range(n):
        word=[0]*w
        for s in range(w): word[pos[s]]=L[s][i]^mask[s]
        out+=bytes(word)
    out=bytes(out[:card['size']]);assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
ransac_p=ransac
@reg('Numbered Shares')
def numbered(j):
    p=j['p'];pts=[]
    for a,b,y in j['shares']:
        xs=[x for x in range(1,101) if (x*x+17*x+9)%p==a and (x**3+3*x)%p==b]
        if len(xs)==1: pts.append((xs[0],y))
    for _ in range(20):
        c,ok=ransac_p(pts,11,p,20000,len(pts)-9)
        s=','.join(map(str,c))
        if hashlib.sha256(s.encode()).hexdigest()==j.get('answer_sha256'): return s
    return s
from fractions import Fraction as _Fr
def _qsolve(M,b):
    n=len(M[0]);A=[[_Fr(v) for v in r]+[_Fr(bb)] for r,bb in zip(M,b)]
    for c in range(n):
        pr=next((i for i in range(c,n) if A[i][c]!=0),None)
        if pr is None: return None
        A[c],A[pr]=A[pr],A[c]
        for i in range(n):
            if i!=c and A[i][c]!=0:
                f=A[i][c]/A[c][c];A[i]=[a-f*bq for a,bq in zip(A[i],A[c])]
    return [A[i][n]/A[i][i] for i in range(n)]
@reg('Resonance Kernel')
def resonance(cal,ring):
    K=cal['kernel_length'];lo,hi=cal['coefficient_range'];blo,bhi=cal['bias_range'];tr=cal['trials']
    need=len(tr)-cal['faults'];found=None
    for _ in range(200000):
        sub=random.sample(tr,K)
        M=[x[1:]+[1] for x,y in sub];b=[y-x[0] for x,y in sub]
        s=_qsolve(M,b)
        if s is None or any(v.denominator!=1 for v in s): continue
        s=[int(v) for v in s];c=[1]+s[:-1];bias=s[-1]
        if not all(lo<=v<=hi for v in c) or not blo<=bias<=bhi: continue
        if sum(sum(ci*xi for ci,xi in zip(c,x))+bias==y for x,y in tr)>=need: found=(c,bias);break
    c,bias=found;h=ring['history_oldest_first'];Y=ring['samples'];n=len(Y);res=[]
    for r in range(n):
        y=Y[r:]+Y[:r];s=list(h)
        for t in range(n):
            v=y[t]-bias-sum(c[k]*s[-k] for k in range(1,K));s.append(v)
        m=s[len(h):]
        if all(32<=v<127 for v in m):
            msg=bytes(m).decode()
            if zlib.crc32(msg.encode())==ring['message_crc32']: res.append(msg)
    assert len(res)==1,res
    return res[0]+'|'+','.join(map(str,c+[bias]))
import numpy as _np
def _hamming74(bits):
    # positions 1..7: p1 p2 d1 p3 d2 d3 d4
    b=list(bits);syn=0
    for i in range(7):
        if b[i]: syn^=(i+1)
    if syn: b[syn-1]^=1
    return [b[2],b[4],b[5],b[6]]
@reg('Quiet Carrier: Overlapping Frames')
def quiet_carrier(cap,pilot,rx):
    C=_np.frombuffer(cap,dtype='<i2').astype(float);P=_np.frombuffer(pilot,dtype='<i2')
    # timing from pilot
    signs=P>0;runs=[];cur=1
    for a,b in zip(signs,signs[1:]):
        if a==b: cur+=1
        else: runs.append(cur);cur=1
    base=min(runs);ext=[i+1 for i,x in enumerate(runs) if x>base];per=ext[0]
    sync=[int(c) for c in rx['sync']];nb=len(sync)+rx['payload_bytes']*2*7;nch=nb*31
    starts=_np.array([j*base+j//per for j in range(nch+1)])
    lens=_np.diff(starts)
    lo,hi=rx['start_interval'];res=[]
    cs=_np.concatenate([[0],_np.cumsum(C)])
    def chipvals(s):
        a=s+starts[:-1];b=a+lens
        if b[-1]>len(C): return None
        return (cs[b]-cs[a])/lens
    for s in range(lo,hi+1):
        cv=chipvals(s)
        if cv is None: continue
        for ci,code in enumerate(rx['chip_candidates']):
            code=_np.array(code)
            bitc=(cv[:len(sync)*31].reshape(len(sync),31)*code).sum(1)
            sc=(bitc*(2*_np.array(sync)-1)).sum()
            res.append((abs(sc),s,ci,_np.sign(sc)))
    res.sort(reverse=True)
    out=[]
    for sc,s,ci,pol in res[:12]:
        cv=chipvals(s);code=_np.array(rx['chip_candidates'][ci])
        bc=(cv.reshape(nb,31)*code).sum(1)*pol;bits=[int(v>0) for v in bc]
        if bits[:len(sync)]!=sync: continue
        pb=bits[len(sync):];ncw=len(pb)//7
        cws=[[pb[k*ncw+i] for k in range(7)] for i in range(ncw)]
        nib=[_hamming74(c) for c in cws];data=bytearray()
        for i in range(0,len(nib),2):
            v=0
            for bb in nib[i]+nib[i+1]: v=v*2+bb
            data.append(v)
        msg,crc=bytes(data[:-4]),int.from_bytes(data[-4:],'big')
        if zlib.crc32(msg)==crc: out.append(msg.decode())
    assert out,res[:4]
    return out[0]
@reg('Differential Stream')
def diff_stream(*obs):
    card=[o for o in obs if isinstance(o,dict)][0];good={}
    for o in obs:
        if isinstance(o,dict) or len(o)<12: continue
        seq=int.from_bytes(o[0:2],'big');par=int.from_bytes(o[2:6],'big');L=int.from_bytes(o[6:8],'big');crc=int.from_bytes(o[8:12],'big')
        st=o[12:12+L]
        if len(st)!=L: continue
        k=(par^(seq*41))&255;prev=0;pt=bytearray()
        for b in st: v=b^prev^k;pt.append(v);prev=v
        if zlib.crc32(bytes(pt))!=crc: continue
        good.setdefault(seq,[]).append((par,crc,bytes(pt)))
    out=b'';par=0;seq=0
    while seq in good:
        c=[g for g in good[seq] if g[0]==par]
        if not c: break
        _,crc,pt=c[0];par=crc;out+=pt;seq+=1
    assert par==card['terminal_crc']
    out=out[:card['size']];assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
@reg('Erased Stripes')
def erased(*obs):
    card=[o for o in obs if isinstance(o,dict)][0];B=card['block_bytes'];D=card['data_lanes'];S={}
    for o in obs:
        if isinstance(o,dict): continue
        st=int.from_bytes(o[:2],'big');ln=o[2];blk=o[3:3+B];crc=int.from_bytes(o[3+B:7+B],'big')
        if len(o)!=7+B or zlib.crc32(o[:3+B])!=crc: continue
        S.setdefault(st,{})[ln]=blk
    out=b''
    for st in range(card['stripes']):
        lanes_=S[st]
        miss=[l for l in range(D+1) if l not in lanes_]
        if miss:
            x=bytearray(B)
            for l,b in lanes_.items():
                for i in range(B): x[i]^=b[i]
            lanes_[miss[0]]=bytes(x)
        out+=b''.join(lanes_[l] for l in range(D))
    out=out[:card['size']];assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
@reg('Split Codeword')
def split_cw(j):
    p=j['p'];obs=j['observations'];deg=9
    for _ in range(50):
        c,ok=ransac_p([(x,(y-pow(x,deg,p))%p) for x,y in obs],deg-1,p,20000,len(obs)-5)
        f=c+[1];rts=[x for x in range(p) if ev(f,x,p)==0]
        if len(rts)==deg:
            s=','.join(map(str,rts))
            if hashlib.sha256(s.encode()).hexdigest()==j['answer_sha256']: return s
    raise Exception('split')
def _monos(w,d):
    ms=[()]
    for k in range(1,d+1): ms+=list(itertools.combinations(range(w),k))
    return ms
@reg('Nonlinear Parity')
def nonlinear_parity(j):
    w=j['width'];d=j['algebraic_degree_bound'];ms=_monos(w,d);ex=j['examples']
    def row(x): 
        m=0
        for i,mo in enumerate(ms):
            if all(x>>b&1 for b in mo): m|=1<<i
        return m
    R={x:row(x) for x in range(1<<w)}
    funcs=[]
    for bit in range(w):
        best=None
        for _ in range(3000):
            sub=random.sample(ex,len(ms)+8)
            try: sol,basis=gf2_solve([(R[x],(y>>bit)&1) for x,y in sub],len(ms))
            except AssertionError: continue
            if basis: continue
            agree=sum(bin(R[x]&sol).count('1')%2==(y>>bit)&1 for x,y in ex)
            if best is None or agree>best[0]: best=(agree,sol)
            if agree>=len(ex)-len(ex)//10 and _>200: pass
        funcs.append(best[1])
    perm=[sum((bin(R[x]&funcs[b]).count('1')%2)<<b for b in range(w)) for x in range(1<<w)]
    assert len(set(perm))==1<<w
    inv={v:i for i,v in enumerate(perm)};msg=bytes(inv[c] for c in j['ciphertext']).decode()
    assert zlib.crc32(msg.encode())==j['crc32']
    return msg+'|'+bytes(perm).hex()
@reg('Feedback Cell')
def feedback_cell(j):
    p=j['p'];pr=j['probes'];best=None
    for (s1,i1,t1),(s2,i2,t2) in itertools.combinations(pr,2):
        sol=solve([[s1,i1],[s2,i2]],[t1,t2],p)
        if sol is None: continue
        a,b=sol;k=sum((a*s+b*i)%p==t for s,i,t in pr)
        if best is None or k>best[0]: best=(k,a,b)
        if k==len(pr): break
    _,a,b=best;S=j['terminal'];ia=pow(a,p-2,p)
    for x in reversed(j['inputs']): S=(S-b*x)*ia%p
    return str(S)
@reg('Adjacent Powers')
def adj_powers(j):
    P={b:c for a,b,c in j['probes']};inv={c:b for b,c in P.items()}
    return ','.join(str(inv[t]) for t in j['target'])
@reg('Integer Lifts')
def int_lifts(j):
    s=[int(v) for v in j['terminal']]
    for i,jj,c in reversed(j['operations']): assert i!=jj;s[i]-=c*s[jj]**2
    return ','.join(map(str,s))
@reg('Trellis Echo')
def trellis(cap,ke):
    M=ke['memory'];C=ke['output_channels'];full=(1<<(M+1))-1;hm=(1<<M)-1
    par=lambda v:bin(v).count('1')&1
    masks=[];pols=[]
    for ch in range(C):
        best=None
        for m in range(1,full+1):
            for pol in (0,1):
                ag=0
                for t in ke['training']:
                    h=0
                    for k,b in enumerate(t['input']):
                        x=(h<<1)|int(b);ag+=(par(x&m)^pol)==int(t['output'][k*C+ch]);h=x&hm
                if best is None or ag>best[0]: best=(ag,m,pol)
        masks.append(best[1]);pols.append(best[2])
    enc=cap['encoded'];n=len(enc)//C;INF=10**9
    cost=[0]+[INF]*hm;back=[]
    for k in range(n):
        obs=enc[k*C:(k+1)*C];nc=[INF]*(hm+1);bk=[None]*(hm+1)
        for h in range(hm+1):
            if cost[h]>=INF: continue
            for b in (0,1):
                x=(h<<1)|b;d=sum((par(x&masks[c])^pols[c])!=int(obs[c]) for c in range(C));nh=x&hm
                if cost[h]+d<nc[nh]: nc[nh]=cost[h]+d;bk[nh]=(h,b)
        cost=nc;back.append(bk)
    h=0;bits=[]
    for k in range(n-1,-1,-1): ph,b=back[k][h];bits.append(b);h=ph
    bits=bits[::-1][:n-M]
    data=bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,len(bits)-len(bits)%8,8))
    msg,crc=data[:-4],int.from_bytes(data[-4:],'big');assert zlib.crc32(msg)==crc
    return msg.decode()+'|'+','.join(map(str,masks))+'|'+''.join(map(str,pols))
@reg('Column Cipher')
def column_cipher(j):
    B=7;res=[]
    for perm in itertools.permutations(range(B)):
        S={};ok=True
        for pl,ct in j['probes']:
            for blk in range(0,len(pl),B):
                for k in range(B):
                    a=pl[blk+perm[k]];c=ct[blk+k]
                    if S.setdefault(a,c)!=c: ok=False;break
                if not ok: break
            if not ok: break
        if ok and len(set(S.values()))==len(S):
            inv={v:k for k,v in S.items()};t=j['target'];out=['?']*len(t)
            try:
                for blk in range(0,len(t),B):
                    for k in range(B): out[blk+perm[k]]=inv[t[blk+k]]
            except KeyError: continue
            s=''.join(out)[:j['length']]
            if hashlib.sha256(s.encode()).hexdigest()==j['answer_sha256']: return s
            res.append(s)
    raise Exception(str(res[:5]))
@reg('Locked Circuit: Clockwork Labyrinth')
def labyrinth(j):
    G=j['rows'];H=len(G);W=len(G[0]);TL=j['time_limit']
    find=lambda ch:[(r,c) for r in range(H) for c in range(W) if G[r][c]==ch]
    S=find('S')[0];keys=[k for k in 'abc' if find(k)];doors=[d for d in 'ABC' if find(d)]
    sw=[d for d in '1234' if find(d)]
    allk=sum(1<<'abc'.index(k) for k in keys);alld=sum(1<<'ABC'.index(d) for d in doors)
    allb=sum(1<<('1234'.index(s)) for s in sw) if sw else 0
    allb=15
    mv={'D':(1,0),'L':(0,-1),'R':(0,1),'U':(-1,0),'W':(0,0)}
    def step(st,t,m):
        (r,c),pk,op,bt=st
        if m=='W': return (st,1,False)
        dr,dc=mv[m];nr,nc=r+dr,c+dc;ch=G[nr][nc]
        if ch=='#': return None
        cost=3 if ch=='~' else 1;ta=t+cost
        if ch in 'ABC':
            i='ABC'.index(ch)
            if not op>>i&1:
                if not (pk>>i&1): return None
                op|=1<<i
        if ch=='!' and bt!=15: return None
        if ch=='%' and (bt&5)!=5: return None
        if ch=='?' and ta%5 not in (0,1): return None
        if ch in '1234': bt^=1<<'1234'.index(ch)
        if ch in 'abc': pk|=1<<'abc'.index(ch)
        goal=False
        if ch=='X':
            if not (pk==allk and op==alld and bt==allb): return None
            goal=True
        return (((nr,nc),pk,op,bt),cost,goal)
    start=(S,0,0,0);layers={0:{start}};T=None;goalset={}
    for t in range(TL+1):
        if t not in layers: continue
        if T is not None and t>=T: break
        for st in layers[t]:
            if G[st[0][0]][st[0][1]]=='X': continue
            for m in 'DLRUW':
                res=step(st,t,m)
                if res is None: continue
                ns,cost,goal=res
                if t+cost>TL: continue
                if goal:
                    if T is None or t+cost<T: T=t+cost
                    continue
                layers.setdefault(t+cost,set()).add(ns)
    assert T is not None
    from functools import lru_cache
    sys.setrecursionlimit(100000)
    memo={}
    def good(st,t):
        k=(st,t)
        if k in memo: return memo[k]
        r=False
        if t<T:
            for m in 'DLRUW':
                res=step(st,t,m)
                if res is None: continue
                ns,cost,goal=res
                if t+cost>T: continue
                if goal: 
                    if t+cost==T: r=True;break
                    continue
                if good(ns,t+cost): r=True;break
        memo[k]=r;return r
    path='';st=start;t=0
    while True:
        for m in 'DLRUW':
            res=step(st,t,m)
            if res is None: continue
            ns,cost,goal=res
            if goal and t+cost==T: path+=m;return f"{T}|{path}"
            if not goal and t+cost<=T and good(ns,t+cost): path+=m;st=ns;t+=cost;break
        else: raise Exception('path')
@reg('Phase Mesh')
def phase_mesh(j):
    p=j['modulus'];N=j['nodes'];a0,v0=j['anchor'];d={}
    for e in j['readings']:
        d[(e['a'],e['b'])]=e['delta'];d[(e['b'],e['a'])]=(-e['delta'])%p
    ph={a0:v0}
    for it in range(3):
        new={a0:v0}
        for v in N:
            if v==a0: continue
            votes=Counter()
            for w in N:
                if w==v: continue
                if w==a0: votes[(v0+d[(a0,v)])%p]+=1
                elif it==0: votes[(v0+d[(a0,w)]+d[(w,v)])%p]+=1
                else: votes[(ph[w]+d[(w,v)])%p]+=1
            new[v]=votes.most_common(1)[0][0]
        ph=new
    bad=sorted(e['id'] for e in j['readings'] if (ph[e['b']]-ph[e['a']])%p!=e['delta'])
    return ','.join(str(ph[v]) for v in N)+'|'+','.join(bad)
@reg('Subset Transcript')
def subset_tr(j):
    w=j['weights'];n=len(w);h=n//2;K=None
    import re
    m=re.search(r'exactly (\d+) set',SPEC) if 'SPEC' in globals() else None
    K=int(m.group(1)) if m else 15
    def enum(lo,hi):
        out={}
        idx=list(range(lo,hi))
        for mask in range(1<<len(idx)):
            s=0;c=0;k=0
            for t,i in enumerate(idx):
                if mask>>t&1: s+=w[i];c+=(i+1)**3;k+=1
            out.setdefault((s,c,k),[]).append(mask)
        return idx,out
    li,L=enum(0,h);ri,R=enum(h,n);sols=[]
    for (s,c,k),ms in L.items():
        key=(j['sum']-s,j['check']-c,K-k)
        if key in R:
            for m1 in ms:
                for m2 in R[key]:
                    sols.append([li[t] for t in range(len(li)) if m1>>t&1]+[ri[t] for t in range(len(ri)) if m2>>t&1])
    for s in sols:
        a=','.join(map(str,sorted(s)))
        if hashlib.sha256(a.encode()).hexdigest()==j.get('answer_sha256',hashlib.sha256(a.encode()).hexdigest()): return a
    raise Exception('subset')
@reg('Exponent Ledger')
def exp_ledger(j):
    p=j['p'];E=[]
    for g,c in j['calibration']:
        x=1;e=None
        for k in range(p-1):
            if x==c and k%2==1: e=k;break
            x=x*g%p
        E.append(e)
    n=len(E);out=[]
    for i,t in enumerate(j['target']):
        e=E[i%n];c=[m for m in range(256) if pow(m,e,p)==t];out.append(c[0])
    return bytes(out).decode()
@reg('Transposed Bitplanes')
def bitplanes(card,*planes):
    names=[int(n.split('/')[-1].split('.')[0]) for n in NAMES[1:]];P={}
    for n,b in zip(names,planes):
        bits=[]
        for i in range(0,len(b),5): bits+= [b[i]]*int.from_bytes(b[i+1:i+5],'little')
        P[n]=bits
    sm=card['samples'];perm={};pol={}
    for k in range(8):
        best=None
        for s in range(8):
            for po in (0,1):
                ag=sum(((a>>s)&1)^po==((e>>k)&1) for a,e in sm)
                if best is None or ag>best[0]: best=(ag,s,po)
        perm[k]=best[1];pol[k]=best[2]
    n=min(len(v) for v in P.values());out=bytearray(n)
    for k in range(8):
        for i in range(n): out[i]|=(P[k][i]^pol[k])<<perm[k]
    out=bytes(out[:card['size']]);assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
def _ed(a,b,cap=3):
    prev=list(range(len(b)+1))
    for i,ca in enumerate(a,1):
        cur=[i]+[0]*len(b)
        for jx,cb in enumerate(b,1): cur[jx]=min(prev[jx]+1,cur[jx-1]+1,prev[jx-1]+(ca!=cb))
        prev=cur
    return prev[-1]
@reg('Scarred Inscription')
def scarred(j):
    al=j['alphabet'];L=j['original_length'];res={}
    for rec in j['records']:
        cps=rec['copies'];base=[]
        longs=[c for c in cps if len(c)==L+1];shorts=[c for c in cps if len(c)==L-1]
        if longs:
            c=longs[0];base={c[:i]+c[i+1:] for i in range(len(c))}
        else:
            c=shorts[0];base={c[:i]+x+c[i:] for i in range(len(c)+1) for x in al}
        found=set()
        for s in base:
            for i in range(L):
                for x in al:
                    t=s[:i]+x+s[i+1:]
                    if zlib.crc32(t.encode())==rec['crc32'] and all(_ed(t,cc)<=2 for cc in cps): found.add(t)
        assert len(found)==1,(rec['index'],found);res[rec['index']]=found.pop()
    return ''.join(res[i] for i in sorted(res))
def canon_huff(lens):
    items=sorted(lens.items(),key=lambda kv:(kv[1],kv[0]));code=0;prevL=items[0][1];tab={}
    for i,(ch,L) in enumerate(items):
        if i: code+=1
        code<<=(L-prevL);prevL=L
        tab[format(code,'0%db'%L)]=ch
    return tab
@reg('Broken Telegraph: Lost Codebook')
def telegraph(j):
    pl=j['partial_lengths'];miss=sorted(k for k,v in pl.items() if v is None);ms=j['erased_length_multiset']
    tb=j['transmitted_bits'];n=len(tb);K=j['lanes'];N=j['plaintext_length']
    lane_len=[(n-k+K-1)//K for k in range(K)];offs=[sum(lane_len[:k]) for k in range(K)]
    order=[offs[i%K]+i//K for i in range(n)]
    tabs=[]
    for perm in set(itertools.permutations(ms)):
        lens=dict(pl);lens.update(dict(zip(miss,perm)))
        if sum(_Fr(1,2**L) for L in lens.values())!=1: continue
        tabs.append((perm,canon_huff(lens)))
    W=j['burst_windows'];BL=j['burst_lengths']
    opts=[[(s,l) for l in BL for s in range(a,b-l+1)] for a,b in W]
    sols=[]
    base=[int(c) for c in tb]
    for combo in itertools.product(*opts):
        t=base[:]
        for s,l in combo:
            for i in range(s,s+l): t[i]^=1
        raw=''.join(str(t[order[i]]) for i in range(n))
        for perm,tab in tabs:
            out=[];cur=''
            for c in raw:
                cur+=c
                if cur in tab:
                    out.append(tab[cur]);cur=''
                    if len(out)>N: break
            if cur=='' and len(out)==N:
                m=''.join(out)
                if zlib.crc32(m.encode())==j['crc32']: sols.append((m,combo,perm))
    assert len(sols)==1,sols
    m,combo,perm=sols[0]
    return m+'|'+','.join(f'{s}:{l}' for s,l in combo)+'|'+','.join(f'{c}:{L}' for c,L in sorted(zip(miss,perm)))
@reg('Composite Register')
def composite(j):
    p=j['p'];pr=j['probes'];n=len(pr[0][0]);A=[];c=[]
    for r in range(n):
        best=None
        for _ in range(3000):
            sub=random.sample(pr,n+1)
            s=solve([x+[1] for x,y in sub],[y[r] for x,y in sub],p)
            if s is None: continue
            k=sum((sum(a*b for a,b in zip(s,x+[1]))-y[r])%p==0 for x,y in pr)
            if best is None or k>best[0]: best=(k,s)
            if k>=len(pr)-5 and _>50: break
        A.append(best[1][:n]);c.append(best[1][n])
    out=[]
    for y in j['target']: out+=solve(A,[(a-b)%p for a,b in zip(y,c)],p)
    return bytes(out).rstrip(b'\0').decode()
def _ham_enc(nib):
    d=[(nib>>3)&1,(nib>>2)&1,(nib>>1)&1,nib&1]
    p1=d[0]^d[1]^d[3];p2=d[0]^d[2]^d[3];p4=d[1]^d[2]^d[3]
    return [p1,p2,d[0],p4,d[1],d[2],d[3]]
@reg('Sheared Codebook')
def sheared(cap,cal):
    tr=cal['training'];perm=[];pol=[]
    for k in range(7):
        best=None
        for i in range(7):
            for po in (0,1):
                ag=sum(_ham_enc(nb)[i]^po==ob[k] for nb,ob in tr)
                if best is None or ag>best[0]: best=(ag,i,po)
        perm.append(best[1]);pol.append(best[2])
    bits=[int(c) for c in cap['bits']];W=len(bits)//7;tags=cap['planes']
    planes=[bits[i*W:(i+1)*W] for i in range(7)]
    srt=sorted(range(7),key=lambda i:tags[i])
    cands=[list(range(7)),[srt.index(i) for i in range(7)],srt]+[list(q) for q in itertools.permutations(range(7))]
    for po_ in cands:
        # po_[plane_idx] = exported bit index
        words=[[0]*7 for _ in range(W)]
        for pi in range(7):
            for w in range(W): words[w][po_[pi]]=planes[pi][w]
        nibs=[]
        for wd in words:
            can=[0]*7
            for k in range(7): can[perm[k]]=wd[k]^pol[k]
            nibs.append(_hamming74(can))
        data=bytes(int(''.join(map(str,nibs[i]+nibs[i+1])),2) for i in range(0,len(nibs)-1,2))
        msg,crc=data[:-4],int.from_bytes(data[-4:],'big')
        if zlib.crc32(msg)==crc:
            try: return msg.decode()+'|'+','.join(map(str,perm))+'|'+''.join(map(str,pol))
            except UnicodeDecodeError: pass
    raise Exception('sheared')
def _vm_core(R,T,prog_ins,term_hex):
    codes=sorted({i[0] for t in T for i in t[1]}|{i[0] for i in prog_ins})
    assert len(codes)==7,codes
    allins=[i for t in T for i in t[1]]+prog_ins
    rr_ok={c:all(b<R and b!=a for o,a,b in allins if o==c) for c in codes}
    sols=[]
    for perm in itertools.permutations(OPS):
        m=dict(zip(codes,perm))
        if any(m[c] in('SWAP','MIX','XORMIX') and not rr_ok[c] for c in codes): continue
        cands=[set(range(R)) for _ in range(R)]
        for before,ins,after in T:
            r=list(bytes.fromhex(before))
            for o,a,b in ins: vm_step(r,m[o],a,b)
            e=bytes.fromhex(after)
            for s in range(R): cands[s]&={i for i in range(R) if r[i]==e[s]}
            if any(not c for c in cands): break
        else:
            P=match_perm(cands)
            if P: sols.append((m,P,cands))
    assert len(sols)==1,len(sols)
    m,P,cands=sols[0];assert all(len(c)==1 for c in cands)
    e=bytes.fromhex(term_hex);r=[0]*R
    for s in range(R): r[P[s]]=e[s]
    for o,a,b in reversed(prog_ins): vm_inv(r,m[o],a,b)
    return bytes(r).hex(),P,m,codes
@reg('Packed Oracle')
def packed_oracle(fx,ct,prog,term):
    F=[(f['logical'],bytes.fromhex(f['packed'])) for f in fx['fixtures']];order=[];mask=[]
    for k in range(3):
        best=None
        for i in range(3):
            c=Counter(pk[k]^lg[i] for lg,pk in F).most_common(1)[0]
            if best is None or c[1]>best[0]: best=(c[1],i,c[0])
        order.append(best[1]);mask.append(best[2])
    def unpack(bs):
        out=[]
        for i in range(0,len(bs),3):
            lg=[0]*3
            for k in range(3): lg[order[k]]=bs[i+k]^mask[k]
            out.append(lg)
        return out
    T=[(t['before'],unpack(bytes.fromhex(t['packed_stream'])),t['exported_after']) for t in ct['traces']]
    init,P,m,codes=_vm_core(ct['registers'],T,unpack(prog),term['exported'])
    return init+'|'+','.join(map(str,order))+'|'+','.join(map(str,mask))+'|'+','.join(map(str,P))+'|'+','.join(f'{c}:{m[c]}' for c in codes)
@reg('Rotated Bit Bus')
def rot_bitbus(j):
    pr=j['probes'];perm=[];pol=[]
    for k in range(32):
        best=None
        for i in range(32):
            for po in (0,1):
                ag=sum(((x>>i)&1)^po==((y>>k)&1) for x,y in pr)
                if best is None or ag>best[0]: best=(ag,i,po)
        perm.append(best[1]);pol.append(best[2])
    assert len(set(perm))==32
    out=b''
    for y in j['target']:
        x=0
        for k in range(32): x|=(((y>>k)&1)^pol[k])<<perm[k]
        out+=x.to_bytes(4,'little')
    return out.rstrip(b'\0').decode()
@reg('Ghost Instrument: Coupled Sensors')
def ghost(cal,A,B):
    n=8;perm=[]
    for k in range(n):
        c=Counter()
        for fp in cal['feature_pairs']:
            for i in range(n):
                if fp['canonical'][i]==fp['sensor_b'][k]: c[i]+=1
        perm.append(c.most_common(1)[0][0])
    q=cal['quantum'];gc=cal['gain_calibration'];gb=None
    for g in cal['gain_options']:
        for b in range(cal['bias_bounds'][0],cal['bias_bounds'][1]+1):
            if sum(((g*x['level']+b)//q)*q==x['reading'] for x in gc)==len(gc)-cal['gain_faults']: gb=(g,b)
    g,b=gb
    rowsA=A['rows'];models=[]
    for _ in range(4000):
        sub=random.sample(rowsA,9)
        s=_qsolve([[1]+r['features'] for r in sub],[r['reading'] for r in sub])
        if s is None or any(v.denominator!=1 or abs(v)>27 for v in s): continue
        s=tuple(int(v) for v in s)
        if s in [m for m in models]: continue
        k=sum(sum(c*f for c,f in zip(s,[1]+r['features']))==r['reading'] for r in rowsA)
        if k>=12: models.append(s)
        if len(models)>=2 and _>500: break
    def canonB(r):
        x=[0]*n
        for k in range(n): x[perm[k]]=r['features'][k]
        return x
    res=[]
    for s in models:
        badA=[r['id'] for r in rowsA if sum(c*f for c,f in zip(s,[1]+r['features']))!=r['reading']]
        badB=[r['id'] for r in B['rows'] if ((g*sum(c*f for c,f in zip(s,[1]+canonB(r))))+b)//q*q!=r['reading']]
        if len(badA)==A['bad_count'] and len(badB)==B['bad_count']: res.append((s,badA,badB))
    assert len(res)==1,(models,len(res))
    s,badA,badB=res[0]
    return ','.join(map(str,s))+'|'+','.join(map(str,perm))+f'|{g},{b}|'+','.join(sorted(badA+badB))
@reg('Mixed Radix')
def mixed_radix(j):
    B=j['bases'];n=len(B)
    def digits(v):
        d=[]
        for b in B: d.append(v%b);v//=b
        return d
    pr=[(digits(v),e) for v,e in j['probes']];cands=[]
    for k in range(n):
        c=set(i for i in range(n) if all(d[i]==e[k] for d,e in pr));cands.append(c)
    P=match_perm(cands);assert all(len(c)==1 for c in cands),cands
    d=[0]*n
    for k in range(n): d[P[k]]=j['target'][k]
    v=0
    for i in range(n-1,-1,-1): v=v*B[i]+d[i]
    return str(v)
@reg('State Bus')
def state_bus(j):
    M={(s,o):(i,n) for s,i,o,n in j['probes']};s=0;out=''
    for o in j['target']: i,s=M[(s,o)];out+=str(i)
    return out
@reg('Binary Lattice')
def binary_lattice(j):
    w=j['width'];tr=j['traces'];rows=[]
    for k in range(w):
        best=None
        for _ in range(4000):
            sub=random.sample(tr,w+6)
            try: sol,basis=gf2_solve([(x|(1<<w),(y>>k)&1) for x,y in sub],w+1)
            except AssertionError: continue
            if basis: continue
            ag=sum(bin((x|(1<<w))&sol).count('1')%2==(y>>k)&1 for x,y in tr)
            if best is None or ag>best[0]: best=(ag,sol)
            if ag>=len(tr)-j.get('max_faults_per_output_bit',9) and _>100: break
        rows.append(best[1])
    out=[]
    for y in j['capture']:
        sys_=[(rows[k]&((1<<w)-1),((y>>k)&1)^((rows[k]>>w)&1)) for k in range(w)]
        x,basis=gf2_solve(sys_,w);assert not basis
        out.append(format(x,'05x'))
    return ','.join(out)
@reg('Prism Matrix')
def prism(cal,cap):
    p=cal['modulus'];n=6;perm=[]
    for k in range(n):
        c=Counter()
        for L in cal['channel_labels']:
            for i in range(n):
                if L['canonical'][i]==L['exported'][k]: c[i]+=1
        perm.append(c.most_common(1)[0][0])
    def unperm(e):
        y=[0]*n
        for k in range(n): y[perm[k]]=e[k]
        return y
    S=[(s['id'],s['stimulus'],unperm(s['exported'])) for s in cal['samples']]
    best=None
    for _ in range(5000):
        sub=random.sample(S,n+1);rows=[]
        for r in range(n):
            sol=solve([x+[1] for _,x,y in sub],[y[r] for _,x,y in sub],p)
            if sol is None: break
            rows.append(sol)
        if len(rows)<n: continue
        good=[i for i,x,y in S if all((sum(a*b for a,b in zip(rows[r],x+[1]))-y[r])%p==0 for r in range(n))]
        if best is None or len(good)>len(best[0]): best=(good,rows)
        if len(good)==len(S)-cal['sample_faults']: break
    good,rows=best;A=[r[:n] for r in rows];c=[r[n] for r in rows]
    bad=sorted(i for i,_,_ in S if i not in good)
    prev=cap['initial_feedback'];out=[]
    for e in cap['blocks']:
        y=unperm(e);z=solve(A,[(a-b)%p for a,b in zip(y,c)],p)
        out+=[(a-b)%p for a,b in zip(z,prev)];prev=y
    txt=''.join(cap['alphabet'][v] for v in out)
    for L in range(len(txt),0,-1):
        if zlib.crc32(txt[:L].encode())==cap['crc32']: txt=txt[:L];break
    else: raise Exception('prism crc')
    return txt+'|'+','.join(bad)
@reg('Cipher Cages')
def cages(j):
    N=j['size'];g=[0]*(N*N)
    for c,v in j['givens']: g[c]=v
    cage_of={}
    for ci,cg in enumerate(j['cages']):
        for c in cg['cells']: cage_of[c]=ci
    sols=[]
    def ok(c,v):
        r,col=divmod(c,N)
        for k in range(N):
            if g[r*N+k]==v or g[k*N+col]==v: return False
        cg=j['cages'][cage_of[c]] if c in cage_of else None
        if cg:
            s=v;empty=0
            for x in cg['cells']:
                if x==c: continue
                if g[x]: s+=g[x]
                else: empty+=1
            if s+empty>cg['sum'] or s+empty*N<cg['sum']: return False
        return True
    def dfs():
        best=None
        for c in range(N*N):
            if g[c]: continue
            opts=[v for v in range(1,N+1) if ok(c,v)]
            if not opts: return
            if best is None or len(opts)<len(best[1]): best=(c,opts)
            if len(opts)==1: break
        if best is None: sols.append(''.join(map(str,g)));return
        c,opts=best
        for v in opts:
            g[c]=v;dfs();g[c]=0
            if len(sols)>1: return
    dfs();assert len(sols)==1,len(sols)
    return sols[0]
@reg('Sable Grammar: Fractured Dialects')
def sable(j):
    ex=j['examples']
    # learn tense layout: for each tense, find which position has the verb (no common role prefix)
    def split_noun(w):
        for pre,role in (('qu','S'),('za','O')):
            if w.startswith(pre):
                body=w[len(pre):]
                for suf,num in (('vor','many'),('il','one'),('or','many')):
                    if body.endswith(suf): return role,body[:-len(suf)],num,suf
        return None
    tenses={}
    nouns={};verbs={}
    for e in ex:
        ws=e['utterance'].split();sub,sn,vb,ob,on,te=e['gloss']
        roles=[split_noun(w) for w in ws];vi=[i for i,r in enumerate(roles) if r is None]
        if len(vi)!=1: continue
        vw=ws[vi[0]]
        tenses.setdefault(te,Counter())[(vi[0],tuple(r[0] if r else 'V' for r in roles))]+=1
        for r,(lem,num) in zip(roles,[(sub,sn),(ob,on)]) if False else []: pass
        for r in roles:
            if r is None: continue
            lem,num=(sub,sn) if r[0]=='S' else (ob,on)
            if lem!='?': nouns.setdefault((r[1],r[3]),Counter())[(lem,num)]+=1
        if vb!='?': verbs.setdefault(vw,Counter())[(vb,te)]+=1
    # verb suffix per tense
    vsuf={}
    for vw,c in verbs.items():
        (vb,te),_=c.most_common(1)[0]
        for L in range(1,4): vsuf.setdefault(te,Counter())[vw[-L:]]+=1
    tsuf={te:max(c.items(),key=lambda kv:(kv[1],len(kv[0])))[0] for te,c in vsuf.items()}
    vstem={}
    for vw,c in verbs.items():
        (vb,te),_=c.most_common(1)[0];vstem[vw[:-len(tsuf[te])]]=vb
    nstem={}
    for (body,suf),c in nouns.items():
        (lem,num),_=c.most_common(1)[0];nstem[(body,suf)]=(lem,num)
    out=[]
    for q in j['queries']:
        ws=q.split();g={}
        for w in ws:
            r=split_noun(w)
            if r is None:
                for te,s in tsuf.items():
                    if w.endswith(s) and w[:-len(s)] in vstem: g['verb']=vstem[w[:-len(s)]];g['tense']=te
            else:
                role,body,num,suf=r
                lem=nstem.get((body,suf))
                if lem is None: raise Exception('unknown noun '+w)
                g[role]=lem
        out.append('-'.join([g['S'][0],g['S'][1],g['verb'],g['O'][0],g['O'][1],g['tense']]))
    return '|'.join(out)
@reg('Fragmented Seating')
def seating(j):
    N=j['names'];n=len(N);C=j['constraints'];pos={};sols=[]
    def chk(c):
        a,b=pos[c['a']],pos[c['b']];d=abs(a-b);v=c['value'];k=c['kind']
        if k=='distance': return d==v
        if k=='before': return a<b
        if k=='parity': return d%2==v
        if k=='gap': return d>=v
        raise Exception(k)
    byname={x:[c for c in C if x in (c['a'],c['b'])] for x in N}
    used=set()
    def dfs(i):
        if i==n: sols.append(dict(pos));return
        x=N[i]
        for s in range(n):
            if s in used: continue
            pos[x]=s;used.add(s)
            if all(chk(c) for c in byname[x] if c['a'] in pos and c['b'] in pos): dfs(i+1)
            used.discard(s);del pos[x]
    dfs(0);assert len(sols)==1,len(sols)
    inv={v:k for k,v in sols[0].items()}
    return ','.join(inv[s] for s in range(n))
@reg('Projection Calc')
def projection(j):
    W,H=j['width'],j['height'];n=W*H;P=10007;mx=j['max_cell'];ms=j['measurements']
    base=[];bb=[]
    for r in range(H): base.append([1 if c//W==r else 0 for c in range(n)]);bb.append(j['row_totals'][r])
    for k in range(W): base.append([1 if c%W==k else 0 for c in range(n)]);bb.append(j['column_totals'][k])
    need=len(ms)-j['faults']
    for _ in range(20000):
        sub=random.sample(ms,30)
        M=base+[m['mask'] for m in sub];b=bb+[m['reading'] for m in sub]
        if rank([[v%P for v in row] for row in M],P)<n: continue
        x=solve([[v%P for v in row] for row in M],[v%P for v in b],P)
        if x is None or any(v>mx for v in x): continue
        good=[m['id'] for m in ms if sum(a*v for a,v in zip(m['mask'],x))==m['reading']]
        if len(good)==need:
            bad=sorted(m['id'] for m in ms if m['id'] not in good)
            return ''.join(map(str,x))+'|'+','.join(bad)
    raise Exception('projection')
@reg('Weighted Syntax')
def weighted_syntax(j):
    T=j['terminals'];n=len(T);S=j['symbols'];best={}
    for i,t in enumerate(T):
        for X in S: best[(i,i+1,X)]=(j['leaf_costs'][X][t],f"{X}({t})")
    for L in range(2,n+1):
        for i in range(n-L+1):
            k=i+L
            for P,A,B,c in j['rules']:
                for m in range(i+1,k):
                    a=best.get((i,m,A));b=best.get((m,k,B))
                    if a is None or b is None: continue
                    cand=(a[0]+b[0]+c,f"{P}({a[1]},{b[1]})")
                    cur=best.get((i,k,P))
                    if cur is None or cand<cur: best[(i,k,P)]=cand
    c,s=best[(0,n,j['root'])]
    return f"{c}|{s}"
def _bmp(b):
    off=int.from_bytes(b[10:14],'little');w=int.from_bytes(b[18:22],'little',signed=True);h=int.from_bytes(b[22:26],'little',signed=True)
    bpp=int.from_bytes(b[28:30],'little');rs=((w*bpp//8)+3)//4*4;H=abs(h);img=[]
    for r in range(H):
        row=b[off+r*rs:off+r*rs+w*3];img.append([tuple(row[3*x:3*x+3]) for x in range(w)])
    if h>0: img=img[::-1]
    return img
@reg('Glass Orchard: False Plates')
def glass_orchard(*obs):
    files=dict(zip(NAMES,obs));card=files['plate-card.json'];fid=[tuple(c) for c in card['fiducial_bgr']]
    frames=[]
    plates=sorted({n.split('-')[1] for n in NAMES if n.startswith('plate-') and n.endswith('.bmp')})
    for pi in plates:
        E=_bmp(files[f'plate-{pi}-exposed.bmp']);R=_bmp(files[f'plate-{pi}-reference.bmp']);H=len(R);W=len(R[0])
        locs=[[(x,y) for y in range(H) for x in range(W) if R[y][x]==f] for f in fid]
        for O in locs[0]:
            for Px in locs[1]:
                u=(Px[0]-O[0],Px[1]-O[1])
                if not ((u[0]==0)!=(u[1]==0)): continue
                for Py in locs[2]:
                    v=(Py[0]-O[0],Py[1]-O[1])
                    if u[0]*v[0]+u[1]*v[1]!=0 or abs(u[0])+abs(u[1])!=abs(v[0])+abs(v[1]): continue
                    pts={}
                    okb=True
                    for y in range(0,16):
                        for x in range(0,16):
                            X=O[0]+x*u[0]+y*v[0];Y=O[1]+x*u[1]+y*v[1]
                            if not(0<=X<W and 0<=Y<H): okb=False;break
                            pts[(x,y)]=(X,Y)
                        if not okb: break
                    if not okb: continue
                    for c in range(3):
                        bits=[]
                        for y in range(1,16):
                            for x in range(1,16):
                                X,Y=pts[(x,y)];ch=(x+2*y+c)%3
                                bits.append((E[Y][X][ch]^R[Y][X][ch])&1)
                        fb=bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,card['frame_bytes']*8,8))
                        if fb[1]==20 and zlib.crc32(fb[:22])==int.from_bytes(fb[22:26],'big'):
                            frames.append((fb[0],fb[2:22]))
    frames=list(set(frames));sols=set()
    for combo in itertools.permutations(frames,3):
        if [f[0] for f in combo]==[0,1,2]:
            m=b''.join(f[1] for f in combo)
            if zlib.crc32(m)==card['combined_crc32']: sols.add(m.decode())
    assert len(sols)==1,(frames,sols)
    return sols.pop()
@reg('Residue Chronicle')
def residue_chron(caps,cal):
    ch={}
    for c in cal['channels']:
        p=c['modulus'];tv=c['test_vectors'];best=None
        for (x1,y1),(x2,y2) in itertools.combinations(tv,2):
            if (x1-x2)%p==0: continue
            g=(y1-y2)*pow(x1-x2,-1,p)%p;b=(y1-g*x1)%p
            k=sum((g*x+b)%p==y for x,y in tv)
            if best is None or k>best[0]: best=(k,g,b)
        _,g,b=best;ch[c['channel']]=(p,g,b)
    res={}
    for r in caps['records']:
        p,g,b=ch[r['channel']];res[r['channel']]=((r['captured']-b)*pow(g,-1,p)%p,p)
    ids=list(res);lim=1<<caps['bit_limit']
    for _ in range(200000):
        sub=random.sample(ids,16)
        x,M=crt([res[i][0] for i in sub],[res[i][1] for i in sub])
        if x>=lim: continue
        good=[i for i in ids if x%res[i][1]==res[i][0]]
        if len(good)==len(ids)-caps['faults']:
            if hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==caps['sha256']:
                return str(x)+'|'+','.join(sorted(i for i in ids if i not in good))
    raise Exception('chron')
def _ibwt(L,row):
    n=len(L);order=sorted(range(n),key=lambda i:(L[i],i))  # F[k]=L[order[k]]
    T=[0]*n
    # standard: next pointer
    out=[];k=row
    for _ in range(n):
        k=order[k];out.append(L[k])
    return bytes(out)
@reg('Textile Codec')
def textile(*obs):
    files=dict(zip(NAMES,obs));card=files['archive-card.json'];cal=files['codec-calibration.json']
    table=[None]*len(cal['possible_characters'])
    for w in cal['witnesses']: table[w['index']]=Counter(w['observations']).most_common(1)[0][0]
    assert None not in table and len(set(table))==len(table)
    blocks={}
    for name,b in files.items():
        if not name.startswith('weaves/'): continue
        crc=int.from_bytes(b[:4],'big');size=int.from_bytes(b[4:6],'big');par=b[6];rs=b[7:]
        if len(rs)%2: continue
        idx=[];bad=False
        for i in range(0,len(rs),2):
            if rs[i]==0: bad=True;break
            idx+=[rs[i+1]]*rs[i]
        if bad or len(idx)!=size or max(idx)>=len(table): continue
        t=list(table);L=[]
        for x in idx: ch=t.pop(x);L.append(ch);t.insert(0,ch)
        L=bytes(L)
        for row in range(size):
            pt=_ibwt(L,row)
            if zlib.crc32(pt)==crc:
                try: s=pt.decode()
                except: continue
                if s[2]=='|' and s[:2].isdigit():
                    blocks.setdefault(int(s[:2]),set()).add((crc,par,s))
                break
    out=[];prevcrc=0;full=b''
    for i in range(card['parts']):
        c=[x for x in blocks[i] if x[1]==(prevcrc&255)] if i else list(blocks[i])
        if len(c)!=1: c=[x for x in blocks[i] if x[1]==(prevcrc&255)]
        assert len(c)==1,(i,blocks[i],prevcrc)
        crc,par,s=c[0];out.append(s[3:]);full+=s.encode();prevcrc=crc
    assert prevcrc==card['terminal_crc32']
    msg=''.join(out)
    assert hashlib.sha256(full).hexdigest()==card['archive_sha256'] or hashlib.sha256(msg.encode()).hexdigest()==card['archive_sha256']
    return msg
@reg('Black Pendulum: Phantom Clock')
def pendulum(j):
    imp=j['impulses'];xb=j['initial_x_bounds'];vb=j['initial_v_bounds'];D=j['divisors']
    X0,V0=_np.meshgrid(_np.arange(xb[0],xb[1]+1),_np.arange(vb[0],vb[1]+1),indexing='ij');X0=X0.ravel();V0=V0.ravel()
    rd=j['readings'];res=[]
    for d in range(D[0],D[1]+1):
        x=X0.copy().astype(_np.int64);v=V0.copy().astype(_np.int64);hist=[]
        for t in range(len(imp)):
            v=v+imp[t]-_np.floor_divide(x,d);x=x+v;hist.append(x.copy())
        ok=_np.where((x==j['final_position'])&(v>=j['final_velocity_bounds'][0])&(v<=j['final_velocity_bounds'][1]))[0]
        for i in ok:
            traj=[int(h[i]) for h in hist]
            for k in range(j['clock_shifts'][0],j['clock_shifts'][1]+1):
                for g in j['gain_options']:
                    biases=Counter()
                    for r in rd:
                        t=r['tick']+k
                        if 0<=t<len(traj): biases[r['sensor']-g*traj[t]]+=1
                    for b,cnt in biases.items():
                        if j['bias_bounds'][0]<=b<=j['bias_bounds'][1] and cnt==len(rd)-j['corrupt_count']:
                            bad=sorted(r['tick'] for r in rd if not(0<=r['tick']+k<len(traj)) or r['sensor']!=g*traj[r['tick']+k]+b)
                            res.append((int(X0[i]),int(V0[i]),d,int(v[i]),k,g,b,bad))
    assert len(res)==1,res
    x0,v0,d,fv,k,g,b,bad=res[0]
    return f"{x0},{v0},{d},{fv},{k},{g},{b}|"+','.join(map(str,bad))
@reg('Sequence Alignment')
def seq_align(j):
    A=j['first'];B=j['second'];S=j['substitution'];De=j['deletion'];In=j['insertion'];n,m=len(A),len(B)
    INF=10**18;C=[[INF]*(m+1) for _ in range(n+1)];C[n][m]=0
    for i in range(n,-1,-1):
        for k in range(m,-1,-1):
            if i==n and k==m: continue
            best=INF
            if i<n: best=min(best,De[A[i]]+C[i+1][k])
            if k<m: best=min(best,In[B[k]]+C[i][k+1])
            if i<n and k<m: best=min(best,S[A[i]][B[k]]+C[i+1][k+1])
            C[i][k]=best
    i=k=0;ops=''
    while i<n or k<m:
        if i<n and De[A[i]]+C[i+1][k]==C[i][k]: ops+='D';i+=1
        elif k<m and In[B[k]]+C[i][k+1]==C[i][k]: ops+='I';k+=1
        else: ops+='M';i+=1;k+=1
    return f"{C[0][0]}|{ops}"
@reg('Calibration Film')
def cal_film(card,ppm):
    parts=ppm.split(b'\n',3);w,h=map(int,parts[1].split());data=parts[3]
    proto={c['nibble']:c['samples'][1] for c in card['calibration']}
    def nib(r): return min(proto,key=lambda k:abs(proto[k]-r))
    syms=[]
    for y in range(h):
        row=[nib(data[(y*w+x)*3]) for x in range(w)];s=card['row_left_shifts'][y]%w
        row=row[-s:]+row[:-s] if s else row
        syms+=row
    out=bytes((syms[i]<<4)|syms[i+1] for i in range(0,len(syms)-1,2))[:card['size']]
    assert hashlib.sha256(out).hexdigest()==card['archive_sha256']
    return out[256:256+48].decode()
@reg('Twofold Inventory')
def twofold(j):
    cc=j['class_counts'];items=j['items']
    if isinstance(cc,dict): cc={int(k):v for k,v in cc.items()}
    else: cc=dict(enumerate(cc))
    per=[]
    for cl,k in sorted(cc.items()):
        its=[i for i in items if i['class']==cl];d={}
        for comb in itertools.combinations(its,k):
            d.setdefault((sum(x['mass'] for x in comb),sum(x['flux'] for x in comb)),[]).append([x['id'] for x in comb])
        per.append(d)
    def merge(ds):
        acc={(0,0):[[]]}
        for d in ds:
            na={}
            for (m1,f1),l1 in acc.items():
                for (m2,f2),l2 in d.items():
                    na.setdefault((m1+m2,f1+f2),[]).extend(a+b for a in l1 for b in l2)
            acc=na
        return acc
    L=merge(per[:len(per)//2]);R=merge(per[len(per)//2:]);sols=[]
    for (m,f),l in L.items():
        key=(j['total_mass']-m,j['total_flux']-f)
        if key in R: sols+=[a+b for a in l for b in R[key]]
    assert len(sols)==1,len(sols)
    return ','.join(sorted(sols[0]))
@reg('Latent Channel')
def latent(j):
    S=j['states'];n=len(S);T=j['transition_cost'];E=j['emission_cost'];O=j['observations'];L=len(O);INF=10**18
    st=j['start'];te=j['terminal']
    if isinstance(st,str): st=S.index(st)
    if isinstance(te,str): te=S.index(te)
    C=[[INF]*n for _ in range(L)]
    for s in range(n): C[L-1][s]=E[s][O[L-1]] if s==te else INF
    for t in range(L-2,-1,-1):
        for s in range(n): C[t][s]=E[s][O[t]]+min(T[s][u]+C[t+1][u] for u in range(n))
    tot=min(T[st][s]+C[0][s] for s in range(n));prev=st;path='';rem=tot
    for t in range(L):
        for s in range(n):
            if T[prev][s]+C[t][s]==rem: path+=S[s];rem-=T[prev][s]+E[s][O[t]];prev=s;break
    return f"{tot}|{path}"
@reg('Triangular Function')
def triangular(j):
    w=j['width'];pr=j['probes'];F=[]
    for i in range(w):
        pairs=[None] if i<2 else list(itertools.combinations(range(i),2));found=None
        for pq in pairs:
            rows=[]
            for x,y in pr:
                b=((y>>i)&1)^((x>>i)&1)
                if pq: b^=((x>>pq[0])&1)&((x>>pq[1])&1)
                rows.append(((x&((1<<i)-1))|(1<<i),b))
            try: sol,basis=gf2_solve(rows,i+1)
            except AssertionError: continue
            found=(pq,sol);break
        F.append(found)
    out=b''
    for y in j['target']:
        x=0
        for i in range(w):
            pq,sol=F[i];b=((y>>i)&1)^(bin((x&((1<<i)-1))&sol).count('1')&1)^((sol>>i)&1)
            if pq: b^=((x>>pq[0])&1)&((x>>pq[1])&1)
            x|=b<<i
        out+=x.to_bytes(3,'little')
    return out.rstrip(b'\0').decode()
@reg('Frozen Recurrence')
def frozen(j):
    p=j['modulus'];K=j['order'];tr=j['traces']
    eqs=[(t[:K][::-1],t[K]) for t in tr]
    for _ in range(5000):
        sub=random.sample(eqs,K);c=solve([a for a,b in sub],[b for a,b in sub],p)
        if c is None: continue
        if sum(sum(x*y for x,y in zip(c,a))%p==b for a,b in eqs)>=len(eqs)*0.7: break
    s=list(j['terminal_seed']);out=[]
    for _ in range(j['forecast_count']):
        v=sum(c[k]*s[-1-k] for k in range(K))%p;out.append(v);s.append(v)
    return ','.join(map(str,c))+'|'+','.join(map(str,out))
@reg('Interaction Ghost')
def inter_ghost(j):
    n=j['features'];B=j['bound'];rows=j['rows'];need=len(rows)-j['corrupt_rows'];res=[]
    for a,b in itertools.combinations(range(n),2):
        X=[[1]+r['features']+[r['features'][a]*r['features'][b]] for r in rows];Y=[r['output'] for r in rows]
        for _ in range(3000):
            idx=random.sample(range(len(rows)),n+2)
            s=_qsolve([X[i] for i in idx],[Y[i] for i in idx])
            if s is None or any(v.denominator!=1 or abs(v)>B for v in s): continue
            s=[int(v) for v in s]
            if s[-1]==0: continue
            good=[i for i in range(len(rows)) if sum(c*x for c,x in zip(s,X[i]))==Y[i]]
            if len(good)==need:
                res.append(((a,b),s,sorted(rows[i]['id'] for i in range(len(rows)) if i not in good)));break
    assert len(res)==1,res
    (a,b),s,bad=res[0]
    return f"{a},{b}|"+','.join(map(str,s))+'|'+','.join(bad)
@reg('Root Register')
def root_register(j):
    p=j['p'];c=j['coefficients'];xs=_np.arange(p,dtype=_np.int64);r=_np.zeros(p,dtype=_np.int64)
    for a in reversed(c): r=(r*xs+a)%p
    rts=[int(v) for v in _np.where(r==0)[0]]
    return ','.join(map(str,rts))
_psqrt=psqrt
_pmul=pmul
def twin_split(pts,deg,p,nbad):
    S,okS=ransac_p([(x,(a+b)%p) for x,(a,b) in pts],deg,p,20000,len(pts)-nbad)
    good=[pts[i] for i in okS]
    _ip=interp
    Pr=_ip([(x,a*b%p) for x,(a,b) in good[:2*deg+1]],p)
    assert all(ev(Pr,x,p)==a*b%p for x,(a,b) in good)
    D=[(u-4*v)%p for u,v in zip(_pmul(S,S,p),Pr)];R=_psqrt(D,p);i2=pow(2,p-2,p)
    A=[(s+r)*i2%p for s,r in zip(S,R)];B=[(s-r)*i2%p for s,r in zip(S,R)]
    A,B=sorted([A,B]);bad=sorted(pts[i][0] for i in range(len(pts)) if i not in okS)
    return A,B,bad
@reg('Parity Cathedral: Twin Choirs')
def twin_choirs(j):
    p=j['modulus'];pts=[(r['x'],r['unordered_pair']) for r in j['rows'] if r['unordered_pair']]
    A,B,bad=twin_split(pts,j['degree_each'],p,j['bad_pairs']);assert len(bad)==j['bad_pairs']
    return ','.join(map(str,A))+'|'+','.join(map(str,B))+'|'+','.join(map(str,bad))
_POPS={'ADD':lambda a,b:(a+b)&255,'SUB':lambda a,b:(a-b)&255,'MUL':lambda a,b:(a*b)&255,'XOR':lambda a,b:a^b,
 'ROL':lambda a,b:((a<<(b%8))|(a>>(8-b%8)))&255,'MIX':lambda a,b:(3*a+5*b)&255}
@reg('Postfix Scriptorium')
def postfix(j):
    ops=j['operators'];names=list(_POPS)
    def run(expr,m):
        st=[]
        for t in expr:
            if isinstance(t,str): b=st.pop();a=st.pop();st.append(_POPS[m[t]](a,b))
            else: st.append(t)
        return st[-1]
    sols=[]
    for perm in itertools.permutations(names):
        m=dict(zip(ops,perm))
        if sum(run(c['expression'],m)==c['result'] for c in j['calibration'])==len(j['calibration'])-j['faults']: sols.append(m)
    res=[]
    for m in sols:
        msg=bytes(run(e,m) for e in j['program'])
        if zlib.crc32(msg)==j['crc32']: res.append((msg.decode(),m))
    assert len(res)==1,len(res)
    msg,m=res[0]
    return msg+'|'+','.join(f'{t}:{m[t]}' for t in sorted(ops))
@reg('Matching Vault')
def matching_vault(L,R):
    cal=R['calibration'];n=len(cal[0][0]);T=[]
    for k in range(n):
        best=None
        for i in range(n):
            for s in (1,-1):
                c=Counter(r[k]-s*l[i] for l,r in cal).most_common(1)[0]
                if best is None or c[1]>best[0]: best=(c[1],i,s,c[0])
        T.append(best[1:])
    pairs=[]
    for l in L['records']:
        t=[s*l['signature'][i]+o for i,s,o in T]
        m=[r['id'] for r in R['records'] if sum(a==b for a,b in zip(t,r['signature']))>=n-1]
        assert len(m)==1,(l['id'],m);pairs.append(f"{l['id']}:{m[0]}")
    return ','.join(sorted(pairs))
@reg('Network Projection')
def network_proj(j):
    N=j['nodes'];n=len(N);perm=[]
    for k in range(n):
        c=Counter()
        for can,exp in j['label_calibration']:
            for i in range(n):
                if can[i]==exp[k]: c[i]+=1
        perm.append(c.most_common(1)[0][0])
    pt=j['probe_tests'];P=10007;adj=[None]*n
    for k in range(n):
        v=perm[k];others=[u for u in range(n) if u!=v];best=None
        for _ in range(4000):
            sub=random.sample(pt,n+3)
            x=solve([[t['probe'][u]%P for u in others] for t in sub],[t['measured'][k]%P for t in sub],P)
            if x is None or any(a>1 for a in x): continue
            good=sum(sum(t['probe'][u]*a for u,a in zip(others,x))==t['measured'][k] for t in pt)
            if good>=len(pt)-j['max_corrupt_per_channel']: best=x;break
        adj[v]={u for u,a in zip(others,best) if a}
    edges=set()
    for v in range(n):
        for u in adj[v]:
            assert v in adj[u];edges.add(tuple(sorted((N[u],N[v]))))
    return ','.join(f'{a}>{b}' for a,b in sorted(edges))+'|'+','.join(map(str,perm))
@reg('Congruence Matrix')
def congruence(j):
    res=[];mods=[]
    for t in j['tables']:
        p=t['p'];rows=t['rows'];n=len(rows[0])-1;found=None
        for _ in range(5000):
            sub=random.sample(rows,n);x=solve([r[:n] for r in sub],[r[n] for r in sub],p)
            if x is None or rank([r[:n] for r in sub],p)<n: continue
            if sum(sum(a*b for a,b in zip(r[:n],x))%p==r[n]%p for r in rows)==len(rows)-3: found=x;break
        res.append(found);mods.append(p)
    return ','.join(str(crt([r[i] for r in res],mods)[0]) for i in range(len(res[0])))
@reg('Archive of Echoes: Broken Directory')
def echoes(*obs):
    files=dict(zip(NAMES,obs));card=[v for v in obs if isinstance(v,dict)][0];cands=[]
    for name,b in files.items():
        if isinstance(b,dict) or len(b)<8: continue
        for rev in 'AB':
            if rev=='A': par,ordn,L,crc=b[0],b[1],int.from_bytes(b[2:4],'little'),int.from_bytes(b[4:8],'little')
            else: crc,ordn,par,L=int.from_bytes(b[0:4],'big'),b[4],b[5],int.from_bytes(b[6:8],'big')
            pl=b[8:]
            if len(pl)!=L or L%2: continue
            k=(par^(ordn*29))&255;pl=bytes(x^k for x in pl);d=[];ok=True
            for i in range(0,L,2):
                c,v=(pl[i],pl[i+1]) if rev=='A' else (pl[i+1],pl[i])
                if c==0: ok=False;break
                d+=[v]*c
            if not ok: continue
            prev=0;pt=bytearray()
            for x in d: prev^=x;pt.append(prev)
            if zlib.crc32(bytes(pt))==crc: cands.append((ordn,par,crc,bytes(pt)))
    cands=list(set(cands));N=card['blocks'];sols=[]
    def dfs(i,par,acc):
        if i==N:
            if par is not None and acc[-1][2]==card['terminal_crc32']:
                full=b''.join(c[3] for c in acc)
                if hashlib.sha256(full).hexdigest()==card['archive_sha256']: sols.append(full)
            return
        for c in cands:
            if c[0]==i%8 and c[1]==par: dfs(i+1,c[2]&255,acc+[c])
    dfs(0,0,[]);assert len(sols)==1,len(sols)
    return sols[0].decode()
def _line_pats(runs,n):
    out=[]
    def rec(i,pos,mask):
        if i==len(runs): out.append(mask);return
        rest=sum(runs[i+1:])+len(runs)-i-1
        for s in range(pos,n-rest-runs[i]+1):
            rec(i+1,s+runs[i]+1,mask|(((1<<runs[i])-1)<<s))
    rec(0,0,0);return out
def _clue_opts(c,n):
    runs=c['runs'];miss=[i for i,v in enumerate(runs) if v is None];rem=c['total']-sum(v for v in runs if v is not None)
    if not miss: return [runs]
    opts=[]
    def rec(k,left,cur):
        if k==len(miss)-1:
            if left>=1: r=list(runs);vals=cur+[left]
            else: return
            for i,v in zip(miss,vals): r[i]=v
            opts.append(r);return
        for v in range(1,left):
            rec(k+1,left-v,cur+[v])
    rec(0,rem,[]);return opts
@reg('Ivory Mosaic: Missing Runs')
def nonogram(j):
    n=j['size'];full=(1<<n)-1
    R=[list({p for o in _clue_opts(c,n) for p in _line_pats(o,n)}) for c in j['rows']]
    C=[list({p for o in _clue_opts(c,n) for p in _line_pats(o,n)}) for c in j['columns']]
    sols=[]
    def propagate(R,C):
        R=[list(x) for x in R];C=[list(x) for x in C]
        changed=True
        while changed:
            changed=False
            # known cells from rows
            for r in range(n):
                if not R[r]: return None
            for c in range(n):
                if not C[c]: return None
            # row-forced
            one=[0]*n;zero=[0]*n
            for r in range(n):
                a=full;o=0
                for p in R[r]: a&=p;o|=p
                one[r]=a;zero[r]=full&~o
            for c in range(n):
                req1=sum(((one[r]>>c)&1)<<r for r in range(n));req0=sum(((zero[r]>>c)&1)<<r for r in range(n))
                nl=[p for p in C[c] if p&req1==req1 and p&req0==0]
                if len(nl)!=len(C[c]): C[c]=nl;changed=True
                if not nl: return None
            onec=[0]*n;zeroc=[0]*n
            for c in range(n):
                a=full;o=0
                for p in C[c]: a&=p;o|=p
                onec[c]=a;zeroc[c]=full&~o
            for r in range(n):
                req1=sum(((onec[c]>>r)&1)<<c for c in range(n));req0=sum(((zeroc[c]>>r)&1)<<c for c in range(n))
                nl=[p for p in R[r] if p&req1==req1 and p&req0==0]
                if len(nl)!=len(R[r]): R[r]=nl;changed=True
                if not nl: return None
        return R,C
    def check(rows):
        h=n//2;q=[0,0,0,0]
        for r in range(n):
            for c in range(n):
                if rows[r]>>c&1: q[(r>=h)*2+(c>=h)]+=1
        d1=sum(rows[i]>>i&1 for i in range(n));d2=sum(rows[i]>>(n-1-i)&1 for i in range(n))
        return q==j['quadrants'] and [d1,d2]==j['diagonals']
    def dfs(R,C):
        st=propagate(R,C)
        if st is None: return
        R,C=st
        if all(len(x)==1 for x in R):
            rows=[x[0] for x in R]
            if all(sum(((rows[r]>>c)&1)<<r for r in range(n)) in C[c] for c in range(n)) and check(rows): sols.append(rows)
            return
        i=min((k for k in range(n) if len(R[k])>1),key=lambda k:len(R[k]))
        for p in R[i]:
            R2=list(R);R2[i]=[p];dfs(R2,C)
            if len(sols)>1: return
    dfs(R,C);assert len(sols)==1,len(sols)
    return ''.join(str(sols[0][r]>>c&1) for r in range(n) for c in range(n))
@reg('Projective Alphabet')
def projective(j):
    p=j['p'];INFV=p;pr=j['probes']
    def f(m,x):
        a,b,c,d=m
        if x==INFV: num,den=a,c
        else: num,den=(a*x+b)%p,(c*x+d)%p
        return INFV if den==0 else num*pow(den,p-2,p)%p
    best=None;fin=[q for q in pr if q[0]!=INFV and q[1]!=INFV]
    for _ in range(4000):
        sub=random.sample(fin,3)
        # a x + b - c x y = d y with d=1
        s=solve([[x,1,(-x*y)%p] for x,y in sub],[y for x,y in sub],p)
        if s is None: continue
        m=(s[0],s[1],s[2],1)
        if (m[0]*m[3]-m[1]*m[2])%p==0: continue
        k=sum(f(m,x)==y for x,y in pr)
        if best is None or k>best[0]: best=(k,m)
        if k>=len(pr)-9: break
    m=best[1];inv={f(m,x):x for x in range(p+1)}
    return bytes(inv[y] for y in j['target']).rstrip(b'\0').decode()


# ===================== STAGE 1: DISPATCH key =====================
def isprime_(n):
    if n<2: return False
    i=2
    while i*i<=n:
        if n%i==0: return False
        i+=1
    return True

def stage1(d):
    # 1. modulus: the prime that satisfies the most bench rows (a*b+c = r mod p)
    B=d['bench'];best=None
    for p in range(1000,200000):
        if not isprime_(p): continue
        k=sum((a*b+c)%p==r for a,b,c,r in B)
        if best is None or k>best[0]: best=(k,p)
    P=best[1];print('[stage1] modulus',P,'(%d/%d bench rows)'%(best[0],len(B)))
    i2=pow(2,P-2,P);polys=[]
    for si,s in enumerate(d['streams']):
        C=s['calibration']   # rows: x, tag, y, export
        # 2. tag = tA + tB*x and export = eA + eB*y (a few rows are faulty -> RANSAC)
        (tA,tB),_=ransac([(r[0],r[1]) for r in C],1,P,2000,len(C)-2)
        (eA,eB),_=ransac([(r[2],r[3]) for r in C],1,P,2000,len(C)-2)
        itB,ieB=pow(tB,P-2,P),pow(eB,P-2,P)
        pts=[]
        for t,es,ep in s['samples']:
            x=(t-tA)*itB%P
            pts.append((x,(es-eA)*ieB%P,(ep-eA)*ieB%P))   # x, a+b, a*b
        # 3. sum is a degree-9 poly, product degree-18 (corrupt samples rejected by RANSAC)
        S,_=ransac([(x,a) for x,a,b in pts],9,P,3000,len(pts)-4)
        Pr,_=ransac([(x,b) for x,a,b in pts],18,P,3000,len(pts)-4)
        # 4. split with a polynomial square root of S^2-4Pr
        D=[(u-4*v)%P for u,v in zip(pmul(S,S,P),Pr)];R=psqrt(D,P)
        A=[(a+r)*i2%P for a,r in zip(S,R)];Bq=[(a-r)*i2%P for a,r in zip(S,R)]
        polys.append((A,Bq))
    # 5. coefficients -> big-endian u16 blob -> [len][data][crc32]
    for o0 in itertools.permutations([0,1]):
        for o1 in itertools.permutations([0,1]):
            seq=[polys[0][o0[0]],polys[0][o0[1]],polys[1][o1[0]],polys[1][o1[1]]]
            if any(v>=65536 for q in seq for v in q): continue
            blob=b''.join(struct.pack('>H',v) for q in seq for v in q)
            L=struct.unpack('>H',blob[:2])[0];data=blob[2:2+L]
            if len(blob)>=6+L and zlib.crc32(data)==int.from_bytes(blob[2+L:6+L],'big'):
                return data.decode()
    raise SystemExit('stage1 failed')


# ===================== STAGE 2: archive chain =====================
def dec(d,i,prev):
    ct=bytes.fromhex(d['archive']['entries'][i-1])
    ks=hashlib.shake_256(b'FC'+struct.pack('>I',i)+prev.encode()).digest(len(ct))
    return zlib.decompress(bytes(a^b for a,b in zip(ct,ks))).decode()

def norm(o):
    if 'json' in o:
        v=o['json']
        if isinstance(v,str):
            try: v=json.loads(v)
            except Exception: v=ast.literal_eval(v)
        return v
    if 'base64' in o: return base64.b64decode(o['base64'])
    if 'hex' in o: return bytes.fromhex(o['hex'])
    if 'text' in o: return o['text']
    raise Exception('unknown observation '+str(list(o)))

def main():
    global NAMES,SPEC
    d=json.load(open(sys.argv[1] if len(sys.argv)>1 else 'Ferrite_Cathedral.json'))
    random.seed(1337)
    prev=stage1(d);print('[stage1]',prev)
    n=1;total=len(d['archive']['entries'])
    while True:
        t=dec(d,n,prev)
        if not t.startswith('{'):
            print('\n[+] FLAG:',t.strip());return
        r=json.loads(t);ans=[]
        for c in r['cryptograms']:
            f=REG[c['record']];SPEC=c['specification']
            NAMES=[o['name'] for o in c['observations']];obs=[norm(o) for o in c['observations']]
            globals()['NAMES']=NAMES;globals()['SPEC']=SPEC
            a=f(*obs)
            for o in obs:
                h=o.get('answer_sha256') if isinstance(o,dict) else None
                if h: assert hashlib.sha256(a.encode()).hexdigest()==h,('sha mismatch',n,c['record'])
            ans.append(a)
        print('[folio %02d/%d] %s'%(n,total-1,' + '.join(c['record'] for c in r['cryptograms'])))
        prev='\n'.join(ans);n+=1

if __name__=='__main__':
    sys.setrecursionlimit(100000)
    main()
