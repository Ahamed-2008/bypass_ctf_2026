#!/usr/bin/env python3
"""Dead Air Hymn (BYPASS_CTF) - full solver.

usage: python3 Dead_Air_Hymn.py <challenge.wav>
needs: pip install numpy scipy sympy ortools rapidfuzz   (and g++)

Stage sources are stored in FILES, written to a temporary directory and run
in order. s0 = demodulator, s1..s54 = puzzle stages (one per record).
"""
import os, sys, json, shutil, subprocess, tempfile

FILES = {}

# ==================== ml.py ====================
FILES['ml.py'] = r'''
def solve(M,b,p):
    """returns particular solution, nullspace basis"""
    n=len(M[0]);A=[[v%p for v in r]+[c%p] for r,c in zip(M,b)];r=0;piv=[]
    for c in range(n):
        k=next((i for i in range(r,len(A)) if A[i][c]),None)
        if k is None:continue
        A[r],A[k]=A[k],A[r];iv=pow(A[r][c],-1,p);A[r]=[v*iv%p for v in A[r]]
        for i in range(len(A)):
            if i!=r and A[i][c]:
                f=A[i][c];A[i]=[(u-f*v)%p for u,v in zip(A[i],A[r])]
        piv.append(c);r+=1
        if r==len(A):break
    if any(row[n] for row in A[r:]):return None,None
    x=[0]*n
    for i,c in enumerate(piv):x[c]=A[i][n]
    N=[]
    for c in range(n):
        if c in piv:continue
        v=[0]*n;v[c]=1
        for i,q in enumerate(piv):v[q]=-A[i][c]%p
        N.append(v)
    return x,N
def trim(a):
    while a and a[-1]==0:a.pop()
    return a
def divmodp(a,b,p):
    a=[v%p for v in a];b=trim([v%p for v in b]);q=[0]*max(0,len(a)-len(b)+1);iv=pow(b[-1],-1,p)
    for i in range(len(q)-1,-1,-1):
        q[i]=a[i+len(b)-1]*iv%p
        for j,v in enumerate(b):a[i+j]=(a[i+j]-q[i]*v)%p
    return q,trim(a)
def gcd(a,b,p):
    a=trim(a[:]);b=trim(b[:])
    while b:a,b=b,divmodp(a,b,p)[1]
    iv=pow(a[-1],-1,p);return [v*iv%p for v in a]
def ev(a,x,p):
    r=0
    for c in a[::-1]:r=(r*x+c)%p
    return r
def rat(rows,dn,dd,e,p):
    """N/D with e errors"""
    M=[];b=[]
    for x,y in rows:
        M.append([pow(x,i,p) for i in range(dn+e+1)]+[-y*pow(x,i,p) for i in range(dd+e)]);b.append(y*pow(x,dd+e,p))
    s,N=solve(M,b,p)
    P=s[:dn+e+1];Q=s[dn+e+1:]+[1]
    g=gcd(P,Q,p);P=trim(divmodp(P,g,p)[0]);Q=divmodp(Q,g,p)[0];iv=pow(Q[-1],-1,p)
    P=[v*iv%p for v in P];Q=[v*iv%p for v in Q]
    bad=[x for x,y in rows if (ev(P,x,p)-y*ev(Q,x,p))%p]
    return P,Q,bad
def affine(pairs,p):
    import itertools
    best=(0,)
    for (a,b),(c,d) in itertools.combinations(pairs,2):
        if (a-c)%p==0:continue
        m=(b-d)*pow(a-c,-1,p)%p;k=(b-m*a)%p;best=max(best,(sum((m*x+k-y)%p==0 for x,y in pairs),m,k))
    return best
def mul(a,b,p):
    r=[0]*(len(a)+len(b)-1)
    for i,u in enumerate(a):
        for j,v in enumerate(b):r[i+j]=(r[i+j]+u*v)%p
    return r
def psqrt(f,p):
    from sympy.ntheory import sqrt_mod
    f=trim([v%p for v in f]);n=(len(f)-1)//2;s=sqrt_mod(f[-1],p);r=[0]*(n+1);r[n]=s;i2=pow(2*s,-1,p)
    for k in range(1,n+1):
        t=f[2*n-k]-sum(r[n-i]*r[n-k+i] for i in range(1,k));r[n-k]=t*i2%p
    assert mul(r,r,p)==f;return r
def unmix(S,Q,p):
    n=max(len(S),(len(Q)+1)//2)
    d=mul(S,S,p);d+= [0]*(len(Q)-len(d));q=Q+[0]*(len(d)-len(Q))
    r=psqrt([u-4*v for u,v in zip(d,q)],p);h=pow(2,-1,p);S=S+[0]*(n-len(S));r=r+[0]*(n-len(r))
    return sorted([[(a+b)*h%p for a,b in zip(S,r)],[(a-b)*h%p for a,b in zip(S,r)]])
'''

# ==================== lib.py ====================
FILES['lib.py'] = r'''
from collections import Counter,defaultdict
from ortools.sat.python import cp_model
def drift(j):
    G=defaultdict(list)
    for r in j['calibration']:G[r['device']].append((r['reference'],r['raw']))
    F={}
    for d,v in G.items():
        c=[]
        for g in j['gain_options']:
            for p in range(j['step_period_bounds'][0],j['step_period_bounds'][1]+1):
                b,n=Counter(y-g*t-t//p for t,y in v).most_common(1)[0];c.append((n,g,b,p))
        c.sort();F[d]=c[-1][1:]
    E=[]
    for e in j['events']:
        g,b,p=F[e['device']];t0=int((e['raw']-b)/(g+1/p));t=[t for t in range(t0-5,t0+6) if g*t+b+t//p==e['raw']];assert len(t)==1;E.append((t[0],e['id']))
    return ','.join(i for _,i in sorted(E))+'|'+';'.join('%s:%d,%d,%d'%(d,*F[d]) for d in sorted(F))
def cages(j):
    m=cp_model.CpModel();v=[m.NewIntVar(1,8,'') for _ in range(64)]
    for i in range(8):m.AddAllDifferent(v[i*8:i*8+8]);m.AddAllDifferent(v[i::8])
    for c in j['cages']:m.Add(sum(v[i] for i in c['cells'])==c['sum'])
    for i,d in j['givens']:m.Add(v[i]==d)
    s=cp_model.CpSolver();s.Solve(m);return ''.join(str(s.Value(x)) for x in v)
from drv import sha
def lane8(j):
    P=j['probes'];mp=[max((*Counter((x>>i^y>>o)&1 for x,y in P).most_common(1)[0][::-1],i) for i in range(8)) for o in range(8)];N=[]
    for y in j['channel']:
        x=0
        for o,(n,c,i) in enumerate(mp):x|=((y>>o&1)^c)<<i
        s=0
        for q in range(1,8):
            if x>>(q-1)&1:s^=q
        if s:x^=1<<(s-1)
        N.append((x>>2&1)*8+(x>>4&1)*4+(x>>5&1)*2+(x>>6&1))
    t=''.join(chr(u*16+v) for u,v in zip(N[::2],N[1::2]));print(sha(t)==j['answer_sha256']);return t
def parvol(j):
    P=j['probes'];mp=[max((*Counter(x[i]^y[o] for x,y in P).most_common(1)[0][::-1],i) for i in range(7)) for o in range(7)];r=b''
    for t in j['target']:
        d=[None]*7
        for o,v in enumerate(t):
            if v is not None:d[mp[o][2]]=v^mp[o][1]
        x=0
        for v in d:x^=v or 0
        r+=bytes([x if v is None else v for v in d][:6])
    return next(q for q in(r.decode('latin1'),r.rstrip(b'\0').decode('latin1')) if sha(q)==j['answer_sha256'])
import random,zlib
from ml import solve
def echo(o):
    c=o['compound-traces.json'];r=o['recording.json'];Q=c['states'];A=c['input_symbols'];T=c['traces'];O={}
    for t in T:O[t['start'],t['inputs'][0]]=t['outputs'][0]
    sc=defaultdict(Counter)
    for t in T:
        for q in Q:sc[t['start'],t['inputs'][0]][q]+=O[q,t['inputs'][1]]==t['outputs'][1]
    nx={k:v.most_common(1)[0][0] for k,v in sc.items()};s=r['initial'];x=''
    for u in r['encoded']:a=[a for a in A if O[s,a]==u][0];x+=a;s=nx[s,a]
    print(s==r['terminal'],zlib.crc32(x.encode())==r['crc32']);return x+'|'+sha('\n'.join(f"{q},{a},{O[q,a]},{nx[q,a]}" for q in Q for a in A))
def recur(j):
    p=j['modulus'];n=j['order'];T=j['traces'];step=lambda w,h:sum(c*v for c,v in zip(w,h[::-1]))%p
    while 1:
        s=random.sample(T,n);w,N=solve([t[:n][::-1] for t in s],[t[n] for t in s],p)
        if w and not N and sum(step(w,t[:n])==t[n] for t in T)>40:break
    h=j['terminal_seed'][:]
    for _ in range(j['forecast_count']):h.append(step(w,h[-n:]))
    return ','.join(map(str,w))+'|'+','.join(map(str,h[n:]))
import struct,itertools
from ml import ev
def morgue(o,p=257):
    gr=defaultdict(list)
    for n,d in o.items():
        if n.endswith('.bin'):gr[d[:10]].append((n[7:-4],d[10],struct.unpack('>20H',d[11:51])))
    CH={};bad=[]
    for t,s in gr.items():
        for q in itertools.combinations(range(len(s)),8):
            w,_=solve([[pow(s[i][1],e,p) for e in range(8)] for i in q],[s[i][2][0] for i in q],p);nb=[i for i in range(len(s)) if ev(w,s[i][1],p)!=s[i][2][0]]
            if len(nb)<=2:break
        g=[i for i in range(len(s)) if i not in nb][:8];C=[solve([[pow(s[i][1],e,p) for e in range(8)] for i in g],[s[i][2][k] for i in g],p)[0] for k in range(20)]
        f=bytes(C[k][r] for r in range(8) for k in range(20));L=f[1];assert zlib.crc32(f[:2+L])==int.from_bytes(f[2+L:6+L],'big');CH[f[0]]=f[2:2+L].decode();bad+=[s[i][0] for i in nb]
    return ''.join(CH[k] for k in sorted(CH))+'|'+','.join(sorted(bad))
def congr(j):
    x=[0]*5;M=1
    for t in j['tables']:
        p,R=t['p'],t['rows']
        while 1:
            q=random.sample(R,5);w,N=solve([r[:5] for r in q],[r[5] for r in q],p)
            if w and not N and sum((sum(u*v for u,v in zip(w,r))-r[5])%p==0 for r in R)>=15:break
        x=[v+M*((u-v)*pow(M,-1,p)%p) for v,u in zip(x,w)];M*=p
    b=','.join(map(str,x));print(sha(b)==j['answer_sha256']);return b
'''

# ==================== nono.py ====================
FILES['nono.py'] = r'''
from ortools.sat.python import cp_model
def line(m,cells,runs,total=None):
    n=len(cells);pre=[]
    for r in runs:
        A=[m.NewBoolVar('') for _ in range(n)];E=[m.NewBoolVar('') for _ in range(n+1)]  # A[x]:start<=x ; E[x]:end<=x
        for x in range(n-1):m.AddImplication(A[x],A[x+1])
        for x in range(n):m.AddImplication(E[x],E[x+1])
        m.Add(A[n-1]==1);m.Add(E[n]==1);m.Add(E[0]==0)
        if r is not None:
            for x in range(n+1):
                if x>=r:m.Add(E[x]==A[x-r])
                else:m.Add(E[x]==0)
        else:
            for x in range(n):m.AddImplication(E[x+1],A[x])
        if pre:
            P=pre[-1][1]
            m.Add(A[0]==0)
            for x in range(1,n):m.AddImplication(A[x],P[x-1])
        pre.append((A,E))
    for x in range(n):m.Add(cells[x]==sum(A[x]-E[x] for A,E in pre))
    if total is not None:m.Add(sum(cells)==total)
'''

# ==================== gf2.py ====================
FILES['gf2.py'] = r'''
import random
pc=lambda v:v.bit_count()
def isd(X,Y,n,maxe=None,it=3000):
    """X ints n-bit features, Y bits; returns (errors,w)"""
    best=(10**9,0);N=len(X);mk=(1<<n)-1
    for _ in range(it):
        B={}
        for i in random.sample(range(N),N):
            v=X[i]|Y[i]<<n
            while v&mk:
                h=(v&mk).bit_length()-1
                if h in B:v^=B[h]
                else:B[h]=v;break
            if len(B)==n:break
        w=0
        for h in range(n):
            v=B.get(h)
            if v is not None and (v>>n&1)^(pc(v&w&((1<<h)-1))&1):w|=1<<h
        e=sum((pc(x&w)&1)!=y for x,y in zip(X,Y));best=min(best,(e,w))
        if maxe is not None and best[0]<=maxe:break
    return best
def inv_solve(rows,rhs,n):
    """solve w rows (int masks) . x = rhs"""
    B={}
    for r,b in zip(rows,rhs):
        v=r|b<<n
        while v&((1<<n)-1):
            h=(v&((1<<n)-1)).bit_length()-1
            if h in B:v^=B[h]
            else:B[h]=v;break
    assert len(B)==n;x=0
    for h in range(n):
        v=B[h]
        if (v>>n&1)^(pc(v&x&((1<<h)-1))&1):x|=1<<h
    return x
'''

# ==================== vm.py ====================
FILES['vm.py'] = r'''
import itertools
NM=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX']
def st(r,n_,a,b,inv=False):
    if n_=='XOR':r[a]^=b
    elif n_=='ADD':r[a]=(r[a]+(-b if inv else b))&255
    elif n_=='ROL':
        s=(-b if inv else b)%8;r[a]=(r[a]<<s|r[a]>>(8-s))&255
    elif n_=='SWAP':r[a],r[b]=r[b],r[a]
    elif n_=='MIX':r[a]=(r[a]+(-r[b] if inv else r[b]))&255
    elif n_=='MUL':r[a]=r[a]*(pow(b|1,-1,256) if inv else b|1)&255
    else:r[a]^=r[b]
def infer(T,ops,n):
    S=[]
    for pm in itertools.permutations(NM):
        M=dict(zip(ops,pm))
        for b,I,e in T:
            r=list(b)
            try:
                for q,x,y in I:st(r,M[q],x,y)
            except IndexError:break
            if sorted(r)!=sorted(e):break
        else:S.append(M)
    print(S);M=S[0];C=[set(range(n)) for _ in range(n)]
    for b,I,e in T:
        r=list(b)
        for q,x,y in I:st(r,M[q],x,y)
        for k in range(n):C[k]&={i for i in range(n) if r[i]==e[k]}
    assert all(len(c)==1 for c in C);return M,[min(c) for c in C]
'''

