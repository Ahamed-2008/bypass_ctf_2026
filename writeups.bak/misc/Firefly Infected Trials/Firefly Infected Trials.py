#!/usr/bin/env python3
"""Firefly Infected Trials - full solver.

Runs the whole chain: 33 puzzles, sealed archive, 20 records, flag.
Usage: python3 'Firefly Infected Trials.py' [path/to/Firefly_Infected_Trials.json]
Needs: numpy, gcc (for the placement search).
"""
import base64
import hmac, base64, zlib
import json, hashlib, struct, os
import json, hashlib, struct, zlib, os
import numpy as np
import random
import subprocess, tempfile
from collections import Counter
from collections import deque
from functools import lru_cache
from itertools import combinations
from itertools import combinations, permutations
from itertools import permutations
from itertools import product
from itertools import product, combinations
from math import gcd
from math import prod
import sys, os, re, tempfile, subprocess
SRC_PATH = sys.argv[1] if len(sys.argv) > 1 else '/home/beast/voice/Firefly_Infected_Trials(5).json'

"""Shared helpers: register decryptor for Firefly Infected Trials."""
SRC=SRC_PATH
OUT=tempfile.mkdtemp(prefix='firefly_')
D=json.load(open(SRC))
SEALED={e['number']:e for e in D['sealed_experiments']}
def canon(x): return json.dumps(x,separators=(',',':'),ensure_ascii=True).encode()
def unseal(n,prev):
    """Return plaintext bytes of experiment n if prev is the right answer, else None."""
    e=SEALED[n]; k=hashlib.sha256(canon(prev)).digest(); nonce=bytes.fromhex(e['nonce'])
    c=bytes.fromhex(e['ciphertext']); s=b''; i=0
    while len(s)<len(c):
        s+=hashlib.sha3_256(k+nonce+struct.pack('>I',i)).digest(); i+=1
    p=bytes(a^b for a,b in zip(c,s))
    return p if hashlib.sha256(p).hexdigest()==e['digest'] else None
def page(n):
    if n==1: return D['first_experiment']
    return json.load(open(f'{OUT}/page{n:02d}.json'))
def submit(n,ans):
    """ans solves page n; unseal and save page n+1."""
    p=unseal(n+1,ans)
    if p is None: print(f'page {n}: answer REJECTED (digest mismatch)'); return False
    json.dump(ans,open(f'{OUT}/answer{n:02d}.json','w'),separators=(',',':'))
    ext='json' if p[:1]==b'{' else 'txt'
    open(f'{OUT}/page{n+1:02d}.{ext}','wb').write(p)
    print(f'page {n}: OK -> page {n+1} ({len(p)} bytes)')
    show(n+1) if ext=='json' else print(p)
    return True
def show(n):
    d=page(n)
    for k,v in d.items():
        if k!='data': print(f'{k}: {v}')
    for k,v in d['data'].items():
        r=repr(v); print(f'  data.{k} {type(v).__name__} len={len(v) if hasattr(v,"__len__") else ""}: {r[:700]}')

def solve(A,b,p):
    """One solution of A x = b mod p (free vars 0) or None."""
    M=[list(r)+[v] for r,v in zip(A,b)]; n=len(A[0]); piv=[]; r=0
    for c in range(n):
        k=next((i for i in range(r,len(M)) if M[i][c]%p),None)
        if k is None: continue
        M[r],M[k]=M[k],M[r]; iv=pow(M[r][c],-1,p); M[r]=[v*iv%p for v in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][c]%p: q=M[i][c]; M[i]=[(x-q*y)%p for x,y in zip(M[i],M[r])]
        piv.append(c); r+=1
        if r==len(M): break
    if any(row[n]%p for row in M[r:]): return None
    x=[0]*n
    for i,c in enumerate(piv): x[c]=M[i][n]
    return x
def ev(f,x,p):
    r=0
    for c in reversed(f): r=(r*x+c)%p
    return r
def pmul(a,b,p):
    r=[0]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b): r[i+j]=(r[i+j]+x*y)%p
    return r
def pdivmod(a,b,p):
    a=a[:]; q=[0]*max(1,len(a)-len(b)+1); iv=pow(b[-1],-1,p)
    for i in range(len(a)-len(b),-1,-1):
        q[i]=a[i+len(b)-1]*iv%p
        for j,y in enumerate(b): a[i+j]=(a[i+j]-q[i]*y)%p
    return q,a[:len(b)-1]
def interp(pts,p): return solve([[pow(x,i,p) for i in range(len(pts))] for x,_ in pts],[y for _,y in pts],p)
def bw(pts,k,e,p):
    """Berlekamp-Welch: degree<k polynomial with at most e errors."""
    A=[[pow(x,i,p) for i in range(k+e)]+[-y*pow(x,i,p)%p for i in range(e)] for x,y in pts]
    s=solve(A,[y*pow(x,e,p)%p for x,y in pts],p)
    if s is None: return None
    q,r=pdivmod(s[:k+e],s[k+e:]+[1],p)
    return None if any(r) else q[:k]

"""Second set: chain decryptor (SHAKE256 stream + zlib)."""
ADIR=OUT+'/archive'
def init_t_core():
    global R, C, ARC
    R=json.load(open(ADIR+'/restored.json')); C=R['configuration']; ARC=[bytes.fromhex(x) for x in R['archive']]
def unseal2(seq,prev):
    c=ARC[seq-1]; s=hashlib.shake_256(C['domain'].encode('ascii')+struct.pack('>I',seq)+prev.encode()).digest(len(c))
    z=bytes(a^b for a,b in zip(c,s))
    try:
        o=zlib.decompressobj(); p=o.decompress(z,1<<24); return p if o.eof else None
    except zlib.error: return None
def rec(n): return json.load(open(f'{ADIR}/rec{n:02d}.json'))
def submit2(n,answers):
    """answers: list of canonical strings (or one str) solving record n (0 = dispatch)."""
    prev=answers if isinstance(answers,str) else '\n'.join(answers)
    p=unseal2(n+1,prev) if n<len(ARC) else None
    if p is None: print(f'record {n}: REJECTED'); return False
    open(f'{ADIR}/prev{n:02d}.txt','w').write(prev)
    try: json.loads(p); ext='json'
    except ValueError: ext='txt'
    open(f'{ADIR}/rec{n+1:02d}.{ext}','wb').write(p); print(f'record {n}: OK -> record {n+1} ({len(p)} bytes)')
    if ext=='json': show2(n+1)
    else: print(p[:500])
    return True
def show2(n):
    d=rec(n)
    for k,v in d.items():
        if k!='cases': print(f'{k}: {v}')
        else:
            print('cases',len(v)); print(json.dumps(v[0])[:3500])

def stage_s01():
    d=page(1)['data']; n=d['input_count']
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    ans=[]
    for i,(a,b) in enumerate(d['wires']):
        sc=sorted((sum(f(r[a],r[b])!=r[n+i] for r in d['trace']),o) for o,f in OPS.items())
        print(i,sc[:3]); ans.append(sc[0][1])
    submit(1,ans)


def stage_s02():
    d=page(2)['data']
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    ans=[];tot=0
    for j,o in enumerate(d['operations']):
        sc=sorted((sum(OPS[o](x[a],x[b])!=y[j] for x,y in d['observations']),[a,b]) for a,b in combinations(range(d['inputs']),2))
        tot+=sc[0][0]
        if sc[1][0]-sc[0][0]<4: print('ambiguous',j,sc[:3])
        ans.append(sc[0][1])
    print('errors',tot); submit(2,ans)


def stage_s03():
    d=page(3)['data']; n=d['input_count']
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'XNOR':lambda a,b:1-(a^b)}
    fx=dict(map(tuple,d['fixed'])); sols=[]
    for ops in product(OPS,repeat=len(d['edges'])):
        if any(ops[i]!=o for i,o in fx.items()): continue
        ok=True
        for x,y in d['probes']:
            w=list(x)
            for (a,b),o in zip(d['edges'],ops): w.append(OPS[o](w[a],w[b]))
            if [w[t] for t in d['taps']]!=y: ok=False;break
        if ok: sols.append(list(ops))
    print(len(sols),sols)
    for s in sols:
        if submit(3,s): break


def stage_s04():
    d=page(4)['data']; ops=d['operations']
    def fwd(w,o):
        t,a,b,c=o
        if t=='CNOT': w[c]^=w[a]
        elif t=='TOFFOLI': w[c]^=w[a]&w[b]
        elif w[a]: w[b],w[c]=w[c],w[b]
    cands={}
    for p in permutations(ops):
        ok=True
        for x,y in d['probes']:
            w=list(x)
            for o in p: fwd(w,o)
            if w!=y: ok=False;break
        if ok:
            w=list(d['terminal'])
            for o in reversed(p): fwd(w,o)
            cands[tuple(w)]=cands.get(tuple(w),0)+1
    print(cands)
    for c in cands:
        if submit(4,list(c)): break


def stage_s05():
    d=page(5)['data']; n=d['input_count']
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    opt=[]
    for i,(a,b) in enumerate(d['edges']):
        c=[o for o,f in OPS.items() if all(f((x+y)[a],(x+y)[b])==y[i] for x,y in d['observations'])]
        opt.append(c); print(i,d['nominal'][i],c)
    for s in product(*opt):
        ans=[[i,o] for i,o in enumerate(s) if o!=d['nominal'][i]]
        if len(ans)==2 and submit(5,ans): break


def stage_s06():
    d=page(6)['data']; T=d['truth']; n=d['variables']
    u={}
    def b(s,l):
        if len(s)==1: return s
        h=len(s)//2; x=b(s[:h],l+1); y=b(s[h:],l+1)
        if x==y: return x
        return u.setdefault((l,x,y),(l,len(u)))
    b(T,0)
    ans=[sum(k[0]==i for k in u) for i in range(n)]
    print(ans); submit(6,ans)