# ==================== drv.py ====================
FILES['drv.py'] = r'''
import zlib,struct,hashlib,pickle,json,os
W=os.getcwd()+'/';S=300
R=pickle.load(open(W+'R.pkl','rb'))
D=open(W+'key.txt').read()
A=json.load(open(W+'ans.json')) if os.path.exists(W+'ans.json') else {}
def dec(k,prev):
    c=R[k-1];return zlib.decompress(bytes(a^b for a,b in zip(c,hashlib.shake_256(b'DH'+struct.pack('>I',k)+prev.encode()).digest(len(c)))))
def recs(k):
    x=dec(k,D if k==1 else '\n'.join(A[str(k-1)]))
    if x[:4]!=b'NRC4':return x
    o=4;r=[]
    while o<len(x):
        n=struct.unpack('<I',x[o:o+4])[0];r.append(json.loads(x[o+4:o+4+n]));o+=4+n
    return r
def save(k,a):
    A[str(k)]=a
    try:r=recs(k+1)
    except Exception as e:print('FAIL',k,e);del A[str(k)];return False
    json.dump(A,open(W+'ans.json','w'));print('OK',k);return True
def short(o,n=6,d=0):
    if isinstance(o,dict):
        it=list(o.items());return {k:short(v,n,d+1) for k,v in it[:40]}
    if isinstance(o,list):return [short(v,n,d+1) for v in o[:n]]+(['..%d'%len(o)] if len(o)>n else [])
    if isinstance(o,str) and len(o)>S:return o[:S]+'..%d'%len(o)
    return o
def show(k,n=6):
    r=recs(k)
    if isinstance(r,bytes):print(k,r[:3000]);return
    for i,q in enumerate(r):
        print('#####',k,i,q['record']);print(q['specification']);print({a:b for a,b in q.items() if a not in('record','specification','observations')})
        for m,ob in enumerate(q['observations']):
            if m>=4 and m<len(q['observations'])-1:continue
            print('--',m,repr({a:(b[:100]+'..%d'%len(b) if a=='base64' else short(b,n)) for a,b in ob.items()})[:3500])

def ob(k,i=0,name=None):
    """all observations as dict name->obj/bytes"""
    import base64
    r=recs(k)[i]['observations'];o={}
    for q in r:
        o[q['name']]=base64.b64decode(q['base64']) if 'base64' in q else next(v for a,v in q.items() if a!='name')
    return o
def sha(a):return hashlib.sha256(a.encode()).hexdigest()
'''

# ==================== qap.cpp ====================
FILES['qap.cpp'] = r'''
#include <initializer_list>
#include <cstdio>
int n;long P[16][16],D[16][16],I[16][16];int a[16],ba[16];bool u[16];long best=1e15;int cnt;long mn[17];
void go(int i,long c){if(c+mn[i]>best)return;if(i==n){if(c<best){best=c;cnt=1;for(int k=0;k<n;k++)ba[k]=a[k];}else cnt++;return;}
for(int s=0;s<n;s++)if(!u[s]&&P[i][s]>=0){long d=P[i][s];for(int k=0;k<i;k++)d+=I[i][k]*D[s][a[k]];u[s]=1;a[i]=s;go(i+1,c+d);u[s]=0;}}
int main(){scanf("%d",&n);for(auto M:{P,D,I})for(int i=0;i<n;i++)for(int j=0;j<n;j++)scanf("%ld",&M[i][j]);
mn[n]=0;for(int i=n-1;i>=0;i--){long m=1e9;for(int s=0;s<n;s++)if(P[i][s]>=0&&P[i][s]<m)m=P[i][s];mn[i]=mn[i+1]+m;}
go(0,0);for(int i=0;i<n;i++)printf("%d%s",ba[i],i<n-1?",":"|");printf("%ld\n",best);fprintf(stderr,"count %d\n",cnt);}
'''

# ==================== s0.py ====================
FILES['s0.py'] = r'''
import sys,struct,numpy as np
d=open(sys.argv[1],'rb').read()
i=d.find(b'nARC',d.find(b'nARC')+4);n=struct.unpack('<I',d[i+4:i+8])[0]
v=np.frombuffer(d[i+8:i+8+n],'<u2')&15
v=v[:len(v)//2*2]
b=(v[::2]<<4|v[1::2]).astype('u1').tobytes()
o=0;R=[]
while o+4<len(b):
    n=struct.unpack('<I',b[o:o+4])[0];R.append(b[o+4:o+4+n]);o+=4+n
print(len(b),o,len(R),[len(r) for r in R])
import pickle;pickle.dump(R,open('R.pkl','wb'))

# --- DTMF modem ---
import sys,numpy as np,scipy.io.wavfile as w,warnings,pickle;warnings.simplefilter('ignore')
r,x=w.read(sys.argv[1]);x=x.astype(float)
F=np.array([697,770,852,941,1209,1336,1477,1633])/1.025;K='123A456B789C*0#D'
q=[(0,160),(10160,10380),(64160,64400),(96660,96940),(150720,150940),(204720,205040),(258960,259140),(313060,313240),(367140,367220),(421000,421340)]
out=[]
for y in (x[:,0]+x[:,1],x[:,0]-x[:,1]):
    C=np.array([np.r_[0,np.cumsum(y*np.exp(-2j*np.pi*f*np.arange(len(y))/r))] for f in F])
    regs=[]
    for g,((_,s),(e,_)) in enumerate(zip(q,q[1:])):
        best=(0,)
        for pat in ([(1,1)] if g==0 else [(480,600),(600,480)]):
          for s0 in range(s-80,s+81,10):
            for sc in np.linspace(600,640,81) if g==0 else np.linspace(.98,1.04,121):
                L=(e-s0+100)
                n=int(L/(sum(pat)*sc/2))+1
                d=np.tile(pat,n//2+1)[:n]*sc
                b=np.round(s0+np.r_[0,np.cumsum(d)]).astype(int);b=b[b<=e+110]
                if len(b)<3:continue
                P=abs(C[:,b[1:]]-C[:,b[:-1]])
                sco=(P[:4].max(0)+P[4:].max(0)).sum()-(P.sum(0)).sum()*.5
                if sco>best[0]:best=(sco,pat,s0,round(sc,4),''.join(K[i*4+j] for i,j in zip(P[:4].argmax(0),P[4:].argmax(0))),b[-1])
        regs.append(best[4])
    out.append(regs)

# --- packets ---
import zlib,struct,hashlib,pickle,json
def ham(c):
    c=c[:];s=0
    for i in range(7):
        if c[i]:s^=i+1
    if s:c[s-1]^=1
    return [c[2],c[4],c[5],c[6]],s
P={}
pil=out[1][0][:16]   # L-R stream: pilot symbols = hex 0..F
for l in [''.join('%X'%pil.index(c) for c in s) for s in out[1][1:]]:
    n=int(l[6:9],16);b=[int(z) for h in l.strip()[9:] for z in f'{int(h,16):04b}'][:n*14]
    N=2*n;o=[];e=0
    for i in range(N):
        g,s=ham([b[i+N*j] for j in range(7)]);o+=g;e+=s>0
    B=bytes(int(''.join(map(str,o[i:i+8])),2) for i in range(0,len(o),8))
    ok=zlib.crc32(B[:-4])==struct.unpack('>I',B[-4:])[0];print('packet ok' if ok else 'packet BAD', 'corrected:',e)
    if ok:P[B[2]]=B[9:-4];sc=B[4:8]
Z=b''.join(P[k] for k in sorted(P));D=zlib.decompress(Z);print('start key:',D.decode())
open('key.txt','w').write(D.decode())
'''

# ==================== s1.py ====================
FILES['s1.py'] = r'''
from drv import *
from ortools.sat.python import cp_model
import numpy as np, itertools
r=recs(1)
def poly(j):
    W,H=j['width'],j['height'];ho={tuple(h) for h in j['holes']}
    m=cp_model.CpModel();cov={(x,y):[] for x in range(W) for y in range(H) if (x,y) not in ho};V=[]
    for p,c in j['pieces'].items():
        S=set()
        for f in range(8):
            q=[tuple(a) for a in c]
            if f&4:q=[(-x,y) for x,y in q]
            for _ in range(f&3):q=[(-y,x) for x,y in q]
            for dx in range(-12,W+12):
                for dy in range(-12,H+12):
                    s=frozenset((x+dx,y+dy) for x,y in q)
                    if all(t in cov for t in s) and tuple(j['anchors'][p]) in s:S.add(s)
        vs=[]
        for s in S:
            v=m.NewBoolVar('');vs.append(v);V.append((v,p,s))
            for t in s:cov[t].append(v)
        m.AddExactlyOne(vs)
    for t in cov.values():m.AddExactlyOne(t)
    s=cp_model.CpSolver();print(s.StatusName(s.Solve(m)))
    sol={p:c for v,p,c in V if s.Value(v)}
    return '|'.join(p+':'+','.join('%d.%d'%t for t in sorted(sol[p],key=lambda t:(t[1],t[0]))) for p in sorted(sol))
def ghost(j):
    X=np.array([a['features'] for a in j['rows']]);y=np.array([a['output'] for a in j['rows']]);n=len(y);g=np.random.default_rng(1)
    for a,b in itertools.combinations(range(j['features']),2):
        M=np.c_[np.ones(n),X,X[:,a]*X[:,b]].astype(float)
        for _ in range(4000):
            i=g.choice(n,8,False)
            try:c=np.rint(np.linalg.solve(M[i],y[i]))
            except Exception:continue
            bad=np.flatnonzero(M@c!=y)
            if len(bad)==j['corrupt_rows'] and abs(c).max()<=j['bound']:
                return f"{a},{b}|"+','.join(str(int(z)) for z in c)+'|'+','.join(sorted(j['rows'][k]['id'] for k in bad))
a=[poly(r[0]['observations'][0]['json']),ghost(r[1]['observations'][0]['json'])];print(a)
if save(1,a):show(2)
'''

# ==================== s2.py ====================
FILES['s2.py'] = r'''
from drv import *;from ml import *
r=recs(2);j=r[0]['observations'][0]['json'];p=j['p']
mp={((x*x+17*x+9)%p,(x**3+3*x)%p):x for x in range(1,101)}
rows=[(mp[(a,b)],y) for a,b,y in j['shares'] if (a,b) in mp];print(len(rows))
P,Q,bad=rat(rows,11,0,9,p);print(P,Q,bad)
a=','.join(map(str,P));print(hashlib.sha256(a.encode()).hexdigest()==j['answer_sha256'])
j=r[1]['observations'][0]['json'];P,Q,bad=rat(j['rows'],5,4,12,j['prime']);print(P,Q,bad)
b='|'.join(','.join(map(str,v)) for v in(P,Q,sorted(bad)))
if save(2,[a,b]):show(3)
'''

# ==================== s3.py ====================
FILES['s3.py'] = r'''
from drv import *;import numpy as np,itertools
from collections import defaultdict
j=ob(3)['observations.json'];p=j['p'];g=defaultdict(list)
for l,x,y in j['probes']:g[l].append((x,y))
f={}
for l,v in g.items():
    best=[]
    for (a,b),(c,d) in itertools.combinations(v,2):
        if a==c:continue
        m=(b-d)*pow(a-c,-1,p)%p;k=(b-m*a)%p;best.append((sum((m*x+k-y)%p==0 for x,y in v),m,k))
    f[l]=max(best);print(l,len(v),f[l])
x=j['terminal']
for l in j['program'][::-1]:x=(x-f[l][2])*pow(f[l][1],-1,p)%p
print(x,sha(str(x))==j['answer_sha256'])
if sha(str(x))!=j['answer_sha256']:
    x=j['terminal']
    for l in j['program']:x=(x-f[l][2])*pow(f[l][1],-1,p)%p
    print(sha(str(x))==j['answer_sha256'])
X0=str(x);o=ob(3,1);c=o['mural-card.json'];N=7;T={}
for n,b in o.items():
    if n.endswith('ppm'):T[n[6:-4]]=np.frombuffer(b[-24*24*3:],np.uint8).reshape(24,24,3).astype(int)
E={}
for t,a in T.items():
    for k in range(4):
        b=np.rot90(a,-k);E[t,k]=[b[0,1:-1],b[1:-1,-1],b[-1,1:-1][::-1],b[1:-1,0][::-1]]
S=list(E);dark={(s,d):E[s][d].max()<=6 for s in S for d in range(4)}
A=np.array([[E[s][d] for d in range(4)] for s in S]).reshape(len(S),4,-1)
Rv=np.array([[E[s][d][::-1] for d in range(4)] for s in S]).reshape(len(S),4,-1)
R_=abs(A[:,None,1]-Rv[None,:,3]).sum(2)<=c['threshold'];D_=abs(A[:,None,2]-Rv[None,:,0]).sum(2)<=c['threshold']
grid=[None]*49;used=set();cnt=0;sols=[]
def go(i):
    global cnt;cnt+=1
    if i==49:sols.append(','.join('%s:%d'%S[z] for z in grid));return
    y,x=divmod(i,7);want=[y==0,x==6,y==6,x==0]
    for z,s in enumerate(S):
        if s[0] in used or (i==0 and s[0]!=c['anchor']):continue
        if [dark[s,d] for d in range(4)]!=want:continue
        if x and not R_[grid[i-1],z] or y and not D_[grid[i-7],z]:continue
        grid[i]=z;used.add(s[0]);go(i+1);used.discard(s[0])
go(0);print(cnt,len(sols),sols[:1])
if save(3,[X0,sols[0]]):show(4)
'''

# ==================== s4.py ====================
FILES['s4.py'] = r'''
from drv import *;import itertools
from ortools.sat.python import cp_model
j=ob(4)['cages.json'];N=8;m=cp_model.CpModel();v=[m.NewIntVar(1,8,'') for _ in range(64)]
for i in range(8):m.AddAllDifferent(v[i*8:i*8+8]);m.AddAllDifferent(v[i::8])
for c in j['cages']:m.Add(sum(v[i] for i in c['cells'])==c['sum'])
for i,d in j['givens']:m.Add(v[i]==d)
s=cp_model.CpSolver();print(s.StatusName(s.Solve(m)));g=''.join(str(s.Value(x)) for x in v)
j=ob(4,1)['telegraph.json'];tb=[int(c) for c in j['transmitted_bits']];L=len(tb);n=j['lanes']
order=[i for l in range(n) for i in range(l,L,n)]
miss=sorted(k for k,x in j['partial_lengths'].items() if x is None)
def bursts(w):return [(a,l) for l in j['burst_lengths'] for a in range(w[0],w[1]-l+1)]
res=[]
for pm in set(itertools.permutations(j['erased_length_multiset'])):
    ln=dict(j['partial_lengths']);ln.update(zip(miss,pm));code=0;pl=0;D={}
    for l,c in sorted((l,c) for c,l in ln.items()):
        code<<=l-pl if pl else 0;pl=l;D[(l,code)]=c;code+=1
    for b1 in bursts(j['burst_windows'][0]):
        for b2 in bursts(j['burst_windows'][1]):
            t=tb[:]
            for a,l in(b1,b2):
                for i in range(a,a+l):t[i]^=1
            o=[0]*L
            for i,q in enumerate(order):o[q]=t[i]
            c=l=0;out=[]
            for b in o:
                c=c*2+b;l+=1
                if (l,c) in D:out.append(D[l,c]);c=l=0
                elif l>12:break
            if l or len(out)!=j['plaintext_length']:continue
            T=''.join(out)
            if zlib.crc32(T.encode())==j['crc32']:res.append(T+'|%d:%d,%d:%d|'%(b1+b2)+','.join('%s:%d'%z for z in zip(miss,pm)))
print(res)
if save(4,[g,res[0]]):show(5)
'''

# ==================== s5.py ====================
FILES['s5.py'] = r'''
from drv import *;import itertools
j=ob(5)['observations.json'];A=j['alphabet'];f=[]
for y,px,mk in sorted(j['rows']):
    q=[v^(mk^17) for v in px];f+=q[::-1] if y&1 else q
a=''.join(A[f[i]&31] for i in j['indices']);print(a,sha(a)==j['answer_sha256'])
j=ob(5,1)['observations.json'];X=[];Y=[]
for a_,b in j['probes']:
    for i in range(0,len(a_),7):X.append(a_[i:i+7]);Y.append(b[i:i+7])
perm={};sub={}
for o in range(7):
    for i in range(7):
        m={};
        if all(m.setdefault(y[o],x[i])==x[i] for x,y in zip(X,Y)):perm.setdefault(o,[]).append(i);sub.update(m)
print(perm,len(sub));t=j['target'];r=''
for i in range(0,len(t),7):
    b=['']*7
    for o in range(7):b[perm[o][0]]=sub[t[i+o]]
    r+=''.join(b)
r=r[:j['length']];print(r,sha(r)==j['answer_sha256'])
if save(5,[a,r]):show(6)
'''

# ==================== s6.py ====================
FILES['s6.py'] = r'''
from drv import *;from ml import *;from sympy import primerange
o=ob(6);b=o['bench.json'];j=o['mirrors.json'];lo,hi=b['prime_interval']
c=[(sum((a*q+c-r)%p==0 for a,q,c,r in b['register_tests']),p) for p in primerange(lo,hi+1)];c.sort();print(c[-2:]);p=c[-1][1]
n,g,h=affine(b['tag_calibration'],p);print(n,g,h);rows=[((r['tag']-h)*pow(g,-1,p)%p,r['pair']) for r in j['rows']]
dg=j['degree'];e=j['corrupted_pairs']
S,_,b1=rat([(x,sum(q)%p) for x,q in rows],dg,0,e,p);Q,_,b2=rat([(x,q[0]*q[1]%p) for x,q in rows],2*dg,0,e,p);print(_,sorted(b1)==sorted(b2),len(b1))
A,B=unmix(S,Q,p);f=lambda v:','.join(map(str,v));a1=f"{p},{g},{h}|{f(A)}|{f(B)}|{f(sorted(b1))}";print(a1)
o=ob(6,1);c=o['card.json'];from collections import Counter
V=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in c['calibration']];L=[o['lanes/%d.bin'%i] for i in range(8)];W=[None]*8
for s in range(8):
    q=max((Counter(a[i]^b[s] for a,b in V).most_common(1)[0][::-1],i) for i in range(8));W[q[1]]=bytes(v^q[0][1] for v in L[s])
d=bytes(v for t in zip(*W) for v in t)[:c['size']];print(hashlib.sha256(d).hexdigest()==c['archive_sha256'],d[256:304])
if save(6,[a1,d[256:304].decode()]):show(7)
'''

# ==================== s7.py ====================
FILES['s7.py'] = r'''
from drv import *;import subprocess
from collections import Counter,defaultdict
j=ob(7)['placement.json'];n=len(j['sites'])
inp=' '.join(str(-1 if v is None else v) for M in(j['placement'],j['distance'],j['interaction']) for r in M for v in r)
a1=subprocess.run(['./qap'],input=f'{n} {inp}',capture_output=True,text=True);print(a1);a1=a1.stdout.strip()
o=ob(7,1);c=o['compound-traces.json'];r=o['recording.json'];Q=c['states'];A=c['input_symbols'];T=c['traces']
print(Counter(len(t['inputs']) for t in T))
O={}
for t in T:assert O.setdefault((t['start'],t['inputs'][0]),t['outputs'][0])==t['outputs'][0]
print(len(O),len(Q)*4)
sc=defaultdict(Counter)
for t in T:
    if len(t['inputs'])>1:
        for q in Q:sc[t['start'],t['inputs'][0]][q]+=O[q,t['inputs'][1]]==t['outputs'][1]
    else:sc[t['start'],t['inputs'][0]][t['end']]+=100
nx={}
for k in O:nx[k]=sc[k].most_common(1)[0][0]
def bad(nx,show=0):
    z=0;ee=0
    for t in T:
        s=t['start'];w=[]
        for i,(a,u) in enumerate(zip(t['inputs'],t['outputs'])):
            if O[s,a]!=u:w.append(i)
            s=nx[s,a]
        z+=len(w)+5*(s!=t['end'])+5*sum(i!=1 for i in w)
    return z
cur=bad(nx);print(cur,[ (k,v.most_common(3)) for k,v in sc.items()][:8])
imp=True
while imp:
    imp=False
    for k in nx:
        for q in Q:
            old=nx[k]
            if q==old:continue
            nx[k]=q;z=bad(nx)
            if z<cur:cur=z;imp=True
            else:nx[k]=old
print(cur)
# decode: distinct outputs within a state => deterministic
s=r['initial'];x=''
for u in r['encoded']:
    a=[a for a in A if O[s,a]==u]
    if not a:print('stuck',len(x));break
    x+=a[0];s=nx[s,a[0]]
print(x,s==r['terminal'],zlib.crc32(x.encode())==r['crc32'])
tb='\n'.join(f"{q},{a},{O[q,a]},{nx[q,a]}" for q in Q for a in A)
if save(7,[a1,x+'|'+sha(tb)]):show(8)
'''

# ==================== s8.py ====================
FILES['s8.py'] = r'''
from drv import *;from ortools.sat.python import cp_model
j=ob(8)['observations.json'];p=65537;lg={};v=1
for i in range(65536):lg[v]=i;v=v*3%p
a=''.join(chr(pow(t,pow(lg[j['calibration'][i%8][1]],-1,65536),p)) for i,t in enumerate(j['target']));print(a,sha(a)==j['answer_sha256'])
j=ob(8,1)['spectrum-graph.json'];C=j['costs'];n=len(C);adj=[[] for _ in C]
for u,v in j['edges']:adj[u].append(v);adj[v].append(u)
def solve(fix,ub=None):
    m=cp_model.CpModel();x=[[m.NewBoolVar('') for _ in range(4)] for _ in C]
    for r in x:m.AddExactlyOne(r)
    for u,v in j['edges']:
        for c in range(4):m.AddAtMostOne([x[u][c],x[v][c]])
    for i,c in fix.items():m.Add(x[i][c]==1)
    m.Minimize(sum(C[i][c]*x[i][c] for i in range(n) for c in range(4)));s=cp_model.CpSolver();s.parameters.num_workers=2
    return s.ObjectiveValue() if s.Solve(m)==4 else None
b=solve({});F={}
for i in range(n):
    for c in range(4):
        if solve({**F,i:c})==b:F[i]=c;break
q=f"{int(b)}|"+''.join(str(F[i]) for i in range(n));print(q)
if save(8,[a,q]):show(9)
'''

# ==================== s9.py ====================
FILES['s9.py'] = r'''
from drv import *;from fractions import Fraction as Fr;from collections import Counter
j=ob(9)['press.json'];w=j['weights'];T=sum(w);x=Fr(int(j['tag_hex'],16),2**j['denominator_power']);a=''
for _ in range(j['length']):
    c=0
    for ch,u in zip(j['alphabet'],w):
        if x*T<c+u:a+=ch;x=(x*T-c)/u;break
        c+=u
print(a,zlib.crc32(a.encode())==j['crc32'])
o=ob(9,1);L=o['left-register.json']['records'];R=o['right-register.json'];tr=[]
for r in range(5):
    tr.append(max((*Counter(b[r]-s*q[l] for q,b in R['calibration']).most_common(1)[0][::-1],l,s) for l in range(5) for s in(1,-1)))
print(tr)
res=[]
for u in L:
    e=[s*u['signature'][l]+of for _,of,l,s in tr]
    h=[v['id'] for v in R['records'] if sum(a==b for a,b in zip(e,v['signature']))>=4];assert len(h)==1,h;res.append(u['id']+':'+h[0])
b=','.join(sorted(res));print(b)
if save(9,[a,b]):show(10)
'''

# ==================== s10.py ====================
FILES['s10.py'] = r'''
from drv import *;from nono import *;import numpy as np
o=ob(10);c=o['impulse-calibration.json'];r=o['shuffled-ring.json'];T=c['trials'];g=np.random.default_rng(0)
X=np.array([t[0]+[1] for t in T],float);y=np.array([t[1] for t in T],float)
while 1:
    i=g.choice(len(y),10,False)
    try:w=np.rint(np.linalg.solve(X[i],y[i]))
    except:continue
    if (X@w!=y).sum()==c['faults']:break
w=[int(v) for v in w];print(w);S=r['samples']
for k in range(len(S)):
    h=r['history_oldest_first'][:];
    for v in S[k:]+S[:k]:
        t=v-w[9]-sum(w[i]*h[-i] for i in range(1,9))
        if not 32<=t<127:break
        h.append(t)
    else:
        a=bytes(h[8:]);print(k,a)
        if zlib.crc32(a)==r['message_crc32']:break
a=a.decode()+'|'+','.join(map(str,w))
j=ob(10,1)['damaged-clues.json'];n=j['size'];m=cp_model.CpModel();G=[[m.NewBoolVar('') for _ in range(n)] for _ in range(n)]
for i in range(n):
    line(m,G[i],j['rows'][i]['runs'],j['rows'][i]['total']);line(m,[G[q][i] for q in range(n)],j['columns'][i]['runs'],j['columns'][i]['total'])
h=n//2
for q,t in enumerate(j['quadrants']):m.Add(sum(G[y+h*(q//2)][x+h*(q%2)] for y in range(h) for x in range(h))==t)
m.Add(sum(G[i][i] for i in range(n))==j['diagonals'][0]);m.Add(sum(G[i][n-1-i] for i in range(n))==j['diagonals'][1])
s=cp_model.CpSolver();s.parameters.num_workers=2;print(s.StatusName(s.Solve(m)),s.WallTime());b=''.join(str(s.Value(v)) for R in G for v in R);print(b)
if save(10,[a,b]):show(11)
'''

# ==================== s11.py ====================
FILES['s11.py'] = r'''
from drv import *;from ml import solve
j=ob(11)['parity-card.json'];K={int(a):b for a,b in j['known'].items()};N=169;U=[i for i in range(N) if i not in K]
M=[[1 if u in set(q['cells']) else 0 for u in U] for q in j['parities']];b=[(q['parity']+sum(K.get(c,0) for c in q['cells']))%2 for q in j['parities']]
s,nl=solve(M,b,2);K.update(zip(U,s));a=''.join(str(K[i]) for i in range(N));print(len(U),len(nl),zlib.crc32(a.encode())==j['checksum'])
j=ob(11,1)['observations.json'];B=j['bases'];n=len(B)
def dg(v):
    r=[]
    for q in B:r.append(v%q);v//=q
    return r
P=[(dg(v),d) for v,d in j['probes']]
pm=[[i for i in range(n) if all(x[i]==d[o] for x,d in P)] for o in range(n)];print(pm)
D=[0]*n
for o in range(n):D[pm[o][0]]=j['target'][o]
v=0
for q,d in list(zip(B,D))[::-1]:v=v*q+d
print(v,sha(str(v))==j['answer_sha256'])
if save(11,[a,str(v)]):show(12)
'''

# ==================== s12.py ====================
FILES['s12.py'] = r'''
from drv import *;from ml import ev
j=ob(12)['observations.json'];x=[int(v) for v in j['terminal']]
for i,q,c in j['operations'][::-1]:x[i]-=c*x[q]**2
a=','.join(map(str,x));print(a,sha(a)==j['answer_sha256'])
j=ob(12,1)['observations.json'];p=j['p'];C=j['coefficients'];b=''
for c in(C,C[::-1]):
    r=[x for x in range(p) if ev(c,x,p)==0];t=','.join(map(str,r));print(t,sha(t)==j['answer_sha256'])
    if sha(t)==j['answer_sha256']:b=t;break
if save(12,[a,b]):show(13)
'''

# ==================== s13.py ====================
FILES['s13.py'] = r'''
from drv import *;from collections import Counter
j=ob(13)['alignment.json'];A,B=j['first'],j['second'];S,D,I=j['substitution'],j['deletion'],j['insertion'];n,m=len(A),len(B)
F=[[1e9]*(m+2) for _ in range(n+2)];F[n][m]=0
opt=lambda i,k:[x for x in((D[A[i]]+F[i+1][k],'D',1,0) if i<n else 0,(I[B[k]]+F[i][k+1],'I',0,1) if k<m else 0,(S[A[i]][B[k]]+F[i+1][k+1],'M',1,1) if i<n and k<m else 0) if x]
for i in range(n,-1,-1):
    for k in range(m,-1,-1):
        if (i,k)!=(n,m):F[i][k]=min(opt(i,k))[0]
i=k=0;s=''
while (i,k)!=(n,m):_,c,a,b=min(opt(i,k));s+=c;i+=a;k+=b
a=f"{F[0][0]}|{s}";print(a)
j=ob(13,1)['observations.json'];P=j['probes'];mp=[];
for o in range(7):mp.append(max((*Counter(x[i]^y[o] for x,y in P).most_common(1)[0][::-1],i) for i in range(7)))
print(mp);r=b''
for t in j['target']:
    d=[None]*7
    for o,v in enumerate(t):
        if v is not None:d[mp[o][2]]=v^mp[o][1]
    x=0
    for v in d:x^=v or 0
    d=[x if v is None else v for v in d];r+=bytes(d[:6])
print(r);b=next(q for q in(r.decode(),r.rstrip(b'\0').decode(),r[:32].decode()) if sha(q)==j['answer_sha256'])
if save(13,[a,b]):show(14)
'''

# ==================== s14.py ====================
FILES['s14.py'] = r'''
from drv import *;from ml import *
j=ob(14)['observations.json'];p=257
P,Q,b=rat([(x,(y-pow(x,9,p))%p) for x,y in j['observations']],8,0,5,p);P=P+[0]*(9-len(P))+[1];r=[x for x in range(p) if ev(P,x,p)==0];a=','.join(map(str,r));print(len(b),a,sha(a)==j['answer_sha256'])
j=ob(14,1)['observations.json'];w=j['width'];A=j['alphabet'];s='';q=[]
for x,y,z in j['scans']:
    m=max((sum(x[(i+k)%w]==y[i] for i in range(w)),k) for k in range(w));q.append(m);s+=A[(m[1]-1)%32]
print(q[:5],s,sha(s)==j['answer_sha256'])
if save(14,[a,s]):show(15)
'''

# ==================== s15.py ====================
FILES['s15.py'] = r'''
from drv import *;import itertools,numpy as np
j=ob(15)['observations.json'];n=j['width'];P=j['probes']
def col(f):return sum(f(x,y)<<k for k,(x,y) in enumerate(P))
IN=[col(lambda x,y:x>>i&1) for i in range(n)];OUT=[col(lambda x,y:y>>i&1) for i in range(n)];one=(1<<len(P))-1
def red(v,B):
    c=0
    for pv,b,m in B:
        if v>>pv&1:v^=b;c^=m
    return v,c
F=[]
for i in range(n):
    B=[]
    for t,v in enumerate([one]+IN[:i]):
        r,c=red(v,B);assert r;B.append((r.bit_length()-1,r,c^(1<<t)))
    T,c=red(OUT[i]^IN[i],B);S=[]
    if i<2:assert T==0;F.append((c,None))
    else:
        for a,b in itertools.combinations(range(i),2):
            r,c2=red(IN[a]&IN[b],B)
            if r==T:S.append((c^c2,(a,b)))
        assert len(S)==1,(i,len(S));F.append(S[0])
par=lambda v:bin(v).count('1')&1
r=b''
for y in j['target']:
    x=0
    for i,(c,q) in enumerate(F):
        x|=((y>>i&1)^(c&1)^par((c>>1)&x)^(0 if q is None else (x>>q[0]&1)&(x>>q[1]&1)))<<i
    r+=x.to_bytes(3,'little')
print(r);a=r.rstrip(b'\0').decode();print(sha(a)==j['answer_sha256']);json.dump(a,open('a15.json','w'))
import numpy as np,io,scipy.io.wavfile as w
o=ob(15,1);c=o['receiver-card.json'];r,x=w.read(io.BytesIO(o['receiver.wav']));d=x[:,0].astype(float)-x[:,1]
k=1.025;N=[656,820];A=c['alphabet'];F=np.array(c['low_nominal_hz']+c['high_nominal_hz'])/k
C=np.array([np.r_[0,np.cumsum(d*np.exp(-2j*np.pi*f*np.arange(len(d))/r))] for f in F])
best=[]
for ph in(0,1):
    for s in range(0,1001):
        b=np.r_[s,s+np.cumsum([N[(i+ph)%2] for i in range(61)])]
        if b[-1]>=C.shape[1]:continue
        P=abs(C[:,b[1:]]-C[:,b[:-1]]);t=''.join(A[l*8+h] for l,h in zip(P[:4].argmax(0),P[4:].argmax(0)))
        q=P[:4].max(0).sum()+P[4:].max(0).sum()
        v=0
        for z in t[54:]:v=v*32+A.index(z)
        best.append((zlib.crc32(t[6:54].encode())==v,q,ph,s,t))
best.sort();print(best[-3:]);t=best[-1][4]
if save(15,[json.load(open('a15.json')),t[6:54]]):show(16)
'''