def stage_s07():
    d=page(7)['data']; N=d['input_true_numerators']; n=len(N)
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    tot=0
    for x in product((0,1),repeat=n):
        w=list(x)
        for (a,b),o in zip(d['edges'],d['operations']): w.append(OPS[o](w[a],w[b]))
        if w[-1]:
            p=1
            for v,q in zip(x,N): p*=q if v else 10-q
            tot+=p
    D_=10**n; g=gcd(tot,D_); ans=[tot//g,D_//g]
    print(ans); submit(7,ans)


def stage_s08():
    d=page(8)['data']; T=set(d['true_minterms']); DC=set(d['dont_care'])
    imps=[]
    for t in product('-01',repeat=d['variables']):
        s=''.join(t); c={m for m in range(32) if all(a=='-' or a==b for a,b in zip(s,f'{m:05b}'))}
        if c<=T|DC and c&T: imps.append((s,c))
    primes=[(s,c) for s,c in imps if not any(c<c2 for _,c2 in imps)]
    print(len(imps),len(primes))
    for k in range(1,15):
        best=None
        for co in combinations(primes,k):
            if T<=set().union(*(c for _,c in co)):
                key=(sum(ch!='-' for s,_ in co for ch in s),sorted(s for s,_ in co))
                if best is None or key<best: best=key
        if best: break
    ans=[k,best[0],best[1]]; print(ans); submit(8,ans)


def stage_s09():
    d=page(9)['data']; n=d['variables']; fx=dict(map(tuple,d['fixed'])); free=[i for i in range(n) if i not in fx]
    sols=[]
    def ok(a): 
        for c in d['clauses']:
            if not any(a[abs(l)-1]==(l>0) for l in c): return False
        return True
    for bits in product((0,1),repeat=len(free)):
        a=[0]*n
        for i,v in fx.items(): a[i]=v
        for i,v in zip(free,bits): a[i]=v
        if ok(a): sols.append(a)
    print(len(sols),sols[:5])
    for s in sols:
        if submit(9,s): break


def stage_s10():
    d=page(10)['data']
    OPS={'MIN':min,'MAX':max,'ADD3':lambda a,b:(a+b)%3,'MUL3':lambda a,b:a*b%3,'SUB3':lambda a,b:(a-b)%3,'EQ':lambda a,b:int(a==b)}
    ans=[];tot=0
    for i,(a,b) in enumerate(d['edges']):
        sc=sorted((sum(f((x+y)[a],(x+y)[b])!=y[i] for x,y in d['probes']),o) for o,f in OPS.items())
        if sc[1][0]-sc[0][0]<8: print('close',i,sc[:3])
        tot+=sc[0][0]; ans.append(sc[0][1])
    print('errors',tot,ans); submit(10,ans)


def stage_s11():
    d=page(11)['data']; P=d['probes']; n=d['inputs']
    ans=[];tot=0
    for i in range(len(P[0][1])):
        sc=sorted((sum((x[a] if x[c] else x[b])!=y[i] for x,y in P),[a,b,c]) for a,b,c in permutations(range(n),3))
        if sc[1][0]-sc[0][0]<8: print('close',i,sc[:3])
        tot+=sc[0][0]; ans.append(sc[0][1])
    print('errors',tot,ans); submit(11,ans)


def stage_s12():
    d=page(12)['data']; v=list(d['terminal']); C=d['comparators']; S=d['swap_bits']
    for (a,b),s in reversed(list(zip(C,S))):
        if s=='1': v[a],v[b]=v[b],v[a]
    w=list(v); bits=''
    for a,b in C:
        s=w[a]>w[b]; bits+=str(int(s))
        if s: w[a],w[b]=w[b],w[a]
    print(v,'forward check',bits==S and w==d['terminal']); submit(12,v)


def stage_s13():
    d=page(13)['data']; M=d['modulus'];K=d['kernel']
    def mod(a):
        while a.bit_length()>=M.bit_length(): a^=M<<(a.bit_length()-M.bit_length())
        return a
    def mul(a,b):
        r=0
        while b:
            if b&1: r^=a
            a<<=1;b>>=1
        return mod(r)
    def inv(a):
        r0,r1,s0,s1=M,a,0,1
        while r1:
            q,r=0,r0
            while r.bit_length()>=r1.bit_length():
                sh=r.bit_length()-r1.bit_length(); q^=1<<sh; r^=r1<<sh
            t=0;b=q;a_=s1
            while b:
                if b&1:t^=a_
                a_<<=1;b>>=1
            r0,r1,s0,s1=r1,r,s1,s0^t
        assert r0==1; return mod(s0)
    I=inv(K); assert mul(I,K)==1
    x=[mul(o,I) for o in d['outputs']]; assert [mul(v,K) for v in x]==d['outputs']
    print(x); submit(13,x)


def stage_s14():
    d=page(14)['data']; pin=dict(map(tuple,d['pinned'])); n=len(d['inputs'])
    def fp(v):
        s=[pin.get(i,v) for i in range(n)]
        while 1:
            t=[pin[i] if i in pin else (any if o=='OR' else all)(s[j] for j in I) for i,(I,o) in enumerate(zip(d['inputs'],d['operations']))]
            t=[int(x) for x in t]
            if t==s: return s
            s=t
    a=[fp(0),fp(1)]; print(a); submit(14,a)


def stage_s15():
    d=page(15)['data']; c=t=0
    for a in product((0,1),repeat=d['variables']):
        if all(any(a[abs(l)-1]==(l>0) for l in cl) for cl in d['clauses']):
            c+=1; t+=prod(w for w,x in zip(d['true_weights'],a) if x)
    print([c,t]); submit(15,[c,t])


def stage_s16():
    d=page(16)['data']; n=d['input_count']; E=d['edges']; O=d['operations']; DL=d['delays']
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    def sim(affected_on_assign,net_change):
        w=[0]*n
        for (a,b),o in zip(E,O): w.append(OPS[o](w[a],w[b]))
        q={}
        for t,i,v in d['input_events']: q.setdefault(t,[]).append((i,v))
        last=len(w)-1; out=[]
        while q:
            t=min(q); ev=q.pop(t); old=list(w); ch=set()
            for i,v in ev:
                if w[i]!=v or affected_on_assign:
                    ch.add(i)
                if w[i]!=v:
                    w[i]=v
                    if i==last: out.append([t,i,v])
            if net_change: ch={i for i in ch if w[i]!=old[i]}
            for g,(a,b) in enumerate(E):
                if a in ch or b in ch: q.setdefault(t+DL[g],[]).append((n+g,OPS[O[g]](w[a],w[b])))
        return out
    for v in product((False,True),repeat=2):
        r=sim(*v); print(v,len(r),r)
        if submit(16,r): break


def stage_s17():
    d=page(17)['data']; X=np.array([x+[1] for x,_ in d['calibration']]); Y=np.array([y for _,y in d['calibration']])
    W=np.rint(np.linalg.lstsq(X,Y,rcond=None)[0]).astype(int)
    R=Y-X@W; print('bad cells',(R!=0).sum(),'values',sorted(set(R.flatten().tolist())))
    ans=W.T.tolist(); print(ans); submit(17,ans)


def stage_s18():
    d=page(18)['data']
    sc=sorted((sum((bin(x&m).count('1')&1)^b!=y for x,y in d['rows']),m,b) for m in range(256) for b in (0,1))
    print(sc[:3]); submit(18,list(sc[0][1:]))


def stage_s19():
    d=page(19)['data']; C=d['costs']
    a=min([sum(c for i,c in enumerate(C) if m>>i&1),m] for m in range(1<<len(C)) if all(any(m>>i&1 for i in g) for g in d['groups']))
    print(a); submit(19,a)


def stage_s20():
    d=page(20)['data']; W=d['weights']
    w,m=min((-sum(c for i,c in enumerate(W) if m>>i&1),m) for m in range(1<<len(W)) if not any(m>>a&1 and m>>b&1 for a,b in d['pairs']))
    print([-w,m]); submit(20,[-w,m])


def stage_s21():
    d=page(21)['data']; S=d['spectrum']; N=len(S)
    f=[]
    for x in range(N):
        v=sum(S[m]*(-1)**(bin(x&m).count('1')) for m in range(N)); assert abs(v)==N
        f.append(0 if v>0 else 1)
    submit(21,f) or submit(21,''.join(map(str,f)))


def stage_s22():
    d=page(22)['data']; Q=d['sequence']; s0=sum(Q[i]<<i for i in range(9)); sols=[]
    for m in range(512):
        s=s0; ok=True
        for q in Q:
            if s&1!=q: ok=False;break
            s=(s>>1)|((bin(s&m).count('1')&1)<<8)
        if ok: sols.append([s0,m,s])
    print(sols)
    for a in sols:
        if submit(22,a): break


def stage_s23():
    d=page(23)['data']; I=d['inputs']; n=len(I); E=d['edges']; O=d['operations']
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    def ev(fl=None):
        w=[]
        for i in range(n+len(E)):
            v=I[i] if i<n else OPS[O[i-n]](w[E[i-n][0]],w[E[i-n][1]])
            w.append(v^(i==fl))
        return w
    b=ev(); T=n+len(E)
    a=[sum((x!=y)<<i for i,(x,y) in enumerate(zip(ev(f),b))) for f in range(T)]
    print(a); submit(23,a) or submit(23,a[n:])


def stage_s24():
    d=page(24)['data']; A,B=d['A'],d['B']; seen=set(); L=[]
    for x in range(len(A)):
        k=0
        while x not in seen: seen.add(x); x=B[A[x]]; k+=1
        if k: L.append(k)
    L.sort(); print(L,sum(L)); submit(24,L)


def stage_s25():
    d=page(25)['data']; T,O=d['transition'],d['output']; n=len(O)
    def dist(i,j):
        """BFS over state pairs: shortest, then lexicographically first word; None if equivalent."""
        q=deque([(i,j,'')]); seen={(i,j)}
        while q:
            a,b,w=q.popleft()
            if O[a]!=O[b]: return w
            for c in (0,1):
                p=(T[a][c],T[b][c])
                if p not in seen: seen.add(p); q.append((*p,w+str(c)))
        return None
    P=[(i,j,dist(i,j)) for i,j in combinations(range(n),2)]; print(P)
    f=lambda w: None if w is None else [int(c) for c in w]
    for a in ([w for *_,w in P],[[i,j,w] for i,j,w in P],[[[i,j],w] for i,j,w in P],[f(w) for *_,w in P],[[i,j,f(w)] for i,j,w in P]):
        if submit(25,a): break


def stage_s26():
    d=page(26)['data']; n=d['variables']; M=d['monomial_masks']
    f=[sum(x&m==m for m in M)&1 for x in range(1<<n)]
    a=[sum(f[x]!=f[x^(1<<i)] for x in range(1<<n)) for i in range(n)]
    print(a); submit(26,a)


def stage_s27():
    d=page(27)['data']; n=d['inputs']; G=len(d['ops'])
    OPS={'AND':lambda a,b:a&b,'OR':lambda a,b:a|b,'XOR':lambda a,b:a^b,'NAND':lambda a,b:1-(a&b),'NOR':lambda a,b:1-(a|b),'XNOR':lambda a,b:1-(a^b)}
    W=[]
    for x,_ in d['observations']:
        w=list(x)
        for (a,b),o in zip(d['edges'],d['ops']): w.append(OPS[o](w[a],w[b]))
        W.append(w[n:])
    tr=[tuple(r[g] for r in W) for g in range(G)]
    ob=[tuple(y[c] for _,y in d['observations']) for c in range(G)]
    a=[tr.index(o) for o in ob]
    print(a); submit(27,a) or submit(27,[v+n for v in a])


def stage_s28():
    d=page(28)['data']; N=d['nodes']
    a=[(N[x]^N[y]).bit_count() for x,y in d['edges']]
    print(a); submit(28,a)


def stage_s29():
    d=page(29)['data']; s=d['initial']; seen={}; i=0
    while s not in seen:
        seen[s]=i; i+=1
        s=sum((((s&m).bit_count()&1)^(d['bias']>>k&1))<<k for k,m in enumerate(d['masks']))
    a=[s,seen[s],i-seen[s]]; print(a); submit(29,a)


def stage_s30():
    d=page(30)['data']; n=d['variables']; F=(1<<n)-1
    S=[x for x in range(1<<n) if all(any((x>>(abs(l)-1)&1)==(l>0) for l in c) for c in d['clauses'])]
    t=F; f=F
    for x in S: t&=x; f&=~x&F
    a=[t,f,len(S)]; print(a); submit(30,a)


def stage_s31():
    d=page(31)['data']; T=d['transition']; P=10**9+7; v=[0]*len(T); v[0]=1; a=[]
    for _ in range(45):
        w=[0]*len(T)
        for s,c in enumerate(v):
            for t in T[s]: w[t]=(w[t]+c)%P
        v=w; a.append(sum(v[s] for s in d['accepting'])%P)
    print(a); submit(31,a)


def stage_s32():
    d=page(32)['data']
    a=min([sum(w for g,t,w,o in zip(d['groups'],d['thresholds'],d['weights'],d['observed']) if int(sum(m>>i&1 for i in g)>=t)!=o),m] for m in range(1<<d['variables']))
    print(a); submit(32,a)


def stage_s33():
    d=page(33)['data']
    a=[m for m in range(1<<d['variables']) if all(((m>>x)^(m>>y))&1==v for x,y,v in d['constraints'])]
    print(a); submit(33,a)


def stage_s34_archive():
    """Restore the sealed archive using the page-34 token."""
    A=D['sealed_archive']; de=A['descriptor']; tok=open(OUT+'/page34.txt','rb').read()
    raw=A['data']
    c=bytes.fromhex(raw) if all(ch in '0123456789abcdef' for ch in raw) else base64.b64decode(raw,validate=True)
    k=hashlib.sha256(tok).digest(); nonce=bytes.fromhex(de['nonce']); s=bytearray(); i=0
    while len(s)<len(c): s+=hmac.new(k,nonce+struct.pack('>I',i),hashlib.sha256).digest(); i+=1
    z=bytes(a^b for a,b in zip(c,s))
    o=zlib.decompressobj(); p=o.decompress(z,4*de['bytes'])
    print('len',len(p),'expected',de['bytes'],'eof',o.eof)
    ok=len(p)==de['bytes'] and hashlib.sha256(p).hexdigest()==de['sha256']; print('sha256 match',ok)
    if ok:
        os.makedirs(OUT+'/archive',exist_ok=True)
        open(OUT+'/archive/restored.json','wb').write(p); print('saved',OUT+'/archive/restored.json')


def stage_t00():
    M=[int(x,16) for x in R['mask_rows']]; blocks=[]
    for ob in R['observations']:
        piv={}; bad=0
        for r,p in ob:
            v=M[r]|(p<<64)
            for b in sorted(piv,reverse=True):
                if v>>b&1: v^=piv[b]
            lo=v&((1<<64)-1)
            if not lo: bad+=v>>64; continue
            b=lo.bit_length()-1
            for q in piv:
                if piv[q]>>b&1: piv[q]^=v
            piv[b]=v
        free=[i for i in range(64) if i not in piv]; opts=[]
        if len(free)<=16:
            for bits in product((0,1),repeat=len(free)):
                x=sum(b<<f for b,f in zip(bits,free))
                y=x
                for b,v in piv.items():
                    if ((v&((1<<64)-1)&x).bit_count()&1)^(v>>64): y|=1<<b
                opts.append(y.to_bytes(8,'little'))
        print('obs',len(ob),'rank',len(piv),'inconsistent',bad,'options',len(opts)); blocks.append(opts)
    n=0
    for combo in product(*blocks):
        t=b''.join(combo)[:C['dispatch_bytes']]; n+=1
        if zlib.crc32(t)==C['dispatch_crc']: print('CRC OK',t); submit2(0,t.decode()); break
        if n>5_000_000: print('too many combos'); break
    else: print('no CRC match',n,[b''.join(c[0] for c in blocks if c)])


def stage_t01():
    c0,c1=rec(1)['cases']
    d=c0['observations'][0]['json']; n=d['width']; F=(1<<n)-1
    rol=lambda x,k:((x<<k)|(x>>(n-k)))&F if k else x
    def f(rule,b):
        L=rol(b,1); Rr=rol(b,n-1); o=0            # left neighbour = bit i-1, right = bit i+1
        for idx in range(8):
            if rule>>idx&1: o|=(L if idx&4 else ~L)&(b if idx&2 else ~b)&(Rr if idx&1 else ~Rr)
        return o&F
    def fw(r,a,b,k):
        for _ in range(k): a,b=b,a^f(r,b)
        return a,b
    sols=[]
    for r in range(256):
        for k in range(n):
            if all(tuple(rol(x,k) for x in fw(r,*c['initial'],c['steps']))==tuple(c['exported']) for c in d['calibration']): sols.append((r,k))
    print('rule/int-rol',sols)
    par=c1['observations'][0]['json']; W=par['width']; N=W*W; kn={int(k):v for k,v in par['known'].items()}
    piv={}
    rows=[(1<<i)|(v<<N) for i,v in kn.items()]+[sum(1<<c for c in p['cells'])|(p['parity']<<N) for p in par['parities']]
    for v in rows:
        for b in piv:
            if v>>b&1: v^=piv[b]
        lo=v&((1<<N)-1)
        if not lo: assert v==0,'inconsistent'; continue
        b=lo.bit_length()-1
        for q in piv:
            if piv[q]>>b&1: piv[q]^=v
        piv[b]=v
    img=''.join(str(piv[i]>>N) for i in range(N)); print('rank',len(piv),'crc',zlib.crc32(img.encode())==par['checksum'])
    for r,k in sols:
        a,b=(rol(x,(n-k)%n) for x in d['exported_terminal'])
        for _ in range(d['main_steps']): a,b=b^f(r,a),a
        assert tuple(rol(x,k) for x in fw(r,a,b,d['main_steps']))==tuple(d['exported_terminal'])
        for kk in (k,(n-k)%n):
            if submit2(1,[f'{r},{kk},{a},{b}',img]): print((r,kk,a,b)); return


def stage_t02():
    c0,c1=rec(2)['cases']; d=c0['observations'][0]['json']; p=d['modulus']
    rows=[(r['x'],r['unordered_pair']) for r in d['rows'] if r.get('unordered_pair')]; print('usable',len(rows))
    S=bw([(x,sum(v)%p) for x,v in rows],8,9,p); P=bw([(x,v[0]*v[1]%p) for x,v in rows],15,9,p)
    bs={x for x,v in rows if ev(S,x,p)!=sum(v)%p}; bp={x for x,v in rows if ev(P,x,p)!=v[0]*v[1]%p}; print('bad',sorted(bs),bs==bp)
    SS=pmul(S,S,p); D=[(a-4*b)%p for a,b in zip(SS,P)]           # (f-g)^2
    def psqrt(D):
        m=(len(D)-1)//2; r=next(t for t in range(1,p) if t*t%p==D[-1]); q=[0]*(m+1); q[m]=r; iv=pow(2*r,-1,p)
        for i in range(1,m+1):
            s=sum(q[m-j]*q[m-i+j] for j in range(1,i))
            q[m-i]=(D[2*m-i]-s)*iv%p
        assert pmul(q,q,p)==D; return q
    q=psqrt(D); h=pow(2,-1,p); f=[(a+b)*h%p for a,b in zip(S,q)]; g=[(a-b)*h%p for a,b in zip(S,q)]
    assert all(sorted((ev(f,x,p),ev(g,x,p)))==sorted(v) for x,v in rows if x not in bs)
    J=lambda a:','.join(map(str,a)); a0='|'.join([*map(J,sorted([f,g])),J(sorted(bs))])
    e=c1['observations'][0]['json']; T,E,O=e['transition_cost'],e['emission_cost'],e['observations']; n=len(T); INF=10**9
    B=[INF]*n; B[e['terminal']]=0; H=[B]
    for o in reversed(O[1:]): B=[min(T[i][j]+E[j][o]+B[j] for j in range(n)) for i in range(n)]; H.append(B)
    H.reverse(); s=e['start']; path=[]; cost=0
    for t,o in enumerate(O):
        j=min(range(n),key=lambda j:(T[s][j]+E[j][o]+H[t][j],j)); cost+=T[s][j]+E[j][o]; path.append(j); s=j
    a1=f"{cost}|{''.join(e['states'][j] for j in path)}"; print(a0,a1); submit2(2,[a0,a1])


def stage_t03():
    c0,c1=rec(3)['cases']; o={x['name']:x['json'] for x in c0['observations']}
    tr=o['calibration.json']['compound_traces']; pr=o['program.json']
    N=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX']
    def step(r,n,a,b,inv=False):
        if n=='XOR': r[a]^=b
        elif n=='ADD': r[a]=(r[a]+(-b if inv else b))&255
        elif n=='ROL': k=(-b if inv else b)%8; r[a]=((r[a]<<k)|(r[a]>>(8-k)))&255
        elif n=='SWAP': r[a],r[b]=r[b],r[a]
        elif n=='MIX': r[a]=(r[a]+(-r[b] if inv else r[b]))&255
        elif n=='MUL': m=b|1; m=pow(m,-1,256) if inv else m; r[a]=r[a]*m&255
        else: r[a]^=r[b]
    ops=sorted({i[0] for t in tr for i in t['instructions']}|{i[0] for i in pr['instructions']}); print(ops)
    mx={q:max([i[2] for t in tr for i in t['instructions'] if i[0]==q]+[i[2] for i in pr['instructions'] if i[0]==q]) for q in ops}
    T=[(bytes.fromhex(t['before']),t['instructions'],bytes.fromhex(t['exported_after'])) for t in tr]
    good=[]
    for p in permutations(N):
        M=dict(zip(ops,p))
        if any(mx[q]>=20 and M[q] in('SWAP','MIX','XORMIX') for q in ops): continue
        if any(a==b for t in tr for q,a,b in t['instructions'] if M[q] in('SWAP','MIX','XORMIX')): continue
        cand=[set(range(20)) for _ in range(20)]
        for b,I,e in T:
            r=list(b)
            for q,x,y in I: step(r,M[q],x,y)
            cand=[{j for j in c if r[j]==e[s]} for s,c in enumerate(cand)]
            if not all(cand): break
        else: good.append((M,cand))
    print(len(good),good)
    M,cand=good[0]; perm=[next(iter(c)) for c in cand]; assert len(good)==1 and all(len(c)==1 for c in cand) and sorted(perm)==list(range(20))
    r=[0]*20
    for s,v in enumerate(bytes.fromhex(pr['exported_terminal'])): r[perm[s]]=v
    fin=r[:]
    for q,a,b in reversed(pr['instructions']): step(r,M[q],a,b,True)
    ini=bytes(r).hex()
    for q,a,b in pr['instructions']: step(r,M[q],a,b)
    assert r==fin
    a0=f"{ini}|{','.join(map(str,perm))}|{','.join(f'{q}:{M[q]}' for q in ops)}"
    d=c1['observations'][0]['json']; ps=sorted({i[0] for i in d['program']}|{i[0] for p in d['probes'] for i in p[1]})
    def run(r,I,m,inv=False):
        r=list(r)
        for q,a,b,c in (reversed(I) if inv else I):
            k=m[q]
            if r[b]%k<r[c]%k: r[a]=(r[a]+(-r[b] if inv else r[b]))&255
            else: r[a]^=r[c]
        return r
    ok=[m for m in (dict(zip(ps,x)) for x in permutations((3,5,7,11))) if all(run(b,I,m)==e for b,I,e in d['probes'])]; print(ps,ok)
    a1=bytes(run(d['terminal'],d['program'],ok[0],True)).hex()
    print('answer hash',hashlib.sha256(a1.encode()).hexdigest()==d['answer_sha256']); print(a0,a1); submit2(3,[a0,a1])


def stage_t04():
    c0,c1=rec(4)['cases']; d=c0['observations'][0]['json']; n=d['size']; F=(1<<n)-1
    def lines(runs,total):
        nul=[i for i,r in enumerate(runs) if r is None]; rem=total-sum(r for r in runs if r); out=[]
        def fill(k,left):
            if k==0: 
                if left==0: yield ()
                return
            for v in range(1,left-k+2):
                for t in fill(k-1,left-v): yield (v,)+t
        def place(rs,pos,m):
            if not rs: out.append(m); return
            need=sum(rs)+len(rs)-1
            for p in range(pos,n-need+1): place(rs[1:],p+rs[0]+1,m|((1<<rs[0])-1)<<p)
        for f in fill(len(nul),rem):
            rs=list(runs)
            for i,v in zip(nul,f): rs[i]=v
            place(rs,0,0)
        return sorted(set(out))
    L=[lines(x['runs'],x['total']) for x in d['rows']]+[lines(x['runs'],x['total']) for x in d['columns']]
    print('cands',[len(l) for l in L])
    hq=n//2; cell=lambda r,c:(r,c)
    groups=[([(r,c) for r in range(a,a+hq) for c in range(b,b+hq)],t) for (a,b),t in zip([(0,0),(0,hq),(hq,0),(hq,hq)],d['quadrants'])]
    groups+=[([(i,i) for i in range(n)],d['diagonals'][0]),([(i,n-1-i) for i in range(n)],d['diagonals'][1])]
    def prop(L):
        L=list(L); one=[0]*n; zero=[0]*n   # per-row masks of known cells
        ch=True
        while ch:
            ch=False
            for k in range(2*n):
                if k<n: o,z=one[k],zero[k]
                else: c=k-n; o=sum((one[r]>>c&1)<<r for r in range(n)); z=sum((zero[r]>>c&1)<<r for r in range(n))
                new=[m for m in L[k] if m&o==o and not m&z]
                if not new: return None
                if len(new)<len(L[k]): L[k]=new; ch=True
                A=F; O=0
                for m in new: A&=m; O|=m
                Z=~O&F
                if A&~o or Z&~z:
                    ch=True
                    if k<n: one[k]|=A; zero[k]|=Z
                    else:
                        for r in range(n): one[r]|=(A>>r&1)<<c; zero[r]|=(Z>>r&1)<<c
            for g,t in groups:
                a=sum(one[r]>>c&1 for r,c in g); u=[(r,c) for r,c in g if not (one[r]|zero[r])>>c&1]
                if a>t or a+len(u)<t: return None
                if u and a==t:
                    ch=True
                    for r,c in u: zero[r]|=1<<c
                elif u and a+len(u)==t:
                    ch=True
                    for r,c in u: one[r]|=1<<c
        return L,one,zero
    sols=[]; nodes=0
    def srch(L):
        pass
        R=prop(L)
        if R is None or len(sols)>1: return
        L,one,zero=R
        k=min((i for i in range(2*n) if len(L[i])>1),key=lambda i:len(L[i]),default=None)
        if k is None: sols.append(one); return
        for m in L[k]: M=list(L); M[k]=[m]; srch(M)
    srch(L); print('solutions',len(sols),'nodes')
    a0=''.join(str(r>>c&1) for r in sols[0] for c in range(n))
    for r in range(n): print(''.join('#' if sols[0][r]>>c&1 else '.' for c in range(n)))
    e=c1['observations'][0]['json']; inv={c:b for _,b,c in e['probes']}; a1=','.join(str(inv[t]) for t in e['target'])
    print('hash',hashlib.sha256(a1.encode()).hexdigest()==e['answer_sha256']); submit2(4,[a0,a1])


def stage_t05():
    exe=tempfile.mkdtemp()+'/qap'; open(exe+'.c','w').write(QAP_C); subprocess.run(['gcc','-O2','-o',exe,exe+'.c'],check=True)
    c0,c1=rec(5)['cases']; d=c0['observations'][0]['json']; it=d['items']; h=len(it)//2
    def subs(I):
        S=[(0,0,0,0)]                               # mass, flux, packed class counts, mask
        for i in I: x=it[i]; S+=[(m+x['mass'],f+x['flux'],c+(1<<(6*x['class'])),k|1<<i) for m,f,c,k in S]
        return S
    TC=sum(v<<(6*i) for i,v in enumerate(d['class_counts'])); H={}
    for m,f,c,k in subs(range(h)): H.setdefault((m,f,c),[]).append(k)
    sol=[k|q for m,f,c,k in subs(range(h,len(it))) for q in H.get((d['total_mass']-m,d['total_flux']-f,TC-c),[])]
    print('subset solutions',len(sol)); a0=','.join(sorted(it[i]['id'] for i in range(len(it)) if sol[0]>>i&1))
    e=c1['observations'][0]['json']; n=len(e['sites'])
    t=[str(n)]+[str(-1 if v is None else v) for M in (e['placement'],e['distance'],e['interaction']) for r in M for v in r]
    o=subprocess.run([exe],input=' '.join(t),capture_output=True,text=True,timeout=100).stdout.split()
    a1=o[0]; print(a0,a1,'optima',o[1]); submit2(5,[a0,a1])


def stage_t06():
    c0,c1=rec(6)['cases']; d=c0['observations'][0]['json']; w=d['weights']; n=len(w); bad=[0]*n
    for a,b in d['incompatibilities']: bad[a]|=1<<b; bad[b]|=1<<a
    ok=[False]*(1<<n)
    for m in range(1,1<<n):
        I=[i for i in range(n) if m>>i&1]; ok[m]=sum(w[i] for i in I)<=d['capacity'] and not any(bad[i]&m for i in I)
    idx=lambda m:[i for i in range(n) if m>>i&1]
    @lru_cache(None)
    def best(m):
        """(min count, lexicographically least container list) covering item set m."""
        if not m: return (0,[])
        lo=m&-m; r=m^lo; s=r; b=None
        while True:
            c=s|lo
            if ok[c]:
                k,v=best(m^c); cand=(k+1,[idx(c)]+v)
                if b is None or cand<b: b=cand
            if not s: break
            s=(s-1)&r
        return b
    k,v=best((1<<n)-1); a0=f"{k}|{';'.join(','.join(map(str,c)) for c in v)}"; print(a0)
    e=c1['observations'][0]['json']; Q=0xffff; N=['XOR','ADD','ROT','SWAP','MIX','MUL','ANDXOR']
    def step(r,o,a,b,inv=False):
        if o=='XOR': r[a]^=b
        elif o=='ADD': r[a]=(r[a]+(-b if inv else b))&Q
        elif o=='ROT': s=(-b if inv else b)%16; r[a]=((r[a]<<s)|(r[a]>>(16-s)))&Q
        elif o=='SWAP': r[a],r[b]=r[b],r[a]
        elif o=='MIX': r[a]=(r[a]+(-r[b] if inv else r[b]))&Q
        elif o=='MUL': m=2*b+1; r[a]=r[a]*(pow(m,-1,65536) if inv else m)&Q
        else: r[a]^=r[b]&0xfff0
    ops=sorted({i[0] for i in e['program']}); good=[]
    for p in permutations(N):
        M=dict(zip(ops,p))
        for b,I,t in e['probes']:
            r=list(b)
            for q,x,y in I: step(r,M[q],x,y)
            if r!=t: break
        else: good.append(M)
    print(good); r=list(e['terminal'])
    for q,x,y in reversed(e['program']): step(r,good[0][q],x,y,True)
    a1=','.join(map(str,r)); print(a1,'hash',hashlib.sha256(a1.encode()).hexdigest()==e['answer_sha256']); submit2(6,[a0,a1])


def stage_t07():
    c0,c1=rec(7)['cases']; o={x['name']:x['json'] for x in c0['observations']}; cap=o['captures.json']
    C2={c['channel']:c for c in o['channel-calibration.json']['channels']}; nf=o['channel-calibration.json']['faults_per_channel']; R2=[]
    for r in cap['records']:
        c=C2[r['channel']]; p=c['modulus']; tv=c['test_vectors']; cand=set()
        for (x,y),(u,v) in combinations(tv,2):
            if (x-u)%p:
                g=(y-v)*pow(x-u,-1,p)%p; b=(y-g*x)%p
                if g and sum((g*s+b-t)%p!=0 for s,t in tv)==nf: cand.add((g,b))
        assert len(cand)==1,(r['channel'],cand); g,b=cand.pop(); R2.append((r['channel'],p,(r['captured']-b)*pow(g,-1,p)%p))
    sol=[]
    for ex in combinations(range(len(R2)),cap['faults']):
        K=[R2[i] for i in range(len(R2)) if i not in ex]; M=prod(p for _,p,_ in K); x=0
        for _,p,v in K: q=M//p; x+=v*q*pow(q,-1,p)
        x%=M
        if x<1<<cap['bit_limit']: sol.append((x,[R2[i][0] for i in ex],hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==cap['sha256']))
    print('crt',sol); x,ex,_=next(s for s in sol if s[2]); a0=f"{x}|{','.join(sorted(ex))}"
    o={x['name']:x for x in c1['observations']}; fx=o['assembler-fixtures.json']['json']; tr=o['compound-traces.json']['json']; n=tr['registers']
    best=[]
    for f in permutations(range(3)):
        ms=[Counter(bytes.fromhex(t['packed'])[i]^t['logical'][f[i]] for t in fx['fixtures']).most_common(1)[0][0] for i in range(3)]
        best.append((sum(all(bytes.fromhex(t['packed'])[i]==t['logical'][f[i]]^ms[i] for i in range(3)) for t in fx['fixtures']),f,ms))
    best.sort(reverse=True); print(best[:2]); _,f,ms=best[0]
    def unpack(b):
        out=[]
        for i in range(0,len(b),3):
            l=[0]*3
            for j in range(3): l[f[j]]=b[i+j]^ms[j]
            out.append(tuple(l))
        return out
    prog=unpack(base64.b64decode(o['program.bin']['base64']))
    T=[(bytes.fromhex(t['before']),unpack(bytes.fromhex(t['packed_stream'])),bytes.fromhex(t['exported_after'])) for t in tr['traces']]
    N=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX']; RR={'SWAP','MIX','XORMIX'}
    def step(r,o,a,b,inv=False):
        if o=='XOR': r[a]^=b
        elif o=='ADD': r[a]=(r[a]+(-b if inv else b))&255
        elif o=='ROL': k=(-b if inv else b)%8; r[a]=((r[a]<<k)|(r[a]>>(8-k)))&255
        elif o=='SWAP': r[a],r[b]=r[b],r[a]
        elif o=='MIX': r[a]=(r[a]+(-r[b] if inv else r[b]))&255
        elif o=='MUL': m=b|1; r[a]=r[a]*(pow(m,-1,256) if inv else m)&255
        else: r[a]^=r[b]
    allI=prog+[i for t in T for i in t[1]]; ops=sorted({i[0] for i in allI}); mx={q:max(i[2] for i in allI if i[0]==q) for q in ops}; print(ops,mx,'a max',max(i[1] for i in allI))
    good=[]
    for p in permutations(N):
        M=dict(zip(ops,p))
        if any(mx[q]>=n and M[q] in RR for q in ops): continue
        cand=[set(range(n)) for _ in range(n)]
        for b,I,e in T:
            r=list(b)
            for q,x_,y in I: step(r,M[q],x_,y)
            cand=[{j for j in c if r[j]==e[s]} for s,c in enumerate(cand)]
            if not all(cand): break
        else: good.append((M,cand))
    print(len(good),good); M,cand=good[0]; perm=[next(iter(c)) for c in cand]; assert all(len(c)==1 for c in cand) and len(good)==1
    r=[0]*n
    for s,v in enumerate(bytes.fromhex(o['terminal.json']['json']['exported'])): r[perm[s]]=v
    for q,a,b in reversed(prog): step(r,M[q],a,b,True)
    J=lambda v:','.join(map(str,v)); a1='|'.join([bytes(r).hex(),J(f),J(ms),J(perm),','.join(f'{q}:{M[q]}' for q in ops)])
    print(a0,a1); submit2(7,[a0,a1])


def stage_t08():
    c0,c1=rec(8)['cases']; d=c0['observations'][0]['json']; n=len(d['nodes'])
    cnt=Counter(tuple(a.index(v) if a.count(v)==1 else -1 for v in b) if sorted(a)==sorted(b) else None for a,b in d['label_calibration'])
    print('perm votes',cnt.most_common(3)); perm=cnt.most_common(1)[0][0]; assert sorted(perm)==list(range(n))
    X=np.array([t['probe'] for t in d['probe_tests']]); Y=np.array([t['measured'] for t in d['probe_tests']]); rng=np.random.default_rng(1)
    A=np.zeros((n,n),int); errs=[]
    for s in range(n):
        for _ in range(20000):
            k=rng.choice(len(X),n,replace=False)
            try: w=np.linalg.solve(X[k],Y[k,s])
            except np.linalg.LinAlgError: continue
            q=np.rint(w).astype(int)
            if abs(w-q).max()<1e-6 and set(q)<={0,1}:
                e=int((X@q!=Y[:,s]).sum())
                if e<=d['max_corrupt_per_channel']: A[perm[s]]=q; errs.append(e); break
        else: print('fail',s)
    print('errors/channel',errs,'symmetric',(A==A.T).all(),'loops',A.trace())
    a0=','.join(f"{d['nodes'][i]}>{d['nodes'][j]}" for i in range(n) for j in range(i+1,n) if A[i,j])+'|'+','.join(map(str,perm))
    e=c1['observations'][0]['json']; N=e['names']; sols=[]
    def chk(c,p):
        x,y=p[c['a']],p[c['b']]; k,v=c['kind'],c['value']; g=abs(x-y)
        return g==v if k=='distance' else x<y if k=='before' else g%2==v if k=='parity' else g>=v
    print({c['kind'] for c in e['constraints']})
    def go(order,p,used):
        if len(p)==len(N): sols.append(sorted(p,key=p.get)); return
        a=N[len(p)]
        for s in range(len(N)):
            if s in used: continue
            p[a]=s
            if all(chk(c,p) for c in e['constraints'] if a in (c['a'],c['b']) and c['a'] in p and c['b'] in p): go(order,p,used|{s})
            del p[a]
    go(None,{},frozenset()); print(len(sols)); a1=','.join(sols[0]); submit2(8,[a0,a1])


def stage_t09():
    c0,c1=rec(9)['cases']; d=c0['observations'][0]['json']
    F={'ADD':lambda a,b:a+b,'SUB':lambda a,b:a-b,'MUL':lambda a,b:a*b,'XOR':lambda a,b:a^b,'ROL':lambda a,b:(a<<(b%8))|(a>>(8-b%8)),'MIX':lambda a,b:3*a+5*b}
    def ev(e,M):
        s=[]
        for t in e:
            if isinstance(t,int): s.append(t)
            else: b=s.pop(); a=s.pop(); s.append(F[M[t]](a,b)&255)
        assert len(s)==1; return s[0]
    sc=sorted((sum(ev(c['expression'],dict(zip(d['operators'],p)))!=c['result'] for c in d['calibration']),p) for p in permutations(F)); print(sc[:2])
    M=dict(zip(d['operators'],sc[0][1])); m=bytes(ev(e,M) for e in d['program']); print(m,'crc',zlib.crc32(m)==d['crc32'])
    a0=m.decode()+'|'+','.join(f'{k}:{M[k]}' for k in sorted(M))
    e=c1['observations'][0]['json']; n=e['size']; g=[0]*(n*n); cg={}
    for k,c in enumerate(e['cages']):
        for x in c['cells']: assert x not in cg; cg[x]=c
    R=[0]*n;C=[0]*n; sols=[]
    def can(i,v):
        r,c=divmod(i,n)
        if (R[r]|C[c])>>v&1: return False
        q=cg.get(i)
        if q:
            o=[g[x] for x in q['cells'] if x!=i]; s=sum(o)+v; z=o.count(0)
            if s+z>q['sum'] or s+z*n<q['sum']: return False
        return True
    def put(i,v): r,c=divmod(i,n); g[i]=v; R[r]|=1<<v; C[c]|=1<<v
    def rem(i): r,c=divmod(i,n); v=g[i]; g[i]=0; R[r]&=~(1<<v); C[c]&=~(1<<v)
    for i,v in e['givens']: assert can(i,v); put(i,v)
    def go():
        if len(sols)>1: return
        b=None
        for i in range(n*n):
            if not g[i]:
                o=[v for v in range(1,n+1) if can(i,v)]
                if b is None or len(o)<len(b[1]): b=(i,o)
                if not o: return
        if b is None: sols.append(''.join(map(str,g))); return
        for v in b[1]: put(b[0],v); go(); rem(b[0])
    go(); print('grids',len(sols)); a1=sols[0]; print(a0,a1); submit2(9,[a0,a1])


def stage_t10():
    c0,c1=rec(10)['cases']; d=c0['observations'][0]['json']; best=[]
    for f in permutations(range(4)):
        ms=[Counter(p[j]^l[f[j]] for l,p in d['assembly']).most_common(1)[0][0] for j in range(4)]
        best.append((sum(p[j]!=l[f[j]]^ms[j] for l,p in d['assembly'] for j in range(4)),f,ms))
    best.sort(); print(best[:2]); _,f,ms=best[0]
    def un(p):
        l=[0]*4
        for j in range(4): l[f[j]]=p[j]^ms[j]
        return l
    prog=[un(p) for p in d['program']]; T=[(b,[un(p) for p in I],t) for b,I,t in d['traces']]
    ops=sorted({i[0] for i in prog}|{i[0] for t in T for i in t[1]}); print(ops,'max operand',max(max(i[1:]) for i in prog))
    def step(r,o,a,b,c,inv=False):
        if o=='XOR': r[a]^=r[b]^r[c]
        elif o=='ADD': v=r[b]-r[c]; r[a]=(r[a]+(-v if inv else v))&255
        elif o=='ROL': k=r[b]&7; k=(8-k)%8 if inv else k; r[a]=((r[a]<<k)|(r[a]>>(8-k)))&255
        else: r[a],r[b]=r[b],r[a]
    good=[]
    for p in permutations(('XOR','ADD','ROL','SWAP')):
        M=dict(zip(ops,p))
        for b,I,t in T:
            r=list(b)
            for q,*x in I: step(r,M[q],*x)
            if r!=t: break
        else: good.append(M)
    print(good); M=good[0]; r=list(d['terminal'])
    for q,*x in reversed(prog): step(r,M[q],*x,inv=True)
    a0=bytes(r).hex(); print(a0,'hash',hashlib.sha256(a0.encode()).hexdigest()==d['answer_sha256'])
    o={x['name']:x['json'] for x in c1['observations']}; cp=o['capture.json']; cal=o['codebook-calibration.json']
    def enc(v):
        a,b,c,e=(v>>3&1,v>>2&1,v>>1&1,v&1); return [a^b^e,a^c^e,a,b^c^e,b,c,e]
    CW=[enc(v) for v in range(16)]; perm=[];pol=[]
    for j in range(7):
        s=sorted((sum(CW[v][i]^q!=w[j] for v,w in cal['training']),i,q) for i in range(7) for q in (0,1)); print(j,s[:2]); perm.append(s[0][1]); pol.append(s[0][2])
    assert sorted(perm)==list(range(7)); W=cp['word_count']; tag={t['tag']:t['actual_plane'] for t in cal['plane_tags']}
    pl={tag[t]:cp['bits'][i*W:(i+1)*W] for i,t in enumerate(cp['planes'])}; nb=[]; mxd=0
    for w in range(W):
        x=[0]*7
        for j in range(7): x[perm[j]]=int(pl[j][w])^pol[j]
        e,v=min((sum(a!=b for a,b in zip(x,CW[v])),v) for v in range(16)); mxd=max(mxd,e); nb.append(v)
    by=bytes(nb[i]<<4|nb[i+1] for i in range(0,W,2)); m=by[:-4]; print(m,'maxerr',mxd,'crc',zlib.crc32(m)==int.from_bytes(by[-4:],'big'))
    a1=f"{m.decode()}|{','.join(map(str,perm))}|{''.join(map(str,pol))}"; submit2(10,[a0,a1])


def stage_t11():
    c0,c1=rec(11)['cases']; d=c0['observations'][0]['json']; p=d['p']; nv=7
    A=np.array([[1]+x+[x[i]*x[j]%p for i,j in combinations(range(nv),2)] for x,_ in d['probes']],dtype=np.int64)%p; y=np.array([v for _,v in d['probes']])
    iv=[0]+[pow(i,-1,p) for i in range(1,p)]; n=A.shape[1]; rng=np.random.default_rng(7); B=np.hstack([A,y[:,None]]); w=None
    for t in range(60000):
        M=B[rng.choice(len(B),n,replace=False)].copy(); ok=True
        for c in range(n):
            nz=np.nonzero(M[c:,c])[0]
            if not len(nz): ok=False;break
            k=c+nz[0]
            if k!=c: M[[c,k]]=M[[k,c]]
            M[c]=M[c]*iv[M[c,c]]%p; q=M[:,c].copy(); q[c]=0; M=(M-np.outer(q,M[c]))%p
        if ok and (A@M[:,-1]%p!=y).sum()<=18: w=M[:,-1].tolist(); break
    print('tries',t,'errors',int((A@np.array(w)%p!=y).sum()),'nonzero cross',sum(v!=0 for v in w[8:]))
    a0=','.join(map(str,w)); print(a0,'hash',hashlib.sha256(a0.encode()).hexdigest()==d['answer_sha256'])
    e=c1['observations'][0]['json']; S=e['symbols']; t=e['terminals']; N=len(t); T={}
    for i in range(N): T[i,i+1]={s:(e['leaf_costs'][s][t[i]],f'{s}({t[i]})') for s in S}
    for L in range(2,N+1):
        for i in range(N-L+1):
            b={}
            for k in range(i+1,i+L):
                l,r=T[i,k],T[k,i+L]
                for P,X,Y,c in e['rules']:
                    if X in l and Y in r:
                        q=(c+l[X][0]+r[Y][0],f'{P}({l[X][1]},{r[Y][1]})')
                        if P not in b or q<b[P]: b[P]=q
            T[i,i+L]=b
    c,s=T[0,N][e['root']]; a1=f'{c}|{s}'; print(a1); submit2(11,[a0,a1])


def stage_t12():
    c0,c1=rec(12)['cases']; d=c0['observations'][0]['json']; P=d['probes']; n=d['width']; ONE=(1<<len(P))-1
    col=[sum((x>>i&1)<<k for k,(x,_) in enumerate(P)) for i in range(n)]; out=[sum((y>>i&1)<<k for k,(_,y) in enumerate(P)) for i in range(n)]
    model=[]
    for i in range(n):
        B=[]  # (vector, combo) with combo: bit j = linear j, bit n = const
        def red(v,c):
            for bv,bc in B:
                if v^bv<v: v^=bv; c^=bc
            return v,c
        for j,v in [(n,ONE)]+[(j,col[j]) for j in range(i)]:
            v,c=red(v,1<<j)
            if v: B.append((v,c)); B.sort(reverse=True)
        tv,tc=red(out[i]^col[i],0); s=[]
        if i<2: assert tv==0; s=[(tc,None)]
        else:
            for a,b in combinations(range(i),2):
                pv,pc=red(col[a]&col[b],0)
                if pv==tv: s.append((tc^pc,(a,b)))
        assert len(s)==1,(i,len(s)); model.append(s[0])
    def f(i,x):
        c,q=model[i]; v=(c>>n&1)^((c&x&((1<<n)-1)).bit_count()&1)
        return v^((x>>q[0]&x>>q[1]&1) if q else 0)
    fw=lambda x: sum(((x>>i&1)^f(i,x))<<i for i in range(n))
    assert all(fw(x)==y for x,y in P); R0=[]
    for y in d['target']:
        x=0
        for i in range(n): x|=((y>>i&1)^f(i,x))<<i
        assert fw(x)==y; R0.append(x)
    m=b''.join(x.to_bytes(3,'little') for x in R0).rstrip(b'\0'); a0=m.decode(); print(m,'hash',hashlib.sha256(m).hexdigest()==d['answer_sha256'])
    e=c1['observations'][0]['json']; K=e['costs']; N=len(K); nb=[set() for _ in K]
    for a,b in e['edges']: nb[a].add(b); nb[b].add(a)
    best=[10**9,None]; v=[-1]*N
    def go(i,c):
        lb=c
        for u in range(i,N):
            o=[K[u][q] for q in range(4) if all(v[w]!=q for w in nb[u] if w<i)]
            if not o: return
            lb+=min(o)
        if lb>=best[0]: return
        if i==N: best[:]=[c,v[:]]; return
        for q in range(4):
            if all(v[w]!=q for w in nb[i] if w<i): v[i]=q; go(i+1,c+K[i][q]); v[i]=-1
    go(0,0); a1=f"{best[0]}|{''.join(map(str,best[1]))}"; print(a1); submit2(12,[a0,a1])


def stage_t13():
    c0,c1=rec(13)['cases']; d=c0['observations'][0]['json']; Lp,Rp,K=d['left_preferences'],d['right_preferences'],d['costs']; n=9
    lr=[[p.index(j) for j in range(n)] for p in Lp]; rr=[[p.index(i) for i in range(n)] for p in Rp]; st=[]
    def go(i,m,used):
        if i==n: st.append((sum(K[a][m[a]] for a in range(n)),m)); return
        for j in range(n):
            if j in used: continue
            if all(not(lr[a][j]<lr[a][m[a]] and rr[j][a]<rr[j][i]) and not(lr[i][m[a]]<lr[i][j] and rr[m[a]][i]<rr[m[a]][a]) for a in range(i)): go(i+1,m+[j],used|{j})
    go(0,[],frozenset()); st.sort(); print('stable',st); a0=f"{st[0][0]}|{','.join(map(str,st[0][1]))}"
    e=c1['observations'][0]['json']; W,H=e['width'],e['height']; N=W*H; TA=[];Tb=[]
    for r in range(H): TA.append([int(i//W==r) for i in range(N)]); Tb.append(e['row_totals'][r])
    for c in range(W): TA.append([int(i%W==c) for i in range(N)]); Tb.append(e['column_totals'][c])
    A=np.array([m['mask'] for m in e['measurements']],float); b=np.array([m['reading'] for m in e['measurements']],float); TA=np.array(TA,float);Tb=np.array(Tb,float)
    rng=np.random.default_rng(3); found={}
    for t in range(20000):
        k=rng.choice(len(A),26,replace=False); M=np.vstack([TA,A[k]]); s,_,rk,_=np.linalg.lstsq(M,np.r_[Tb,b[k]],rcond=None)
        if rk<N: continue
        q=np.rint(s)
        if abs(s-q).max()<1e-6 and q.min()>=0 and q.max()<=e['max_cell'] and (TA@q==Tb).all():
            bad=[e['measurements'][i]['id'] for i in np.nonzero(A@q!=b)[0]]
            if len(bad)<=e['faults']: found[''.join(str(int(v)) for v in q)]=bad
    print(found); g,bad=next(iter(found.items())); assert len(found)==1; a1=f"{g}|{','.join(sorted(bad))}"; submit2(13,[a0,a1])


def stage_t14():
    c0,c1=rec(14)['cases']; d=c0['observations'][0]['json']; T={(s,o):(i,n) for s,i,o,n in d['probes']}; s=0; a0=''
    for o in d['target']: i,s=T[s,o]; a0+=str(i)
    print('hash',hashlib.sha256(a0.encode()).hexdigest()==d['answer_sha256'])
    e=c1['observations'][0]['json']; n=e['width']; tr=e['traces']; rows=[]
    for b in range(n):
        v=np.zeros(1<<n,np.int32)
        for x,y in tr: v[x]+=1-2*(y>>b&1)
        h=1
        while h<1<<n: v=v.reshape(-1,2,h); v=np.stack([v[:,0]+v[:,1],v[:,0]-v[:,1]],1).reshape(-1); h*=2
        a=np.abs(v); k=np.argsort(a)[-2:]; m=int(k[1]); c=int(v[m]<0); err=(len(tr)-int(a[m]))//2; print(b,hex(m),c,'errors',err,'runner-up',(len(tr)-int(a[k[0]]))//2)
        assert err<=e['max_faults_per_output_bit']; rows.append((m,c))
    def inv(y):
        piv={}
        for b,(m,c) in enumerate(rows):
            v=m|(((y>>b&1)^c)<<n)
            for q in piv:
                if v>>q&1: v^=piv[q]
            q=(v&((1<<n)-1)).bit_length()-1; assert q>=0
            for z in piv:
                if piv[z]>>q&1: piv[z]^=v
            piv[q]=v
        x=sum((piv[q]>>n)<<q for q in piv)
        assert all(((x&m).bit_count()&1)^c==y>>b&1 for b,(m,c) in enumerate(rows)); return x
    a1=','.join(f'{inv(y):05x}' for y in e['capture']); print(a0,a1[:80]); submit2(14,[a0,a1])


def stage_t15():
    c0,c1=rec(15)['cases']; d=c0['observations'][0]['json']; W,H=d['width'],d['height']; hol={tuple(h) for h in d['holes']}
    free={(x,y) for x in range(W) for y in range(H)}-hol; an={k:tuple(v) for k,v in d['anchors'].items()}; own={v:k for k,v in an.items()}
    PL=[]
    for k,s in d['pieces'].items():
        seen=set()
        for t in range(8):
            q=[(x,y) for x,y in s]
            if t&4: q=[(-x,y) for x,y in q]
            for _ in range(t&3): q=[(-y,x) for x,y in q]
            for ax,ay in q:
                c=frozenset((x-ax+an[k][0],y-ay+an[k][1]) for x,y in q)
                if c<=free and all(own.get(z,k)==k for z in c): seen.add(c)
        PL.append((k,seen))
    by={c:[] for c in free}
    for k,s in PL:
        for c in s:
            for z in c: by[z].append((k,c))
    sols=[]
    def go(rem,used,ch):
        if len(sols)>1: return
        if not rem:
            if len(ch)==len(PL): sols.append(dict(ch))
            return
        b=None
        for z in rem:
            o=[(k,c) for k,c in by[z] if k not in used and c<=rem]
            if b is None or len(o)<len(b): b=o
            if len(b)<=1: break
        for k,c in b: go(rem-c,used|{k},ch+[(k,c)])
    go(frozenset(free),frozenset(),[]); print('covers',len(sols))
    a0='|'.join(f"{k}:"+','.join(f'{x}.{y}' for x,y in sorted(sols[0][k],key=lambda z:(z[1],z[0]))) for k in sorted(sols[0]))
    o={x['name']:x['json'] for x in c1['observations']}; C=o['calibration.json']; A=o['instrument-a.json']; B=o['instrument-b.json']; q=C['quantum']
    v=Counter(tuple(p['canonical'].index(z) if z in p['canonical'] else -1 for z in p['sensor_b']) for p in C['feature_pairs']).most_common(3); print(v); perm=v[0][0]; assert sorted(perm)==list(range(8))
    lo,hi=C['bias_bounds']; G=sorted((sum((g*r['level']+b)//q*q!=r['reading'] for r in C['gain_calibration']),g,b) for g in C['gain_options'] for b in range(lo,hi+1)); print(G[:4])
    XA=np.array([[1]+r['features'] for r in A['rows']]); yA=np.array([r['reading'] for r in A['rows']]); XB=np.zeros((len(B['rows']),9),int); XB[:,0]=1
    for i,p in enumerate(perm): XB[:,p+1]=[r['features'][i] for r in B['rows']]
    yB=np.array([r['reading'] for r in B['rows']]); rng=np.random.default_rng(5); mods=set()
    for t in range(60000):
        k=rng.choice(len(XA),9,replace=False)
        try: s=np.linalg.solve(XA[k],yA[k])
        except np.linalg.LinAlgError: continue
        w=np.rint(s)
        if abs(s-w).max()<1e-5 and abs(w).max()<=27 and (XA@w==yA).sum()>=15: mods.add(tuple(int(z) for z in w))
    print(mods); fin=[]
    for w in mods:
        ra=[r['id'] for r,ok in zip(A['rows'],XA@np.array(w)==yA) if not ok]
        for e,g,b in G:
            if e!=G[0][0]: break
            rb=[r['id'] for r,ok in zip(B['rows'],(g*(XB@np.array(w))+b)//q*q==yB) if not ok]; print(w,len(ra),g,b,len(rb))
            if len(ra)==A['bad_count'] and len(rb)==B['bad_count']: fin.append((w,g,b,sorted(ra+rb)))
    J=lambda a:','.join(map(str,a))
    for w,g,b,r in fin:
        if submit2(15,[a0,f'{J(w)}|{J(perm)}|{g},{b}|{J(r)}']): break


def stage_t16():
    c0,c1=rec(16)['cases']; d=c0['observations'][0]['json']; p=d['p']; M={}
    for k in sorted({x[0] for x in d['probes']}):
        P=[(x,y) for q,x,y in d['probes'] if q==k]; c=Counter()
        for (x,y),(u,v) in combinations(P,2):
            if x!=u: a=(y-v)*pow(x-u,-1,p)%p; c[a,(y-a*x)%p]+=1
        M[k]=c.most_common(1)[0][0]; print(k,len(P),'fit',sum((M[k][0]*x+M[k][1]-y)%p==0 for x,y in P))
    x=d['terminal']
    for k in reversed(d['program']): a,b=M[k]; x=(x-b)*pow(a,-1,p)%p
    a0=str(x); print(a0,'hash',hashlib.sha256(a0.encode()).hexdigest()==d['answer_sha256'])
    e=c1['observations'][0]['json']; r=list(map(int,e['terminal']))
    for i,j,c in reversed(e['operations']): r[i]-=c*r[j]**2
    a1=','.join(map(str,r)); print(a1,'hash',hashlib.sha256(a1.encode()).hexdigest()==e['answer_sha256']); submit2(16,[a0,a1])


def stage_t17():
    c0,c1=rec(17)['cases']; d=c0['observations'][0]['json']; P=d['probes']; K=len(P); ONE=(1<<K)-1; n=32
    X=[sum((x>>i&1)<<k for k,(x,_) in enumerate(P)) for i in range(n)]; Y=[sum((y>>i&1)<<k for k,(_,y) in enumerate(P)) for i in range(n)]
    pairs=[]
    for j in range(1,n):
        v=Y[0]^Y[j]; s=sorted((min((v^X[a]^X[b]).bit_count(),K-(v^X[a]^X[b]).bit_count()),a,b) for a,b in combinations(range(n),2))
        pairs.append((s[0][1],s[0][2])); assert s[0][0]<=8 and s[1][0]>15,(j,s[:2])
    r=set(pairs[0]).intersection(*map(set,pairs[1:])); assert len(r)==1; r=r.pop(); pi=[r]+[a if b==r else b for a,b in pairs]; assert sorted(pi)==list(range(n))
    Z=[Y[j]^X[pi[j]] for j in range(n)]; c=[int((Z[0]^Z[j]).bit_count()>K/2) for j in range(n)]
    t=[int(sum((Z[j]>>k&1)^c[j] for j in range(n))>n/2) for k in range(K)]; piv={}
    for k,(x,_) in enumerate(P):
        v=x|(1<<n)|(t[k]<<(n+1))
        for q in piv:
            if v>>q&1: v^=piv[q]
        lo=v&((1<<(n+1))-1)
        if not lo: assert v==0; continue
        q=lo.bit_length()-1
        for z in piv:
            if piv[z]>>q&1: piv[z]^=v
        piv[q]=v
    assert len(piv)==n+1; sol=sum((piv[q]>>(n+1))<<q for q in piv); L=sol&((1<<n)-1); cc=sol>>n; c=[x^cc for x in c]
    def fw(x): l=(x&L).bit_count()&1; return sum(((x>>pi[j]&1)^l^c[j])<<j for j in range(n))
    print('wrong bits total',sum((fw(x)^y).bit_count() for x,y in P),'wrong probes',sum(fw(x)!=y for x,y in P)); out=[]
    for y in d['target']:
        o=[]
        for l in (0,1):
            x=sum(((y>>j&1)^c[j]^l)<<pi[j] for j in range(n))
            if fw(x)==y: o.append(x)
        assert len(o)==1; out.append(o[0])
    m=b''.join(x.to_bytes(4,'little') for x in out); a0=m.rstrip(b'\0').decode(); print(m,'hash',hashlib.sha256(a0.encode()).hexdigest()==d['answer_sha256'])
    e=c1['observations'][0]['json']; w=e['weights']; N=len(w); h=N//2
    def subs(I):
        S=[(0,0,0,0)]
        for i in I: S+=[(a+w[i],b+(i+1)**3,k+1,q|1<<i) for a,b,k,q in S]
        return S
    H={}
    for a,b,k,q in subs(range(h)): H.setdefault((a,b,k),[]).append(q)
    s=[q|z for a,b,k,q in subs(range(h,N)) for z in H.get((e['sum']-a,e['check']-b,15-k),[])]
    print('subsets',len(s)); a1=','.join(str(i) for i in range(N) if s[0]>>i&1); print(a1,'hash',hashlib.sha256(a1.encode()).hexdigest()==e['answer_sha256']); submit2(17,[a0,a1])


def stage_t18():
    c0,c1=rec(18)['cases']; d=c0['observations'][0]['json']; n=d['vertices']; C=d['diagonal_cost']; dp={}
    dia=lambda i,j: j-i>1 and (i,j)!=(0,n-1)
    for i in range(n-1): dp[i,i+1]=(0,())
    for L in range(2,n):
        for i in range(n-L):
            j=i+L; m=min(dp[i,k][0]+dp[k,j][0] for k in range(i+1,j))
            s=min(tuple(sorted(dp[i,k][1]+dp[k,j][1])) for k in range(i+1,j) if dp[i,k][0]+dp[k,j][0]==m)
            dp[i,j]=(m+C[i][j],tuple(sorted(s+((i,j),)))) if dia(i,j) else (m,s)
    c,D=dp[0,n-1]; assert len(D)==n-3 and sum(C[i][j] for i,j in D)==c
    assert not any(a<x<b<y for a,b in D for x,y in D)
    a0=f"{c}|{','.join(f'{i}-{j}' for i,j in D)}"
    e=c1['observations'][0]['json']; N=e['vertices']; Q=[(sum(1<<v for v in q['vertices']),q['left_count']) for q in e['quotas']]; best=None
    for co in combinations(range(1,N),e['left_size']-1):
        m=1
        for v in co: m|=1<<v
        if any((m&q).bit_count()!=k for q,k in Q): continue
        w=sum(w for a,b,w in e['edges'] if (m>>a^m>>b)&1)
        if best is None or w<best[0]: best=(w,(0,)+co)
    a1=f"{best[0]}|{','.join(map(str,best[1]))}"; print(a0[:120],a1); submit2(18,[a0,a1])


def stage_t19():
    random.seed(1); c0,c1=rec(19)['cases']; d=c0['observations'][0]['json']; S=d['examples']; n=8
    mon=[0]+[1<<i for i in range(n)]+[1<<i|1<<j for i,j in combinations(range(n),2)]; K=len(mon)
    phi=[sum(int(x&m==m)<<k for k,m in enumerate(mon)) for x in range(256)]; tab=[0]*256
    for b in range(n):
        best=(999,0)
        for t in range(3000):
            piv={}
            for x,y in random.sample(S,len(S)):
                v=phi[x]|((y>>b&1)<<K)
                for q in piv:
                    if v>>q&1: v^=piv[q]
                lo=v&((1<<K)-1)
                if not lo: continue
                q=lo.bit_length()-1
                for z in piv:
                    if piv[z]>>q&1: piv[z]^=v
                piv[q]=v
                if len(piv)==K: break
            w=sum((piv[q]>>K)<<q for q in piv); e=sum(((phi[x]&w).bit_count()&1)!=y>>b&1 for x,y in S)
            if e<best[0]: best=(e,w)
            if best[0]<=12: break
        print('bit',b,'errors',best[0],'tries',t+1)
        for x in range(256): tab[x]|=((phi[x]&best[1]).bit_count()&1)<<b
    assert sorted(tab)==list(range(256)); print('max wrong bits/sample',max((tab[x]^y).bit_count() for x,y in S))
    m=bytes(tab.index(c) for c in d['ciphertext']); print(m,'crc',zlib.crc32(m)==d['crc32']); a0=m.decode()+'|'+bytes(tab).hex()
    e=c1['observations'][0]['json']; P=e['probes']; T=len(P); used=[]; F=[]
    for j in range(32):
        s=sorted((sum((x>>i^y>>j^c)&1 for x,y in P),i,c) for i in range(32) for c in (0,1)); assert s[0][0]<=9<s[1][0],(j,s[:2]); F.append(s[0][1:])
    assert sorted(i for i,_ in F)==list(range(32)); m=b''.join(sum(((y>>j&1)^c)<<i for j,(i,c) in enumerate(F)).to_bytes(4,'little') for y in e['target'])
    a1=m.rstrip(b'\0').decode(); print(m,'hash',hashlib.sha256(a1.encode()).hexdigest()==e['answer_sha256']); submit2(19,[a0,a1])


QAP_C = r'''#include <stdio.h>
#include <string.h>
int n,P[16][16],D[16][16],W[16][16],a[16],best=1<<30,ba[16];long cnt;
static void go(int i,int used,int c){
  if(c>best) return;
  if(i==n){ if(c<best){best=c;cnt=0;memcpy(ba,a,sizeof a);} cnt++; return; }
  for(int s=0;s<n;s++) if(!(used>>s&1)&&P[i][s]>=0){
    int d=P[i][s]; for(int j=0;j<i;j++) d+=W[i][j]*D[s][a[j]];
    a[i]=s; go(i+1,used|1<<s,c+d); }
}
int main(){ if(scanf("%d",&n)!=1||n>16) return 1; int (*M[3])[16]={P,D,W};
  for(int k=0;k<3;k++)for(int i=0;i<n;i++)for(int j=0;j<n;j++) if(scanf("%d",&M[k][i][j])!=1) return 1;
  go(0,0,0); for(int i=0;i<n;i++) printf("%d%s",ba[i],i<n-1?",":""); printf("|%d %ld\n",best,cnt); }
'''

def main():
    global ADIR
    stages = [stage_s01, stage_s02, stage_s03, stage_s04, stage_s05, stage_s06, stage_s07, stage_s08, stage_s09, stage_s10, stage_s11, stage_s12, stage_s13, stage_s14, stage_s15, stage_s16, stage_s17, stage_s18, stage_s19, stage_s20, stage_s21, stage_s22, stage_s23, stage_s24, stage_s25, stage_s26, stage_s27, stage_s28, stage_s29, stage_s30, stage_s31, stage_s32, stage_s33, stage_s34_archive]
    for f in stages:
        f()
    init_t_core()
    for n in range(20):
        globals()['stage_t%02d' % n]()
    txt = open(ADIR + '/rec20.txt', 'rb').read().decode()
    print('FLAG:', re.search(r'BYPASS_CTF\{[^}]*\}', txt).group(0))

if __name__ == '__main__':
    main()