# ==================== s16.py ====================
FILES['s16.py'] = r'''
from drv import *
j=ob(16)['observations.json'];a=next(f'{x},{y}' for x in range(1,12) for y in range(1,12) if sha(f'{x},{y}')==j['answer_sha256']);print(a)
j=ob(16,1)['parse.json'];T=j['terminals'];n=len(T);C={}
for L in range(1,n+1):
    for i in range(n-L+1):
        k=i+L
        for s in j['symbols']:
            if L==1:C[i,k,s]=(j['leaf_costs'][s][T[i]],f'{s}({T[i]})');continue
            q=[]
            for p,l,r,c in j['rules']:
                if p!=s:continue
                for m in range(i+1,k):
                    u=C.get((i,m,l));v=C.get((m,k,r))
                    if u and v:q.append((c+u[0]+v[0],f'{s}({u[1]},{v[1]})'))
            if q:C[i,k,s]=min(q)
r=C[0,n,j['root']];b=f'{r[0]}|{r[1]}';print(b)
if save(16,[a,b]):show(17)
'''

# ==================== s17.py ====================
FILES['s17.py'] = r'''
from drv import *;from ml import solve;from ortools.sat.python import cp_model
j=ob(17)['projection.json'];n=36;m=cp_model.CpModel();x=[m.NewIntVar(0,3,'') for _ in range(n)]
for i in range(6):m.Add(sum(x[i*6:i*6+6])==j['row_totals'][i]);m.Add(sum(x[i::6])==j['column_totals'][i])
B=[]
for q in j['measurements']:
    b=m.NewBoolVar('');B.append(b);m.Add(sum(c*v for c,v in zip(q['mask'],x) if c)==q['reading']).OnlyEnforceIf(b.Not())
m.Add(sum(B)==j['faults']);s=cp_model.CpSolver();s.parameters.num_workers=2;print(s.StatusName(s.Solve(m)),s.WallTime())
a=''.join(str(s.Value(v)) for v in x)+'|'+','.join(sorted(q['id'] for q,b in zip(j['measurements'],B) if s.Value(b)));print(a)
j=ob(17,1)['observations.json'];p=257;M=[];b=[]
for X,Y in j['probes']:
    M.append([X[0],1,1]);b.append(Y[0]);M.append([X[1],1,3]);b.append(Y[1]-5*X[0]-Y[0])
w,N=solve(M,b,p);A,Bb,S=w;print(w,N);r=''
for y in j['target']:
    u=(y-Bb-S)*pow(A,-1,p)%p;r+=chr(u);S=(3*S+5*u+y)%p
print(r,sha(r)==j['answer_sha256'])
if save(17,[a,r]):show(18)
'''

# ==================== s18.py ====================
FILES['s18.py'] = r'''
from drv import *;import numpy as np;from collections import Counter
j=ob(18)['budgets.json'];I=j['items'];n=len(I);W=[np.zeros(1,np.int32) for _ in range(4)]
for it in I:
    for k,v in enumerate(it['costs']+[it['value']]):W[k]=np.concatenate([W[k],W[k]+v])
ok=(W[0]<=j['budgets'][0])&(W[1]<=j['budgets'][1])&(W[2]<=j['budgets'][2]);v=np.where(ok,W[3],-1);b=v.max()
a=min(sorted(I[i]['id'] for i in range(n) if m>>i&1) for m in map(int,np.flatnonzero(v==b)));a=f'{b}|'+','.join(a);print(a)
j=ob(18,1)['observations.json'];p=251;best=(0,)
for al in range(p):
    D=[[(c[i]-al*c[i-1]-m[i])%p for i in range(1,64)] for m,c in j['probes']]
    for per in range(5,11):
        C=[Counter() for _ in range(per)]
        for d in D:
            for i,v in enumerate(d):C[(i+1)%per][v]+=1
        s=sum(c.most_common(1)[0][1] for c in C)
        if s>best[0]:best=(s,al,per,[c.most_common(1)[0][0] for c in C])
print(best,len(j['probes'])*63);_,al,per,K=best
t0=Counter((c[0]-m[0])%p for m,c in j['probes']).most_common(1)[0][0];T=j['target'];r=''
for i,c in enumerate(T):r+=chr((c-(t0 if i==0 else K[i%per]+al*T[i-1]))%p)
print(r,sha(r)==j['answer_sha256'])
if save(18,[a,r]):show(19)
'''

# ==================== s19.py ====================
FILES['s19.py'] = r'''
from drv import *;import numpy as np,io,scipy.io.wavfile as w,itertools
from fractions import Fraction as Fr;from collections import Counter
from ml import *
o=ob(19);R=o['beacon-ranges.json'];C=o['relative-control.json']
Tm={'F0':[(0,1,0),(1,1,0),(2,1,0)]}
ap=lambda f,v:[c*v[l]+q for l,c,q in Tm[f]]
prs={(t['a'],t['b']) for t in C['ties']};print(prs)
while len(Tm)<len(C['frames']):
    for a,b in prs:
        for u,v,ku,kv in((a,b,'a_local','b_local'),(b,a,'b_local','a_local')):
            if u in Tm and v not in Tm:
                X=[(ap(u,t[ku]),t[kv]) for t in C['ties'] if (t['a'],t['b'])==(a,b)];M=[]
                for r in range(3):M.append(max((*Counter(g[r]-c*z[l] for g,z in X).most_common(1)[0][::-1],l,c) for l in range(3) for c in(-3,-2,-1,1,2,3)))
                print(v,'via',u,M);Tm[v]=[(l,c,q) for _,q,l,c in M]
bad=sorted(t['id'] for t in C['ties'] if ap(t['a'],t['a_local'])!=ap(t['b'],t['b_local']));print(len(bad),Counter(z[:2] for z in bad))
S=[(s['id'],np.array(ap(s['frame'],s['local'])),s['squared_range']) for s in R['stations']];g=np.random.default_rng(0);seen={}
G=np.array([s[1] for s in S]);Q=np.array([s[2] for s in S])
for _ in range(40000):
    i=g.choice(len(S),4,False);A=2*(G[i[1:]]-G[i[0]]).astype(float);b=(G[i[1:]]**2).sum(1)-(G[i[0]]**2).sum()-Q[i[1:]]+Q[i[0]]
    if abs(np.linalg.det(A))<1:continue
    x=np.rint(np.linalg.solve(A,b)).astype(int)
    if tuple(x) in seen or abs(x).max()>1e6:continue
    seen[tuple(x)]=int((((G-x)**2).sum(1)==Q).sum())
top=sorted(seen.items(),key=lambda z:-z[1])[:4];print(top);x=np.array(top[0][0])
br=sorted(s[0] for s,e in zip(S,((G-x)**2).sum(1)==Q) if not e)
a1=','.join(str(int(v)) for v in x)+'|'+','.join(bad)+'|'+','.join(br);print(a1)
o=ob(19,1);c=o['terminal-card.json'];_,tr=w.read(io.BytesIO(o['training.wav']));_,rx=w.read(io.BytesIO(o['recording.wav']));print(len(tr),len(tr)/32,len(rx))
L=len(tr)//32;k=L/c['nominal_training_samples'];NF=np.array(c['nominal_frequency_candidates']);F=NF/k
cum=lambda d:np.array([np.r_[0,np.cumsum(d*np.exp(-2j*np.pi*f*np.arange(len(d))/8000))] for f in F])
K=cum(tr.astype(float));cb={}
for i,s in enumerate(c['training_symbols']):
    P=abs(K[:,(i+1)*L]-K[:,i*L]);q=np.argsort(P)[::-1];cb[s]=tuple(sorted((int(q[0]),int(q[1]))));
    if P[q[1]]<2*P[q[2]]:print('weak',s,P[q[:4]])
print(len(set(cb.values())));A=c['alphabet'];K=cum(rx.astype(float));n=77
cl=np.array([cb[s][0] for s in A]);ch=np.array([cb[s][1] for s in A]);best=[]
sy=[A.index(z) for z in c['sync']]
for d in c['actual_duration_delta_candidates']:
  for sh in range(540,720):
    for ph in(0,1):
      D=[sh,sh+d][::-1 if ph else 1];e=np.r_[0,np.cumsum([D[i%2] for i in range(n)])]
      for s0 in range(0,601,8):
        if s0+e[-1]>=K.shape[1]:break
        b=s0+e[:7];P=abs(K[:,b[1:]]-K[:,b[:-1]]);best.append((sum(P[cl[y],i]+P[ch[y],i] for i,y in enumerate(sy))/ (b[-1]-b[0])**.5,d,sh,ph,s0))
best.sort(reverse=True);print(best[:5]);a2=None
for _,d,sh,ph,s0 in best[:3000]:
    D=[sh,sh+d][::-1 if ph else 1];b=s0+np.r_[0,np.cumsum([D[i%2] for i in range(n)])];P=abs(K[:,b[1:]]-K[:,b[:-1]]);t=''.join(A[i] for i in (P[cl]+P[ch]).argmax(0))
    v=0
    for z in t[70:]:v=v*32+A.index(z)
    if v==zlib.crc32(t[6:70].encode()):
        print(d,sh,ph,s0,t);a2=t[6:70]+'|'+','.join(f'{NF[cb[s][0]]}/{NF[cb[s][1]]}' for s in A);print(a2);break
if a2 and save(19,[a1,a2]):show(20)
'''

# ==================== s20.py ====================
FILES['s20.py'] = r'''
from drv import *;import random
from collections import Counter
j=ob(20)['observations.json'];P=j['probes'];mp=[max((*Counter((x>>i^y>>o)&1 for x,y in P).most_common(1)[0][::-1],i) for i in range(8)) for o in range(8)];print(mp)
N=[]
for y in j['channel']:
    x=0
    for o,(n,c,i) in enumerate(mp):x|=((y>>o&1)^c)<<i
    s=0
    for q in range(1,8):
        if x>>(q-1)&1:s^=q
    if s:x^=1<<(s-1)
    N.append((x>>2&1)*8+(x>>4&1)*4+(x>>5&1)*2+(x>>6&1))
a=None
for f in(lambda u,v:u*16+v,lambda u,v:v*16+u):
    t=''.join(chr(f(u,v)) for u,v in zip(N[::2],N[1::2]))
    if sha(t)==j['answer_sha256']:a=t
print(a)
if __name__=='__main__':
    j=ob(20,1)['observations.json'];C=j['constraints'];V=sorted({v for c in C for v in c[:2]});print(len(V),len(C));best=(-1,)
    for _ in range(20000):
        random.shuffle(C);par={v:(v,0) for v in V}
        def fd(v):
            o=0
            while par[v][0]!=v:o+=par[v][1];v=par[v][0]
            return v,o
        for x,y,d in C:
            (rx,ox),(ry,oy)=fd(x),fd(y)
            if rx!=ry:par[ry]=(rx,ox+d-oy)
        pos={v:fd(v)[1] for v in V};n=sum(pos[y]-pos[x]==d for x,y,d in C)
        if n>best[0]:best=(n,pos)
        if n>=len(C)-6:break
    print(best[0]);o=sorted(V,key=best[1].get);b=None
    for q in(o,o[::-1]):
        if sha(','.join(q))==j['answer_sha256']:b=','.join(q)
    print(b)
    if a and b and save(20,[a,b]):show(21)
'''

# ==================== s21.py ====================
FILES['s21.py'] = r'''
from drv import *
o=ob(21);c=o.pop('card.json');S={};bs=c['block_bytes'];n=c['data_lanes']
for v in o.values():
    if zlib.crc32(v[:-4])==int.from_bytes(v[-4:],'big'):S[int.from_bytes(v[:2],'big'),v[2]]=v[3:-4]
d=b''
for s in range(c['stripes']):
    m=[l for l in range(n+1) if (s,l) not in S];print(m)
    if m:
        x=0
        for l in range(n+1):
            if l!=m[0]:x^=int.from_bytes(S[s,l],'big')
        S[s,m[0]]=x.to_bytes(bs,'big')
    for l in range(n):d+=S[s,l]
d=d[:c['size']];print(hashlib.sha256(d).hexdigest()==c['archive_sha256']);a=d[256:304].decode();print(a)
j=ob(21,1)['observations.json'];pi={z:y for x,y,z in j['probes']};b=','.join(str(pi[t]) for t in j['target']);print(sha(b)==j['answer_sha256'])
if save(21,[a,b]):show(22)
'''

# ==================== s22.py ====================
FILES['s22.py'] = r'''
from drv import *;from ml import solve;import random
j=ob(22)['observations.json'];F={};G={};ok=True
for x,y in j['probes']:
    L,R=x>>4,x&15;l,r=y>>4,y&15
    ok&=F.setdefault(R,l^L)==l^L and G.setdefault(l,r^R)==r^R
print(ok,len(F),len(G));a=''
for y in j['target']:
    l,r=y>>4,y&15;R=r^G[l];a+=chr((l^F[R])<<4|R)
print(a,sha(a)==j['answer_sha256'])
j=ob(22,1)['observations.json'];p=257;random.seed(1)
def ap(m,x):
    a,b,c,d=m;n,q=(a,c) if x==p else ((a*x+b)%p,(c*x+d)%p)
    return p if q==0 else n*pow(q,-1,p)%p
while 1:
    s=random.sample(j['probes'],3);M=[]
    for x,y in s:
        X=[1,0] if x==p else [x,1]
        # y*(cX+d)=aX+b
        M.append(X+[-y*v for v in X] if y!=p else [0,0]+X)
    _,N=solve(M,[0]*3,p)
    if len(N)!=1:continue
    m=N[0]
    if (m[0]*m[3]-m[1]*m[2])%p==0:continue
    if sum(ap(m,x)==y for x,y in j['probes'])>=len(j['probes'])-9:break
iv={ap(m,x):x for x in range(p+1)};b=''.join(chr(iv[t]) for t in j['target']);print(b,sha(b)==j['answer_sha256'])
if save(22,[a,b]):show(23)
'''

# ==================== s23.py ====================
FILES['s23.py'] = r'''
from drv import *;from collections import Counter,defaultdict;import random,itertools
j=ob(23)['phase-mesh.json'];p=j['modulus'];A=defaultdict(list)
for r in j['readings']:A[r['a']].append((r['b'],-r['delta']));A[r['b']].append((r['a'],r['delta']))
an,av=j['anchor'];best=(-1,)
for root in j['nodes'][:5]:
    # initial by two-hop votes
    pos={root:0}
    d1={b:-d for b,d in A[root]}
    for v in j['nodes']:
        if v!=root:pos[v]=Counter([(d1[u]+d)%p for u,d in A[v] if u!=root]+[d1[v]%p]).most_common(1)[0][0]
    for _ in range(20):
        new={v:Counter((pos[u]+d)%p for u,d in A[v]).most_common(1)[0][0] for v in j['nodes']}
        if new==pos:break
        pos=new
    s=(av-pos[an])%p;pos={v:(q+s)%p for v,q in pos.items()}
    bad=sorted(r['id'] for r in j['readings'] if (pos[r['b']]-pos[r['a']]-r['delta'])%p)
    if best[0]<0 or len(bad)<best[0]:best=(len(bad),pos,bad)
print(best[0],j['faults']);a=','.join(str(best[1][v]) for v in j['nodes'])+'|'+','.join(best[2])
j=ob(23,1)['logic-samples.json'];E=j['examples'];n=len(E);mon=[()]+[(i,) for i in range(8)]+list(itertools.combinations(range(8),2))
ft=lambda x:sum(all(x>>i&1 for i in m)<<k for k,m in enumerate(mon))
X=[ft(x) for x,_ in E];full=[ft(x) for x in range(256)];pc=lambda v:bin(v).count('1');T=[0]*256;errs=[]
random.seed(0)
for bit in range(8):
    Y=[y>>bit&1 for _,y in E];best=(999,0);
    for it in range(400):
        B={}
        for i in random.sample(range(n),n):
            v=X[i]|Y[i]<<37
            while v&((1<<37)-1):
                h=(v&((1<<37)-1)).bit_length()-1
                if h in B:v^=B[h]
                else:B[h]=v;break
            if len(B)==37:break
        w=0
        for h in range(37):
            v=B[h];
            if (v>>37&1)^(pc(v&w&((1<<h)-1))&1):w|=1<<h
        e=sum((pc(x&w)&1)!=y for x,y in zip(X,Y));best=min(best,(e,w))
    errs.append(best[0])
    for x in range(256):T[x]|=(pc(full[x]&best[1])&1)<<bit
print(errs,len(set(T)));iv={y:x for x,y in enumerate(T)};m=bytes(iv.get(c,0) for c in j['ciphertext']);print(m,zlib.crc32(m)==j['crc32'])
if save(23,[a,m.decode()+'|'+bytes(T).hex()]):show(24)
'''

# ==================== s24.py ====================
FILES['s24.py'] = r'''
from drv import *;import base64;from collections import Counter,defaultdict;import itertools
j=ob(24)['observations.json'];d=base64.b64decode(j['rgb']);W=j['width'];a=None
for f in(lambda u,v:v*W+u,lambda u,v:u*W+v):
    bits=''.join(str((d[3*f(u,v)]^d[3*f(u,v)+1]^d[3*f(u,v)+2])&1) for u,v in j['fiducials']);t=''.join(chr(int(bits[i:i+8],2)) for i in range(0,len(bits),8))
    if sha(t)==j['answer_sha256']:a=t
print(a)
o=ob(24,1);c=o['archive-card.json'];k=o['codec-calibration.json']
I={w['index']:Counter(w['observations']).most_common(1)[0][0] for w in k['witnesses']};M0=[I[i] for i in range(len(I))];print(len(set(M0)),len(M0))
C=defaultdict(dict)
for n,b in o.items():
    if not n.endswith('dat'):continue
    crc=int.from_bytes(b[:4],'big');sz=int.from_bytes(b[4:6],'big');par=b[6];s=b[7:];M=M0[:];out=[]
    try:
        for q,i in zip(s[::2],s[1::2]):
            assert q and len(out)<=sz
            for _ in range(q):v=M.pop(i);M.insert(0,v);out.append(v)
        assert len(out)==sz and len(s)%2==0
    except Exception as e:continue
    order=sorted(range(sz),key=lambda i:out[i])
    for r in range(sz):
        p=r;w=[]
        for _ in range(sz):p=order[p];w.append(out[p])
        w=bytes(w)
        if zlib.crc32(w)==crc:C[w[:2]].setdefault((w,par,crc),n)
print({k.decode():[(p,hex(z)) for _,p,z in v] for k,v in sorted(C.items())})
sol=[]
def go(i,prev,acc):
    if i==c['parts']:
        for z in(b''.join(x[3:] for x in acc),b''.join(acc)):
            if hashlib.sha256(z).hexdigest()==c['archive_sha256']:sol.append(b''.join(x[3:] for x in acc))
        return
    for w,par,crc in C[b'%02d'%i]:
        if (i==0 or par==prev&255) and (i<c['parts']-1 or crc==c['terminal_crc32']):go(i+1,crc,acc+[w])
go(0,0,[]);print(sol)
if save(24,[a,sol[0].decode()]):show(25)
'''

# ==================== s25.py ====================
FILES['s25.py'] = r'''
from drv import *;from collections import Counter,defaultdict;import itertools
from fractions import Fraction as Fr;from math import isqrt
j=ob(25)['observations.json'];T=defaultdict(list);R=[]
for c,t,l in j['tie_points']:T[c].append((t,l))
Q={}
for c,v in T.items():
    b=(0,)
    for (x,a),(y,e),(z,f) in itertools.combinations(v,3):
        if len({x,y,z})<3:continue
        A=(Fr(f-a,z-x)-Fr(e-a,y-x))/(z-y)
        if A.denominator>1 or A<=0:continue
        A=int(A);B=Fr(e-a,y-x)-A*(x+y)
        if B.denominator>1:continue
        B=int(B);C=a-A*x*x-B*x;b=max(b,(sum(A*t*t+B*t+C==l for t,l in v),A,B,C))
    Q[c]=b;print(c,len(v),b)
for c,l in j['targets']:
    _,A,B,C=Q[c];D=B*B-4*A*(C-l);s=isqrt(D);R.append([ (-B+u)//(2*A) for u in(s,-s) if s*s==D and (-B+u)%(2*A)==0 and 0<=(-B+u)//(2*A)<100000])
print(R);a=','.join(str(r[0]) for r in R);print(sha(a)==j['answer_sha256'])
j=ob(25,1)['observations.json'];P=j['probes'];mp=[max((*Counter((x>>i^y>>o)&1 for x,y in P).most_common(1)[0][::-1],i) for i in range(32)) for o in range(32)]
m=b''
for y in j['target']:
    x=0
    for o,(n,c,i) in enumerate(mp):x|=((y>>o&1)^c)<<i
    m+=x.to_bytes(4,'little')
print(m,sha(m.decode())==j['answer_sha256'])
if save(25,[a,m.decode()]):show(26)
'''

# ==================== s26.py ====================
FILES['s26.py'] = r'''
from drv import *;from ortools.sat.python import cp_model;import itertools
j=ob(26)['chronology.json'];m=cp_model.CpModel();x={e:m.NewIntVar(0,23,e) for e in j['events']};m.AddAllDifferent(x.values())
for a,b in j['precedence']:m.Add(x[a]<x[b])
for g in j['groups']:
    q=sorted(g['members']);m.Add(sum(x[e] for e in q)==g['slot_sum']);m.Add(sum((i+1)*x[e] for i,e in enumerate(q))==g['weighted'])
class C(cp_model.CpSolverSolutionCallback):
    n=0;r=None
    def on_solution_callback(s):
        s.n+=1;t=','.join(sorted(x,key=lambda e:s.Value(x[e])))
        if zlib.crc32(t.encode())==j['order_crc32']:s.r=t;s.StopSearch()
s=cp_model.CpSolver();s.parameters.enumerate_all_solutions=True;c=C();s.Solve(m,c);print(c.n,c.r)
j2=ob(26,1)['seating.json'];R=[]
for p in itertools.permutations(range(10)):
    P=dict(zip(j2['names'],p))
    for q in j2['constraints']:
        d=P[q['a']]-P[q['b']];k=q['kind'];v=q.get('value')
        if k=='distance' and abs(d)!=v or k=='before' and d>=0 or k=='parity' and abs(d)%2!=v or k=='gap' and abs(d)<v:break
    else:R.append(','.join(sorted(P,key=P.get)))
print(R)
if save(26,[c.r,R[0]]):show(27)
'''

# ==================== s27.py ====================
FILES['s27.py'] = r'''
from drv import *;import numpy as np;from collections import Counter
from functools import lru_cache
j=ob(27)['sensor.json'];I=j['impulses'];n=len(I);xb,vb=j['initial_x_bounds'],j['initial_v_bounds'];print(j['divisors'])
X,V,D=[a.ravel().astype(np.int64) for a in np.meshgrid(np.arange(xb[0],xb[1]+1),np.arange(vb[0],vb[1]+1),np.arange(j['divisors'][0],j['divisors'][-1]+1),indexing='ij')]
x,v=X.copy(),V.copy()
for i in I:v=v+i-x//D;x=x+v
lo,hi=j['final_velocity_bounds'];ok=np.flatnonzero((x==j['final_position'])&(v>=lo)&(v<=hi));print(len(ok))
res=[];rd=[(r['tick'],r['sensor']) for r in j['readings']]
for q in ok:
    a,b,d=int(X[q]),int(V[q]),int(D[q]);x0,v0=a,b;P=[]
    for i in I:b=b+i-a//d;a+=b;P.append(a)
    for k in range(j['clock_shifts'][0],j['clock_shifts'][-1]+1):
        for g in j['gain_options']:
            of=[(s-g*P[t+k]) if 0<=t+k<n else None for t,s in rd];c=Counter(o for o in of if o is not None).most_common(1)[0]
            if c[1]>=len(rd)-6 and abs(c[0])<=600:res.append((c[1],f"{x0},{v0},{d},{b},{k},{g},{c[0]}|"+','.join(map(str,sorted(t for (t,_),o in zip(rd,of) if o!=c[0])))))
print(res)
j=ob(27,1)['cargo.json'];w=j['weights'];n=len(w);N=1<<n;inc=[0]*n
for a,b in j['incompatibilities']:inc[a]|=1<<b;inc[b]|=1<<a
good=[False]*N;W=[0]*N;good[0]=True
for m in range(1,N):
    h=m.bit_length()-1;r=m^(1<<h);W[m]=W[r]+w[h];good[m]=good[r] and not inc[h]&r and W[m]<=j['capacity']
G=[[] for _ in range(n)]
for m in range(1,N):
    if good[m]:G[(m&-m).bit_length()-1].append(m)
items=lambda m:[i for i in range(n) if m>>i&1]
for g in G:g.sort(key=items)
@lru_cache(None)
def f(m):
    if not m:return 0
    return 1+min(f(m^s) for s in G[(m&-m).bit_length()-1] if s&m==s)
m=N-1;k=f(m);out=[]
while m:
    s=next(s for s in G[(m&-m).bit_length()-1] if s&m==s and f(m^s)==f(m)-1);out.append(','.join(map(str,items(s))));m^=s
b=f"{k}|"+';'.join(out);print(b)
if save(27,[max(res)[1],b]):show(28)
'''

# ==================== s28.py ====================
FILES['s28.py'] = r'''
from drv import *;from collections import Counter;import itertools,numpy as np
o=ob(28);fx=o['assembler-fixtures.json'];tr=o['compound-traces.json'];prog=o['program.bin'];n=16
F=[(f['logical'],bytes.fromhex(f['packed'])) for f in fx['fixtures']];mp=[max((*Counter(l[i]^p[s] for l,p in F).most_common(1)[0][::-1],i) for i in range(3)) for s in range(3)];print(mp)
def unpack(b):
    r=[]
    for i in range(0,len(b),3):
        t=[0]*3
        for s in range(3):t[mp[s][2]]=b[i+s]^mp[s][1]
        r.append(t)
    return r
T=[(bytes.fromhex(t['before']),unpack(bytes.fromhex(t['packed_stream'])),bytes.fromhex(t['exported_after'])) for t in tr['traces']];P=unpack(prog)
ops=sorted({i[0] for i in P}|{i[0] for t in T for i in t[1]});print(ops,{i[1] for i in P},len({i[2] for i in P}))
NM=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX']
def st(r,n_,a,b,inv=False):
    if n_=='XOR':r[a]^=b
    elif n_=='ADD':r[a]=(r[a]+(-b if inv else b))&255
    elif n_=='ROL':
        s=(-b if inv else b)%8;r[a]=(r[a]<<s|r[a]>>(8-s))&255
    elif n_=='SWAP':r[a],r[b]=r[b],r[a]
    elif n_=='MIX':r[a]=(r[a]+(-r[b] if inv else r[b]))&255
    elif n_=='MUL':r[a]=r[a]*(pow(b|1,-1,256) if inv else b|1)&255
    else:r[a]^=r[b]
S=[]
for pm in itertools.permutations(NM):
    M=dict(zip(ops,pm))
    for b,I,e in T:
        r=list(b)
        try:
            for q,x,y in I:st(r,M[q],x,y)
        except IndexError:break
        if sorted(r)!=sorted(e):break
    else:S.append(M)
print(S);M=S[0];C=[set(range(n)) for _ in range(n)]
for b,I,e in T:
    r=list(b)
    for q,x,y in I:st(r,M[q],x,y)
    for k in range(n):C[k]&={i for i in range(n) if r[i]==e[k]}
print(C);ex=[min(c) for c in C];z=bytes.fromhex(o['terminal.json']['exported']);r=[0]*n
for k in range(n):r[ex[k]]=z[k]
for q,x,y in P[::-1]:st(r,M[q],x,y,True)
cs=lambda v:','.join(map(str,v))
a='|'.join([bytes(r).hex(),cs(m[2] for m in mp),cs(m[1] for m in mp),cs(ex),','.join(f'{k}:{M[k]}' for k in ops)]);print(a)
j=ob(28,1)['inventory.json'];I=j['items'];K1,K2=0x9E3779B97F4A7C15,0xC2B2AE3D27D4EB4F;Kc=[(0xD6E8FEB86659FD93*(2*i+3)**7)&(2**64-1)|1 for i in range(5)]
key=lambda i:(i['mass']*K1+i['flux']*K2+Kc[i['class']])&(2**64-1)
tg=(j['total_mass']*K1+j['total_flux']*K2+sum(c*k for c,k in zip(j['class_counts'],Kc)))&(2**64-1)
def su(L):
    v=np.zeros(1,np.uint64)
    for i in L:v=np.concatenate([v,v+np.uint64(key(i))])
    return v
h=len(I)//2;A=su(I[:h]);B=np.uint64(tg)-su(I[h:]);_,ia,ib=np.intersect1d(A,B,return_indices=True)
R=[]
for x,y in zip(ia,ib):
    s=[I[k] for k in range(h) if int(x)>>k&1]+[I[h+k] for k in range(len(I)-h) if int(y)>>k&1]
    if sum(i['mass'] for i in s)==j['total_mass'] and sum(i['flux'] for i in s)==j['total_flux']:R.append(','.join(sorted(i['id'] for i in s)))
print(R)
if save(28,[a,R[0]]):show(29)
'''

# ==================== s29.py ====================
FILES['s29.py'] = r'''
from drv import *;import numpy as np;from collections import defaultdict
j=ob(29)['observations.json'];B=j['bins'];N=j['block_samples'];A=j['alphabet']
def bl(x):
    P=abs(np.fft.fft(np.array(x,float).reshape(-1,N),axis=1))[:,B];return P
def key(p):return frozenset(int(i) for i in np.flatnonzero(p>p.max()*.4))
P=bl(j['pilot']);cb={key(p):A[i] for i,p in enumerate(P)};print(len(cb),sorted(map(len,cb))[:5]);a=''.join(cb.get(key(p),'?') for p in bl(j['target']));print(a,sha(a)==j['answer_sha256'])
o=ob(29,1);c=o.pop('directory-card.json');V=defaultdict(set)
for n,b in o.items():
    for rev in'AB':
        if rev=='A':pt,od,ln,crc=struct.unpack('<BBHI',b[:8])
        else:crc,od,pt,ln=struct.unpack('>IBBH',b[:8])
        s=b[8:]
        if len(s)!=ln or ln%2:continue
        k=(pt^(od*29))&255;s=bytes(v^k for v in s);out=[];q=0;ok=1
        for u,v in zip(s[::2],s[1::2]):
            ct,va=(u,v) if rev=='A' else (v,u)
            if not ct:ok=0;break
            for _ in range(ct):q^=va;out.append(q)
        if ok and zlib.crc32(bytes(out))==crc:V[od,pt].add((bytes(out),crc))
print(sum(map(len,V.values())))
n=c['blocks'];from functools import lru_cache
import sys
@lru_cache(None)
def can(i,crc):
    if i==n:return crc==c['terminal_crc32']
    return any(can(i+1,z) for _,z in V.get((i%8,crc&255),()))
tot=0;S=None
def go(i,crc,acc):
    global tot,S
    if S:return
    if i==n:
        tot+=1
        d=b''.join(acc)
        if hashlib.sha256(d).hexdigest()==c['archive_sha256']:S=d
        return
    for w,z in V.get((i%8,crc&255),()):
        if can(i+1,z):go(i+1,z,acc+[w])
go(0,0,[]);print(tot,S)
if S and save(29,[a,S.decode()]):show(30)
'''

# ==================== s30.py ====================
FILES['s30.py'] = r'''
from drv import *;import numpy as np,random;from ml import solve
from scipy.spatial import cKDTree
j=ob(30)['recurrence.json'];p=j['modulus'];n=j['order'];T=j['traces'];random.seed(0)
def step(w,h):return sum(c*v for c,v in zip(w,h[::-1]))%p
while 1:
    s=random.sample(T,n);w,N=solve([t[:n][::-1] for t in s],[t[n] for t in s],p)
    if w is None or N:continue
    if sum(step(w,t[:n])==t[n] for t in T)>40:break
def ev(w,h,k):
    h=h[:];L=len(h)
    for _ in range(k):h.append(step(w,h[-n:]))
    return h[L:]
from collections import Counter
print(Counter(sum(a!=b for a,b in zip(ev(w,t[:n],len(t)-n),t[n:])) for t in T))
cs=lambda v:','.join(map(str,v));a=cs(w)+'|'+cs(ev(w,j['terminal_seed'],j['forecast_count']))
o=ob(30,1);S=o['catalog.json']['stars'];c=o['plate.json'];ID=[s[0] for s in S];Z=np.array([complex(s[1],s[2]) for s in S]);ix={s:i for i,s in enumerate(ID)}
D=np.array([complex(*d) for d in c['detected_stars']]);F=np.array([complex(*d) for d in c['fiducials']]);cand=np.array([ix[i] for i in c['possible_fiducial_ids']])
lo,hi=c['scale_bounds'];xy=lambda z:np.c_[z.real,z.imag];best=[]
for rf in(0,1):
    Y=Z.conj() if rf else Z;K=Y[cand]
    for u in range(len(K)):
        for v in range(len(K)):
            if u==v:continue
            m=(F[1]-F[0])/(K[v]-K[u])
            if not lo*.98<=abs(m)<=hi*1.02:continue
            b=F[0]-m*K[u];d=abs((m*K+b)[None]-F[2:,None])
            if d.min(1).max()>30:continue
            f=[u,v]+list(d.argmin(1))
            if len(set(f))<5:continue
            A=np.c_[K[f],np.ones(5)];m,b=np.linalg.lstsq(A,F,rcond=None)[0]
            r=abs(A@[m,b]-F).max()
            if r>6:continue
            for _ in range(8):
                t=cKDTree(xy(m*Y+b));q,i=t.query(xy(D));g=q<(6 if _<4 else 4)
                x=np.r_[Y[i[g]],K[f]];y=np.r_[D[g],F];m,b=np.linalg.lstsq(np.c_[x,np.ones(len(x))],y,rcond=None)[0]
            q,i=cKDTree(xy(m*Y+b)).query(xy(D));g=q<=4
            best.append((int(g.sum()),len(set(i[g])),round(r,2),rf,abs(m),round(float(q[g].max()),2),sorted(ID[k] for k in i[g]),sorted(ID[cand[k]] for k in f)))
best.sort(key=lambda t:-t[0]);print([b[:6] for b in best[:5]]);B=best[0];print(B[6:])
if B[0]==42:
    if save(30,[a,','.join(B[6])+'|'+','.join(B[7])]):show(31)
'''

# ==================== s31.py ====================
FILES['s31.py'] = r'''
from drv import *;import numpy as np
j=ob(31)['loom.json'];n=j['width'];M=(1<<n)-1
rl=lambda v,k:((v<<k)|(v>>(n-k)))&M if k%n else v
def F(rule,b):
    L=rl(b,1);R=rl(b,n-1);o=0   # left neighbour = index i-1
    for q in range(8):
        if rule>>q&1:o|=(L if q&4 else ~L)&(b if q&2 else ~b)&(R if q&1 else ~R)
    return o&M
sol=[]
for r in range(256):
    ks=set(range(n))
    for c in j['calibration']:
        a,b=c['initial']
        for _ in range(c['steps']):a,b=b,a^F(r,b)
        ks={k for k in ks if rl(a,(n-k)%n)==c['exported'][0] and rl(b,(n-k)%n)==c['exported'][1]}
        if not ks:break
    for k in ks:sol.append((r,k))
print(sol);r,k=sol[0];a,b=[rl(v,k) for v in j['exported_terminal']]
for _ in range(j['main_steps']):a,b=b^F(r,a),a
a1=f'{r},{(n-k)%n},{a},{b}';print(a1)
o=ob(31,1);c=o['receiver.json'];x=np.frombuffer(o['capture.i16'],'<i2').astype(float);pl=np.frombuffer(o['pilot.i16'],'<i2')
runs=np.diff(np.r_[0,np.flatnonzero(np.diff(np.sign(pl)))+1,len(pl)]);print(runs[:40]);base=int(np.bincount(runs).argmax());ex=np.flatnonzero(runs==base+1)+1;p=int(ex[0]);print(base,p,ex[:4])
nb=16+c['payload_bytes']*2*7;nc=nb*31;d=np.array([base+((i+1)%p==0) for i in range(nc)]);e=np.r_[0,np.cumsum(d)];cs=np.r_[0,np.cumsum(x)];sy=np.array([int(v) for v in c['sync']])*2-1
R=[]
for s in range(c['start_interval'][0],c['start_interval'][1]+1):
    if s+e[-1]>len(x):break
    ch=(cs[s+e[1:]]-cs[s+e[:-1]]).reshape(nb,31)
    for q,code in enumerate(c['chip_candidates']):
        b=ch@np.array(code);R.append((abs(b[:16]@sy),s,q,np.sign(b[:16]@sy),b))
R.sort(key=lambda t:-t[0]);print([t[:4] for t in R[:12]]);A=None
for _,s,q,sg,b in R[:200]:
    v=((b*sg)[16:]>0).astype(int);ncw=c['payload_bytes']*2;w=v.reshape(7,ncw).T;N=[]
    for z in w:
        z=z.copy();t=0
        for i in range(7):
            if z[i]:t^=i+1
        if t:z[t-1]^=1
        N.append(int(z[2]*8+z[4]*4+z[5]*2+z[6]))
    y=bytes(u*16+v for u,v in zip(N[::2],N[1::2]))
    if zlib.crc32(y[:-4])==int.from_bytes(y[-4:],'big'):A=y[:-4].decode();print(s,q,A);break
save(31,[a1,A])
'''

# ==================== s32.py ====================
FILES['s32.py'] = r'''
from drv import *;from ml import affine;import random,itertools
o=ob(32);c=o['captures.json'];K={q['channel']:(q['modulus'],affine([(x%q['modulus'],y) for x,y in q['test_vectors']],q['modulus'])) for q in o['channel-calibration.json']['channels']}
R=[(p,(r['captured']-b)*pow(g,-1,p)%p,r['channel']) for r in c['records'] for p,(n,g,b) in [K[r['channel']]]];random.seed(0)
while 1:
    x=0;M=1
    for p,r,_ in random.sample(R,16):x+=M*((r-x)*pow(M,-1,p)%p);M*=p
    if x<2**150:break
bad=sorted(z for p,r,z in R if x%p!=r);print(len(bad),hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==c['sha256']);a=f"{x}|"+','.join(bad)
j=ob(32,1)['partition.json'];best=None;Q=[(sum(1<<v for v in q['vertices']),q['left_count']) for q in j['quotas']]
for t in itertools.combinations(range(1,j['vertices']),10):
    m=1
    for v in t:m|=1<<v
    if any((m&q).bit_count()!=k for q,k in Q):continue
    k=(sum(w for u,v,w in j['edges'] if (m>>u^m>>v)&1),(0,)+t)
    if best is None or k<best:best=k
b=f"{best[0]}|"+','.join(map(str,best[1]));print(b)
if save(32,[a,b]):show(33)
'''

# ==================== s33.py ====================
FILES['s33.py'] = r'''
from drv import *;from vm import *;from ml import solve;import random
o=ob(33);n=20;P=o['program.json']['instructions'];ops=sorted({i[0] for i in P})
T=[(bytes.fromhex(t['before']),t['instructions'],bytes.fromhex(t['exported_after'])) for t in o['calibration.json']['compound_traces']]
M,ex=infer(T,ops,n);z=bytes.fromhex(o['program.json']['exported_terminal']);r=[0]*n
for k in range(n):r[ex[k]]=z[k]
for q,x,y in P[::-1]:st(r,M[q],x,y,True)
a=bytes(r).hex()+'|'+','.join(map(str,ex))+'|'+','.join(f'{k}:{M[k]}' for k in ops);print(a)
j=ob(33,1)['observations.json'];p=257;A=[];random.seed(0)
for c in range(6):
    while 1:
        s=random.sample(j['probes'],7);w,N=solve([x+[1] for x,_ in s],[y[c] for _,y in s],p)
        if w and not N and sum((sum(u*v for u,v in zip(w,x+[1]))-y[c])%p==0 for x,y in j['probes'])>=25:break
    A.append(w)
m=[]
for t in j['target']:m+=solve([w[:6] for w in A],[y-w[6] for y,w in zip(t,A)],p)[0]
b=''.join(map(chr,m)).rstrip('\0');print(b,sha(b)==j['answer_sha256'])
if save(33,[a,b]):show(34)
'''

# ==================== s34.py ====================
FILES['s34.py'] = r'''
from drv import *;from ml import solve;import random,itertools
j=ob(34)['observations.json'];p=j['p']
while 1:
    s=random.sample(j['probes'],2);w,N=solve([q[:2] for q in s],[q[2] for q in s],p)
    n=sum((w[0]*x+w[1]*y-z)%p==0 for x,y,z in j['probes']) if w else 0
    if n>=9:break
print(n,w);x=j['terminal']
for u in j['inputs'][::-1]:x=(x-w[1]*u)*pow(w[0],-1,p)%p
a=str(x);print(sha(a)==j['answer_sha256'])
j=ob(34,1)['observations.json'];O=[]
for r in j['rows']:
    p,S,P,A,B,q,c=r;v=[v for v in range(p) if (v*v-S*v+P)%p==0];g=[t for t in v if (A*t*t+B*t-q)%p==0 and (t**3+3*t+5-c)%p==0];O.append((p,g or v));print(p,v,g)
b=None
for ch in itertools.product(*[g for _,g in O]):
    x=0;M=1
    for (p,_),r in zip(O,ch):x+=M*((r-x)*pow(M,-1,p)%p);M*=p
    if sha(str(x))==j['answer_sha256']:b=str(x)
print(b)
if save(34,[a,b]):show(35)
'''

# ==================== s35.py ====================
FILES['s35.py'] = r'''
from drv import *;import numpy as np
j=ob(35)['observations.json'];P=np.array(j['pilot'],float).reshape(32,-1);L=P.shape[1];R=np.array(j['recording'],float).reshape(-1,L);C=R@P.T/np.linalg.norm(P,axis=1);a=''.join(j['alphabet'][i] for i in C.argmax(1));print(L,a,sha(a)==j['answer_sha256'])
j=ob(35,1)['automaton.json'];T,E,O=j['transition_cost'],j['emission_cost'],j['observations'];n=len(O);K=len(T)
B=[None]*n;V=[0 if s==j['terminal'] else 1e9 for s in range(K)]
F=[None]*(n);F[n-1]=[E[s][O[-1]]+V[s] for s in range(K)]
for i in range(n-2,-1,-1):F[i]=[E[s][O[i]]+min(T[s][t]+F[i+1][t] for t in range(K)) for s in range(K)]
s=j['start'];c=0;o='';tot=min(T[s][t]+F[0][t] for t in range(K))
for i in range(n):_,s=min((T[s][t]+F[i][t],t) for t in range(K));o+=j['states'][s]
b=f'{tot}|{o}';print(b)
Q=np.array(ob(35)['observations.json']['pilot'],float).reshape(32,97)
j0=ob(35)['observations.json'];X=np.array(j0['recording'],float).reshape(-1,97)
def chirps():
    t=np.arange(97)
    for N in(97,80):
        for div in(1,2):
            x=t/N;K=np.arange(-16,17);H=np.exp(-2j*np.pi*(14*x+K[:,None]*x**2/div))
            q=abs(Q@H.T).argmax(1);m={k:c for k,c in zip(q,j0['alphabet'])}
            yield ''.join(m.get(z,'?') for z in abs(X@H.T).argmax(1))
save(35,[next(s for s in chirps() if sha(s)==j0['answer_sha256']),b])
'''

# ==================== s36.py ====================
FILES['s36.py'] = r'''
from drv import *;import base64
o=ob(36);c=o['card.json'];A=c['canonical_alphabet'];m={}
for e in c['examples']:
    for x,y in zip(base64.b32encode(bytes.fromhex(e['raw'])).decode(),e['encoded']):
        assert m.setdefault(y,x)==x
R={r['order']:r['content'] for r in o['records.json'] if zlib.crc32(r['content'].encode())==r['crc32']};print(sorted(R),len(m))
s=''.join(m[x] for k in sorted(R) for x in R[k]);s+='='*(-len(s)%8);d=base64.b32decode(s)[:c['size']];print(hashlib.sha256(d).hexdigest()==c['archive_sha256']);a=d[256:304].decode()
j=ob(36,1)['observations.json'];w=j['weights'];n=len(w);h=n//2
def en(ix):
    L=[(0,0,0,())]
    for i in ix:L+=[(s+w[i],q+(i+1)**3,k+1,t+(i,)) for s,q,k,t in L]
    return L
B={}
for s_,q,k,t in en(range(h,n)):B.setdefault((s_,q,k),[]).append(t)
S=[t+u for s_,q,k,t in en(range(h)) for u in B.get((j['sum']-s_,j['check']-q,15-k),())];print(S)
b=next(','.join(map(str,t)) for t in S if sha(','.join(map(str,t)))==j['answer_sha256'])
if save(36,[a,b]):show(37)
'''

# ==================== s37.py ====================
FILES['s37.py'] = r'''
from drv import *;from ml import solve;import random
from collections import Counter,defaultdict
o=ob(37);c=o['calibration.json'];z=o['capture.json'];p=c['modulus'];pm=[max((sum(l['exported'][e]==l['canonical'][i] for l in c['channel_labels']),i) for i in range(6))[1] for e in range(6)];print(pm)
S=[(s['id'],s['stimulus']+[1],{pm[e]:v for e,v in enumerate(s['exported'])}) for s in c['samples']];random.seed(0);W=[];bad=set()
for k in range(6):
    best=(0,)
    for _ in range(3000):
        q=random.sample(S,7);w,N=solve([s[1] for s in q],[s[2][k] for s in q],p)
        if w is None or N:continue
        n=[s[0] for s in S if (sum(a*b for a,b in zip(w,s[1]))-s[2][k])%p];best=max(best,(36-len(n),w,n))
    W.append(best[1]);bad|=set(best[2])
print(len(bad));prev=z['initial_feedback'];m=''
for b in z['blocks']:
    C=[0]*6
    for e,v in enumerate(b):C[pm[e]]=v
    x=solve([w[:6] for w in W],[v-w[6] for v,w in zip(C,W)],p)[0];m+=''.join(z['alphabet'][(u-v)%p] for u,v in zip(x,prev));prev=C
print(m);
for t in range(len(m),0,-1):
    if zlib.crc32(m[:t].encode())==z['crc32']:break
a=m[:t]+'|'+','.join(sorted(bad));print(t,a);json.dump(a,open('a37.json','w'))

from collections import Counter,defaultdict
o=ob(37,1)['parallel-corpus.json'];E=o['examples'];TS={'ak':'past','um':'present','es':'future'}
def an(u):
    n={};v=t=None
    for w in u.split():
        if w[:2] in('za','qu') and w[-2:] in('il','or'):n[w[:2]]=w[2:]
        else:v=w[:-2];t=TS[w[-2:]]
    return n['za'],n['qu'],v,t
sc=Counter();V=defaultdict(Counter);L=defaultdict(Counter);NU=defaultdict(Counter);bt=0
for hyp in(0,1):
    L_=defaultdict(Counter);N_=defaultdict(Counter)
    for e in E:
        a,b,v,t=an(e['utterance']);g=e['gloss'];bt+=t!=g[5]
        s,ob_=(a,b) if hyp==0 else (b,a)
        L_[s][g[0]]+=1;L_[ob_][g[3]]+=1;N_[s][g[1]]+=1;N_[ob_][g[4]]+=1
        if not hyp:V[v][g[2]]+=1
    imp=sum(1 for c in N_.values() if len(c)>1);print(hyp,'inconsistent numbers',imp,len(N_))
    if imp==0:L,NU,h=L_,N_,hyp
print(bt);LX={k:Counter({a:b for a,b in c.items() if a!='?'}) for k,c in L.items()};VX={k:Counter({a:b for a,b in c.items() if a!='?'}) for k,c in V.items()}
for k,c in sorted(LX.items()):print(k,dict(c),dict(NU[k]))
print(VX)
out=[]
for q in o['queries']:
    a,b,v,t=an(q);s,ob_=(a,b) if h==0 else (b,a)
    f=lambda w:LX[w].most_common(1)[0][0] if LX.get(w) else '?'+w
    nm=lambda w:'one' if w.endswith('il') else 'many'
    out.append('-'.join([f(s),nm(s),VX[v].most_common(1)[0][0] if VX.get(v) else '?'+v,f(ob_),nm(ob_),t]))
b='|'.join(out);print(b)
if '?' not in b and save(37,[json.load(open('a37.json')),b]):show(38)
'''

# ==================== s38.py ====================
FILES['s38.py'] = r'''
from drv import *;from ml import *;from collections import Counter,defaultdict
j=ob(38)['echo-ranges.json'];H=defaultdict(Counter)
for a,b,h in j['replicates']:H[min(a,b),max(a,b)][h]+=1
D={k:c.most_common(1)[0] for k,c in H.items()};print(Counter(v[1] for v in D.values()));C={l:frozenset([l]) for l in j['leaves']};out=[]
for h in sorted({v[0] for v in D.values()}):
    P=[k for k,v in D.items() if v[0]==h];u=frozenset().union(*[C[a]|C[b] for a,b in P]);parts={C[l] for l in u};x=list(parts)
    assert len(x)==2 and len(P)==len(x[0])*len(x[1]),(h,len(x))
    for l in u:C[l]=u
    out.append(f"{h}:"+','.join(sorted(u)))
a=';'.join(out);print(len(out))
j=ob(38,1)['paired-shares.json'];p=j['modulus'];R=[(r['x'],r['unordered_pair']) for r in j['rows'] if r['unordered_pair']]
S,_,b1=rat([(x,sum(q)%p) for x,q in R],7,0,9,p);Q,_,b2=rat([(x,q[0]*q[1]%p) for x,q in R],14,0,9,p);print(_,sorted(b1)==sorted(b2),len(b1))
A,B=unmix(S,Q,p);f=lambda v:','.join(map(str,v))
if save(38,[a,'|'.join(map(f,(A,B,sorted(b1))))]):show(39)
'''

# ==================== s39.py ====================
FILES['s39.py'] = r'''
from drv import *;from ml import solve;from collections import Counter
j=ob(39)['observations.json'];p=257;n=17
ci=lambda x:[[x[(i-k)%n] for k in range(n)] for i in range(n)]
K=Counter()
for x,y in j['probes']:
    w,N=solve(ci(x),y,p)
    if w and not N:K[tuple(w)]+=1
print(K.most_common(2)[0][1],len(j['probes']));k=K.most_common(1)[0][0]
m=[]
for t in j['target']:m+=solve(ci(k),t,p)[0]
a=''.join(map(chr,m)).rstrip('\0');print(a,sha(a)==j['answer_sha256'])
o=ob(39,1);T=o['known-experiments.json']['training'];c=o['capture.json'];par=lambda v:bin(v).count('1')&1;res=[]
for ch in range(3):
    best=[]
    for m in range(1,32):
        e=t=0
        for q in T:
            h=0
            for i,b in enumerate(q['input']):x=h<<1|int(b);h=x&15;e+=par(x&m)!=int(q['output'][3*i+ch]);t+=1
        best.append((min(e,t-e),m,int(e>t-e)))
    best.sort();print(best[:2],t);res.append(best[0])
M=[r[1] for r in res];P=[r[2] for r in res];E=[int(z) for z in c['encoded']];V={0:0};bk=[]
O={x:[par(x&m)^q for m,q in zip(M,P)] for x in range(32)}
for i in range(0,len(E),3):
    N={};B={}
    for h,v in V.items():
        for b in(0,1):
            x=h<<1|b;d=v+sum(u!=w for u,w in zip(O[x],E[i:i+3]));s=x&15
            if s not in N or d<N[s]:N[s]=d;B[s]=(h,b)
    V=N;bk.append(B)
s=0;bits=[]
for B in bk[::-1]:s,b=B[s];bits.append(b)
bits=bits[::-1][:-4];d=bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,len(bits),8));print(V[0],len(d),zlib.crc32(d[:-4])==int.from_bytes(d[-4:],'big'),d)
b=d[:-4].decode()+'|'+','.join(map(str,M))+'|'+''.join(map(str,P))
if save(39,[a,b]):show(40)
'''

# ==================== s40.py ====================
FILES['s40.py'] = r'''
from drv import *;from gf2 import *
j=ob(40)['observations.json'];S={};R=j['records']
for sg in(1,-1):
    S={};ok=True
    for st,r,v in R:
        n=len(v)
        for i in range(n):
            # exported = rotleft(frag,r): v[i]=frag[(i+r)%n]
            k=(st+(i+sg*r)%n)%101;ok&=S.setdefault(k,v[i])==v[i]
    if ok:break
print(ok,len(S));a=','.join(str(S[i]) for i in j['indices']);print(sha(a)==j['answer_sha256'])
j=ob(40,1)['binary-calibration.json'];n=j['width'];X=[x|1<<n for x,_ in j['traces']];W=[isd(X,[y>>b&1 for _,y in j['traces']],n+1,9) for b in range(n)];print([w[0] for w in W])
b=','.join('%05x'%inv_solve([w&((1<<n)-1) for _,w in W],[(y>>i&1)^(w>>n) for i,(_,w) in enumerate(W)],n) for y in j['capture'])
if save(40,[a,b]):show(41)
'''

# ==================== s41.py ====================
FILES['s41.py'] = r'''
from drv import *;import numpy as np,itertools
o=ob(41);c=o['plate-card.json']
def bmp(b):
    off,=struct.unpack('<I',b[10:14]);w,h=struct.unpack('<ii',b[18:26]);s=(w*3+3)//4*4;a=np.frombuffer(b[off:off+s*abs(h)],np.uint8).reshape(abs(h),s)[:,:w*3].reshape(abs(h),w,3);return a if h<0 else a[::-1]
fr={}
for i in range(4):
    E,R=bmp(o[f'plate-{i}-exposed.bmp']),bmp(o[f'plate-{i}-reference.bmp']);H,W,_=R.shape
    P=[[(int(x),int(y)) for y,x in np.argwhere((R==np.array(f)).all(2))] for f in c['fiducial_bgr']];print(i,W,H,list(map(len,P)))
    for p,q,r in itertools.product(*P):
        a=(q[0]-p[0],q[1]-p[1]);b=(r[0]-p[0],r[1]-p[1])
        if a[0]*b[0]+a[1]*b[1] or a[0]**2+a[1]**2!=b[0]**2+b[1]**2 or a[0]*a[1]:continue
        cor=[(p[0]+x*a[0]+y*b[0],p[1]+x*a[1]+y*b[1]) for x in(0,15) for y in(0,15)]
        if not all(0<=u<W and 0<=v<H for u,v in cor):continue
        for k in range(3):
            bits=''
            for y in range(1,16):
                for x in range(1,16):
                    u,v=p[0]+x*a[0]+y*b[0],p[1]+x*a[1]+y*b[1];ch=(x+2*y+k)%3;bits+=str((E[v,u,ch]^R[v,u,ch])&1)
            d=bytes(int(bits[z:z+8],2) for z in range(0,208,8))
            if zlib.crc32(d[:22])==int.from_bytes(d[22:],'big'):fr.setdefault(d[0],set()).add(d[2:22]);print(i,d[:22])
a=next(m for t in itertools.product(*[fr[k] for k in range(3)]) if zlib.crc32(m:=b''.join(t))==c['combined_crc32']).decode();print(a)
o=ob(41,1);j=o['compound-lexicon.json'];L=o['long-inscription.json'];D={s:None for s in j['symbols']};ch=True
while ch:
    ch=False
    for e in j['examples']:
        g,t=e['gloss'],e['encoded'];S=[set(),set(),set()]
        for x in(2,3,4):
            for y in(2,3,4):
                z=len(t)-x-y
                if z not in(2,3,4):continue
                w=(t[:x],t[x:x+y],t[x+y:])
                if all(D[s] is None or v in D[s] for s,v in zip(g,w)) and all((g[u]==g[v])==(w[u]==w[v]) for u,v in((0,1),(0,2),(1,2))):
                    for q,v in zip(S,w):q.add(v)
        for s,q in zip(g,S):
            n=q if D[s] is None else D[s]&q
            if n!=D[s]:D[s]=n;ch=True
print({s:v for s,v in D.items() if len(v)!=1});R={next(iter(v)):s for s,v in D.items()};t=L['encoded'];m='';i=0
while i<len(t):
    for l in(2,3,4):
        if t[i:i+l] in R:m+=R[t[i:i+l]];i+=l;break
    else:print('stuck');break
print(len(m),zlib.crc32(m.encode())==L['crc32'])
if save(41,[a,m+'|'+','.join(next(iter(D[s])) for s in j['symbols'])]):show(42)
'''

# ==================== s42.py ====================
FILES['s42.py'] = r'''
from drv import *;from collections import Counter,defaultdict;from rapidfuzz.distance import Levenshtein as Lv
import sys;sys.setrecursionlimit(10000)
o=ob(42);j=o['short-reads.json'];K=j['k'];N=j['length'];tr=str.maketrans('ACGT','TGCA');rc=lambda s:s[::-1].translate(tr);cn=lambda s:min(s,rc(s))
C=Counter(cn(r) for r in j['reads']);M={k:int(v/j['nominal_depth']+.5) for k,v in C.items()};M={k:v for k,v in M.items() if v};print(sum(M.values()),N,Counter(M.values()))
Br=[(b['left'],b['right'],b['start_distance']) for b in o['paired-reads.json']['bridges']]
A=j['anchor'];sols=set();U=Counter();U[cn(A)]=1;S=[A];cnt=0
def okb(s):
    d=s+s[:K+200]
    for l,r,q in Br:
        f=False
        for a,b in((l,r),(rc(r),rc(l))):
            i=d.find(a)
            while i!=-1 and i<N:
                if (s*2)[(i+q)%N:(i+q)%N+K]==b:f=True
                i=d.find(a,i+1)
        if not f:return False
    return True
# iterative dfs over kmers
stack=[(1,b) for b in'ACGT'];seq=list(A);tot=0
def ext(seq):
    r=[]
    p=''.join(seq[-(K-1):])
    for b in'ACGT':
        k=cn(p+b)
        if U[k]<M.get(k,0):r.append((b,k))
    return r
st=[(ext(seq),None)]
while st:
    opts,_=st[-1]
    if not opts:
        st.pop()
        if _:U[_]-=1;seq.pop()
        continue
    b,k=opts.pop();seq.append(b);U[k]+=1
    if len(seq)==N+K-1:  # N kmers
        tot+=1;s=''.join(seq)
        if s[N:]==A[:K-1] and all(U[z]==v for z,v in M.items()) and okb(s[:N]):sols.add(s[:N])
        U[k]-=1;seq.pop()
        if tot>300000:break
    else:st.append((ext(seq),k))
print(tot,len(sols));a=min(sols) if sols else None
j=ob(42,1)['inscriptions.json'];AL=j['alphabet'];Ln=j['original_length'];out={}
for r in j['records']:
    cp=r['copies'];cost=lambda s:sum(Lv.distance(s,c) for c in cp);found=None
    for s0 in sorted(cp,key=cost):
        s=s0;c=cost(s);seen=set()
        for _ in range(12):
            nb={s[:i]+x+s[i+1:] for i in range(len(s)) for x in AL}|{s[:i]+x+s[i:] for i in range(len(s)+1) for x in AL}|{s[:i]+s[i+1:] for i in range(len(s))}
            for t in nb:
                if len(t)==Ln and zlib.crc32(t.encode())==r['crc32'] and all(Lv.distance(t,z)<=2 for z in cp):found=t
            if found:break
            t=min(nb-seen,key=cost);seen.add(s);s=t
        if found:break
    out[r['index']]=found
print(out)
if a and all(out.values()) and save(42,[a,''.join(out[i] for i in sorted(out))]):show(43)
'''

# ==================== s43.py ====================
FILES['s43.py'] = r'''
from drv import *;import numpy as np;from collections import Counter,defaultdict
j=ob(43)['observations.json'];N=j['block_samples'];z=np.exp(-2j*np.pi*j['bin']*np.arange(N)/N)
def inc(x):
    p=np.angle(np.array(x,float).reshape(-1,N)@z);return [int(v)%4 for v in np.rint((p[1:]-p[:-1])/(np.pi/2))]
P=inc(j['pilot']);m={}
for d,c in zip(P,j['pilot_text'][1:]):m.setdefault(d,Counter())[c]+=1
print(m);q=[int(m[d].most_common(1)[0][0]) for d in inc(j['target'])];a=bytes(q[i]*64+q[i+1]*16+q[i+2]*4+q[i+3] for i in range(0,len(q),4)).decode('latin1');print(a,sha(a)==j['answer_sha256'])
j=ob(43,1)['clock-register.json'];G=defaultdict(list)
for r in j['calibration']:G[r['device']].append((r['reference'],r['raw']))
F={}
for d,v in G.items():
    c=[]
    for g in j['gain_options']:
        for p in range(j['step_period_bounds'][0],j['step_period_bounds'][1]+1):
            b,n=Counter(y-g*t-t//p for t,y in v).most_common(1)[0];c.append((n,g,b,p))
    c.sort();print(d,len(v),c[-2:]);F[d]=c[-1][1:]
E=[]
for e in j['events']:
    g,b,p=F[e['device']];t0=int((e['raw']-b)/(g+1/p));t=[t for t in range(t0-5,t0+6) if g*t+b+t//p==e['raw']];assert len(t)==1;E.append((t[0],e['id']))
assert len({t for t,_ in E})==len(E)
b=','.join(i for _,i in sorted(E))+'|'+';'.join('%s:%d,%d,%d'%(d,*F[d]) for d in sorted(F))
if save(43,[a,b]):show(44)
'''

# ==================== s44.py ====================
FILES['s44.py'] = r'''
from drv import *;from ml import solve;import random
j=ob(44)['observations.json'];T={(s,o):(i,n) for s,i,o,n in j['probes']};s=0;a=''
for y in j['target']:i,s=T[s,y];a+=str(i)
print(len(T),sha(a)==j['answer_sha256'])
j=ob(44,1)['observations.json'];x=[0]*5;M=1;random.seed(0)
for t in j['tables']:
    p,R=t['p'],t['rows']
    while 1:
        q=random.sample(R,5);w,N=solve([r[:5] for r in q],[r[5] for r in q],p)
        if w and not N and sum((sum(u*v for u,v in zip(w,r))-r[5])%p==0 for r in R)>=15:break
    x=[v+M*((u-v)*pow(M,-1,p)%p) for v,u in zip(x,w)];M*=p
b=','.join(map(str,x));print(b,sha(b)==j['answer_sha256'])
if save(44,[a,b]):show(45)
'''

# ==================== s45.py ====================
FILES['s45.py'] = r'''
from drv import *;import numpy as np;from collections import Counter
j=ob(45)['network.json'];n=25;ex=[max(range(n),key=lambda i:sum(c[i]==e[o] for c,e in j['label_calibration'])) for o in range(n)];print(sorted(ex)==list(range(n)))
X=np.array([p['probe'] for p in j['probe_tests']],float);Y=np.array([p['measured'] for p in j['probe_tests']],float);g=np.random.default_rng(0);A=np.zeros((n,n),int)
for o in range(n):
    while 1:
        q=g.choice(len(X),n,False)
        try:w=np.rint(np.linalg.solve(X[q],Y[q,o]))
        except:continue
        if ((w==0)|(w==1)).all() and (X@w!=Y[:,o]).sum()<=6:break
    A[ex[o]]=w
print((A==A.T).all(),A.trace());V=j['nodes'];a=','.join(f'{V[i]}>{V[k]}' for i in range(n) for k in range(i+1,n) if A[i,k])+'|'+','.join(map(str,ex))
o_=ob(45,1);t=o_['codebook-calibration.json'];c=o_['capture.json']
def enc(v):
    w=[0]*7;w[2],w[4],w[5],w[6]=v>>3&1,v>>2&1,v>>1&1,v&1;w[0]=w[2]^w[4]^w[6];w[1]=w[2]^w[5]^w[6];w[3]=w[4]^w[5]^w[6];return w
mp=[max((*Counter(enc(v)[i]^b[k] for v,b in t['training']).most_common(1)[0][::-1],i) for i in range(7)) for k in range(7)];print(mp)
tg={p['tag']:p['actual_plane'] for p in t['plane_tags']};W=c['word_count'];Pn={tg[g_]:c['bits'][i*W:(i+1)*W] for i,g_ in enumerate(c['planes'])};N=[]
for i in range(W):
    w=[0]*7
    for k,(cnt,q,z) in enumerate(mp):w[z]=int(Pn[k][i])^q
    s=0
    for z in range(7):
        if w[z]:s^=z+1
    if s:w[s-1]^=1
    N.append(w[2]*8+w[4]*4+w[5]*2+w[6])
d=bytes(u*16+v for u,v in zip(N[::2],N[1::2]));print(zlib.crc32(d[:-4])==int.from_bytes(d[-4:],'big'))
b=d[:-4].decode()+'|'+','.join(str(m[2]) for m in mp)+'|'+''.join(str(m[1]) for m in mp)
if save(45,[a,b]):show(46)
'''

# ==================== s46.py ====================
FILES['s46.py'] = r'''
from drv import *;from ml import *;import numpy as np,itertools
from collections import defaultdict
o=ob(46);c=o['calibration.json'];A=o['instrument-a.json'];B=o['instrument-b.json'];Q=c['quantum']
pm=[max(range(8),key=lambda i:sum(f['canonical'][i]==f['sensor_b'][k] for f in c['feature_pairs'])) for k in range(8)];print(pm)
G=sorted(((sum((g*l['level']+b)//Q*Q==l['reading'] for l in c['gain_calibration']),g,b) for g in c['gain_options'] for b in range(c['bias_bounds'][0],c['bias_bounds'][1]+1)),reverse=True);print(G[:4]);gg=[x for x in G if x[0]==G[0][0]]
X=np.array([[1]+r['features'] for r in A['rows']],float);y=np.array([r['reading'] for r in A['rows']],float);r_=np.random.default_rng(0);S={}
for _ in range(120000):
    q=r_.choice(len(X),9,False)
    try:w=np.linalg.solve(X[q],y[q])
    except:continue
    z=np.rint(w)
    if abs(z-w).max()<1e-6 and abs(z).max()<=27:S[tuple(int(v) for v in z)]=S.get(tuple(int(v) for v in z),0)+1
Z=[]
for r in B['rows']:
    f=[0]*8
    for k,v in enumerate(r['features']):f[pm[k]]=v
    Z.append([1]+f)
sol=[]
for w,cn in sorted(S.items(),key=lambda t:-t[1])[:50]:
    ba=[r['id'] for r,m in zip(A['rows'],X@w) if m!=r['reading']]
    if len(ba)>30:continue
    for _,g,b in gg:
        bb=[r['id'] for r,f in zip(B['rows'],Z) if (g*sum(u*v for u,v in zip(w,f))+b)//Q*Q!=r['reading']];print(w,cn,len(ba),g,b,len(bb))
        if len(ba)==A['bad_count'] and len(bb)==B['bad_count']:sol.append('|'.join(','.join(map(str,v)) for v in(w,pm,(g,b),sorted(ba+bb))))
print(len(sol));a=sol[0]
o=ob(46,1);p=257;gr=defaultdict(list)
for n,d in o.items():
    if n.endswith('.bin'):gr[d[:10]].append((n[7:-4],d[10],struct.unpack('>20H',d[11:51])))
CH={};bad=[]
for t,s in gr.items():
    for q in itertools.combinations(range(len(s)),8):
        w,_=solve([[pow(s[i][1],e,p) for e in range(8)] for i in q],[s[i][2][0] for i in q],p)
        nb=[i for i in range(len(s)) if ev(w,s[i][1],p)!=s[i][2][0]]
        if len(nb)<=2:break
    good=[i for i in range(len(s)) if i not in nb][:8];C=[solve([[pow(s[i][1],e,p) for e in range(8)] for i in good],[s[i][2][k] for i in good],p)[0] for k in range(20)]
    f=bytes(C[k][r] for r in range(8) for k in range(20));L=f[1];assert zlib.crc32(f[:2+L])==int.from_bytes(f[2+L:6+L],'big');CH[f[0]]=f[2:2+L].decode();bad+=[s[i][0] for i in nb];print(len(s),len(nb),f[0],L)
b=''.join(CH[k] for k in sorted(CH))+'|'+','.join(sorted(bad))
if save(46,[a,b]):show(47)
'''

# ==================== s47.py ====================
FILES['s47.py'] = r'''
from drv import *;import itertools
from collections import Counter
j=ob(47)['clouds.json'];out=[]
for s in sorted(j['scans'],key=lambda s:s['id']):
    R=[]
    for P in itertools.permutations(range(3)):
        for S in itertools.product((1,-1),repeat=3):
            C=Counter(tuple(g[a]-S[a]*q[P[a]] for a in range(3)) for g in j['global'] for q in s['points']);t,n=C.most_common(1)[0];R.append((n,P,S,t))
    R.sort(reverse=True);print(R[:2]);n,P,S,t=R[0];out.append(s['id']+':'+','.join(map(str,P+S+t)))
a=';'.join(out)
j=ob(47,1)['experiments.json'];F={'ADD':lambda a,b:a+b&255,'SUB':lambda a,b:a-b&255,'MUL':lambda a,b:a*b&255,'XOR':lambda a,b:a^b,'ROL':lambda a,b:(a<<b%8|a>>(8-b%8))&255,'MIX':lambda a,b:3*a+5*b&255}
def evl(e,M):
    s=[]
    for t in e:
        if isinstance(t,int):s.append(t)
        else:b=s.pop();a_=s.pop();s.append(F[M[t]](a_,b))
    return s[0]
best=[]
for pm in itertools.permutations(F):
    M=dict(zip(j['operators'],pm));best.append((sum(evl(c['expression'],M)==c['result'] for c in j['calibration']),pm))
best.sort(reverse=True);print(best[:2],len(j['calibration']));M=dict(zip(j['operators'],best[0][1]));m=bytes(evl(e,M) for e in j['program']);print(m,zlib.crc32(m)==j['crc32'])
if save(47,[a,m.decode()+'|'+','.join(f'{k}:{M[k]}' for k in sorted(M))]):show(48)
'''

# ==================== s48.py ====================
FILES['s48.py'] = r'''
from drv import *;from lib import *
if save(48,[drift(ob(48)['clock-register.json']),cages(ob(48,1)['cages.json'])]):show(49)
'''

# ==================== s49.py ====================
FILES['s49.py'] = r'''
from drv import *;from lib import *
if save(49,[lane8(ob(49)['observations.json']),parvol(ob(49,1)['observations.json'])]):show(50)
'''

# ==================== s50.py ====================
FILES['s50.py'] = r'''
from drv import *;from lib import *
if save(50,[echo(ob(50)),recur(ob(50,1)['recurrence.json'])]):show(51)
'''

# ==================== s51.py ====================
FILES['s51.py'] = r'''
from drv import *;from lib import *
if save(51,[morgue(ob(51)),congr(ob(51,1)['observations.json'])]):show(52)
'''

# ==================== s52.py ====================
FILES['s52.py'] = r'''
from drv import *;from ml import solve;import random,itertools
j=ob(52)['observations.json'];O=[]
for r in j['rows']:
    p,S,P,A,B,q,c=r;v=[v for v in range(p) if (v*v-S*v+P)%p==0];g=[t for t in v if (A*t*t+B*t-q)%p==0 and (t**3+3*t+5-c)%p==0];O.append((p,g or v));print(p,v,g)
b=None
for ch in itertools.product(*[g for _,g in O]):
    x=0;M=1
    for (p,_),r in zip(O,ch):x+=M*((r-x)*pow(M,-1,p)%p);M*=p
    if sha(str(x))==j['answer_sha256']:b=str(x)
print(b)
q=b;j=ob(52,1)['parity-card.json'];K={int(a):b for a,b in j['known'].items()};U=[i for i in range(169) if i not in K]
M=[[1 if u in set(q_['cells']) else 0 for u in U] for q_ in j['parities']];r=[(q_['parity']+sum(K.get(c,0) for c in q_['cells']))%2 for q_ in j['parities']]
s,nl=solve(M,r,2);K.update(zip(U,s));a=''.join(str(K[i]) for i in range(169));print(len(nl),zlib.crc32(a.encode())==j['checksum'])
if save(52,[q,a]):show(53)
'''

# ==================== s53.py ====================
FILES['s53.py'] = r'''
from drv import *;from collections import Counter;import itertools,numpy as np
o=ob(53);fx=o['assembler-fixtures.json'];tr=o['compound-traces.json'];prog=o['program.bin'];n=16
F=[(f['logical'],bytes.fromhex(f['packed'])) for f in fx['fixtures']];mp=[max((*Counter(l[i]^p[s] for l,p in F).most_common(1)[0][::-1],i) for i in range(3)) for s in range(3)];print(mp)
def unpack(b):
    r=[]
    for i in range(0,len(b),3):
        t=[0]*3
        for s in range(3):t[mp[s][2]]=b[i+s]^mp[s][1]
        r.append(t)
    return r
T=[(bytes.fromhex(t['before']),unpack(bytes.fromhex(t['packed_stream'])),bytes.fromhex(t['exported_after'])) for t in tr['traces']];P=unpack(prog)
ops=sorted({i[0] for i in P}|{i[0] for t in T for i in t[1]});print(ops,{i[1] for i in P},len({i[2] for i in P}))
NM=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX']
def st(r,n_,a,b,inv=False):
    if n_=='XOR':r[a]^=b
    elif n_=='ADD':r[a]=(r[a]+(-b if inv else b))&255
    elif n_=='ROL':
        s=(-b if inv else b)%8;r[a]=(r[a]<<s|r[a]>>(8-s))&255
    elif n_=='SWAP':r[a],r[b]=r[b],r[a]
    elif n_=='MIX':r[a]=(r[a]+(-r[b] if inv else r[b]))&255
    elif n_=='MUL':r[a]=r[a]*(pow(b|1,-1,256) if inv else b|1)&255
    else:r[a]^=r[b]
S=[]
for pm in itertools.permutations(NM):
    M=dict(zip(ops,pm))
    for b,I,e in T:
        r=list(b)
        try:
            for q,x,y in I:st(r,M[q],x,y)
        except IndexError:break
        if sorted(r)!=sorted(e):break
    else:S.append(M)
print(S);M=S[0];C=[set(range(n)) for _ in range(n)]
for b,I,e in T:
    r=list(b)
    for q,x,y in I:st(r,M[q],x,y)
    for k in range(n):C[k]&={i for i in range(n) if r[i]==e[k]}
print(C);ex=[min(c) for c in C];z=bytes.fromhex(o['terminal.json']['exported']);r=[0]*n
for k in range(n):r[ex[k]]=z[k]
for q,x,y in P[::-1]:st(r,M[q],x,y,True)
cs=lambda v:','.join(map(str,v))
a='|'.join([bytes(r).hex(),cs(m[2] for m in mp),cs(m[1] for m in mp),cs(ex),','.join(f'{k}:{M[k]}' for k in ops)]);print(a)
AA=a
j=ob(53,1)['loom.json'];n=j['width'];M=(1<<n)-1
rl=lambda v,k:((v<<k)|(v>>(n-k)))&M if k%n else v
def F(rule,b):
    L=rl(b,1);R=rl(b,n-1);o=0   # left neighbour = index i-1
    for q in range(8):
        if rule>>q&1:o|=(L if q&4 else ~L)&(b if q&2 else ~b)&(R if q&1 else ~R)
    return o&M
sol=[]
for r in range(256):
    ks=set(range(n))
    for c in j['calibration']:
        a,b=c['initial']
        for _ in range(c['steps']):a,b=b,a^F(r,b)
        ks={k for k in ks if rl(a,(n-k)%n)==c['exported'][0] and rl(b,(n-k)%n)==c['exported'][1]}
        if not ks:break
    for k in ks:sol.append((r,k))
print(sol);r,k=sol[0];a,b=[rl(v,k) for v in j['exported_terminal']]
for _ in range(j['main_steps']):a,b=b^F(r,a),a
a1=f'{r},{(n-k)%n},{a},{b}';print(a1)
save(53,[AA,a1])
'''

# ==================== s54.py ====================
FILES['s54.py'] = r'''
from drv import *
j=ob(54)['observations.json'];pt=next(f'{x},{y}' for x in range(1,12) for y in range(1,12) if sha(f'{x},{y}')==j['answer_sha256']);print(pt)
j=ob(54,1)['alignment.json'];A,B=j['first'],j['second'];S,D,I=j['substitution'],j['deletion'],j['insertion'];n,m=len(A),len(B)
F=[[1e9]*(m+2) for _ in range(n+2)];F[n][m]=0
opt=lambda i,k:[x for x in((D[A[i]]+F[i+1][k],'D',1,0) if i<n else 0,(I[B[k]]+F[i][k+1],'I',0,1) if k<m else 0,(S[A[i]][B[k]]+F[i+1][k+1],'M',1,1) if i<n and k<m else 0) if x]
for i in range(n,-1,-1):
    for k in range(m,-1,-1):
        if (i,k)!=(n,m):F[i][k]=min(opt(i,k))[0]
i=k=0;s=''
while (i,k)!=(n,m):_,c,a,b=min(opt(i,k));s+=c;i+=a;k+=b
a=f"{F[0][0]}|{s}";print(a)
save(54,[pt,a])
'''

def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    wav = os.path.abspath(sys.argv[1])
    work = tempfile.mkdtemp(prefix='dead_air_')
    for name, src in FILES.items():
        with open(os.path.join(work, name), 'w') as f:
            f.write(src.lstrip('\n'))
    subprocess.run(['g++', '-w', '-O3', 'qap.cpp', '-o', 'qap'], cwd=work, check=True)
    env = dict(os.environ, PYTHONPATH=work)
    for k in range(55):
        log_path = os.path.join(work, f'stage{k}.log')
        args = [sys.executable, f's{k}.py'] + ([wav] if k == 0 else [])
        with open(log_path, 'w') as log:
            subprocess.run(args, cwd=work, env=env, stdout=log, stderr=log,
                           timeout=900)
        done = os.path.join(work, 'key.txt' if k == 0 else 'ans.json')
        if not os.path.exists(done) or (k and str(k) not in json.load(open(done))):
            sys.exit(f'stage {k} failed, see {log_path}')
        print(f'stage {k:2d} ok', flush=True)
    subprocess.run([sys.executable, '-c',
                    'from drv import recs; print(recs(55).decode())'],
                   cwd=work, env=env, check=True)
    if os.environ.get('KEEP'):
        print('work dir:', work)
    else:
        shutil.rmtree(work)


if __name__ == '__main__':
    main()
