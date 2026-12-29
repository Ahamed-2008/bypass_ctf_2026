#!/usr/bin/env python3
"""Last Light Dispatch (BYPASS CTF) solver.

    pip install numpy sympy ortools
    python3 last_light_dispatch.py Last_Light_Dispatch.pcap
"""
import contextlib, io, time
from pathlib import Path
import base64, hashlib, itertools, json, math, random, struct, sys, zlib
from collections import Counter, defaultdict
from fractions import Fraction as Fr
from functools import lru_cache
import heapq
import numpy as np
from ortools.sat.python import cp_model
from sympy import primerange
from sympy.ntheory.modular import crt

sys.setrecursionlimit(10000)



# --- shared math helpers ---
def obs(record):
    return {x['name']: x.get('json', x) for x in record['observations']}

def solvemod(M,b,p):
    n=len(M);A=[r[:]+[v] for r,v in zip(M,b)]
    for c in range(n):
        q=next((r for r in range(c,n) if A[r][c]%p),None)
        if q is None:return None
        A[c],A[q]=A[q],A[c];i=pow(A[c][c],-1,p);A[c]=[x*i%p for x in A[c]]
        for r in range(n):
            if r!=c and A[r][c]:
                f=A[r][c];A[r]=[(x-f*y)%p for x,y in zip(A[r],A[c])]
    return [r[-1] for r in A]
def sha(s):return hashlib.sha256(s if isinstance(s,bytes) else s.encode()).hexdigest()
def polyval(c,x,p):
    r=0
    for v in reversed(c):r=(r*x+v)%p
    return r
def bw(pts,k,e,p):
    "k coefficients, e errors"
    import random
    for ee in range(e,-1,-1):
        n=k+2*ee;s=pts[:n]
        M=[[pow(x,i,p) for i in range(k+ee)]+[-y*pow(x,i,p)%p for i in range(ee)] for x,y in s];b=[y*pow(x,ee,p)%p for x,y in s]
        z=solvemod(M,b,p)
        if z is None:continue
        Q=z[:k+ee];E=z[k+ee:]+[1]
        # divide
        q=[0]*(len(Q)-len(E)+1);r=Q[:]
        for i in range(len(q)-1,-1,-1):
            q[i]=r[i+ee]%p
            for j in range(ee+1):r[i+j]=(r[i+j]-q[i]*E[j])%p
        bad=[x for x,y in pts if polyval(q,x,p)!=y]
        if not any(r) and len(bad)<=e:return q,bad
def polyo(W,H,holes,pieces,anchors,mx=2):
    "exact cover; pieces id->cells (x,y); returns solutions"
    holes={tuple(h) for h in holes};cells=[(x,y) for y in range(H) for x in range(W) if (x,y) not in holes];cs=set(cells);opt={}
    for k,c in pieces.items():
        S=set()
        for f in(0,1):
            for r in range(4):
                d=[(x,-y) if f else (x,y) for x,y in c]
                for _ in range(r):d=[(-y,x) for x,y in d]
                for X,Y in cells:
                    for ox,oy in d:
                        z=frozenset((x-ox+X,y-oy+Y) for x,y in d)
                        if z<=cs and (not anchors or k not in anchors or tuple(anchors[k]) in z):S.add(z)
        opt[k]=S
    sol=[]
    def go(o,pl):
        if len(sol)>=mx:return
        if not o:
            if sum(map(len,pl.values()))==len(cs):sol.append(dict(pl))
            return
        k=min(o,key=lambda k:len(o[k]))
        # cell constraint
        cov=set().union(*pl.values()) if pl else set()
        cnt={}
        for i,S in o.items():
            for z in S:
                for c in z:cnt.setdefault(c,[]).append((i,z))
        for c in cs-cov:
            if c not in cnt:return
        c=min(cs-cov,key=lambda c:len(cnt[c]))
        ch=[(k,z) for z in o[k]] if len(o[k])<=len(cnt[c]) else cnt[c]
        for i,z in ch:
            go({j:{y for y in S if not y&z} for j,S in o.items() if j!=i},{**pl,i:z})
    go(opt,{});return sol
def polysqrt(A,p):
    from sympy.ntheory import sqrt_mod
    while A and A[-1]%p==0:A=A[:-1]
    n=(len(A)-1)//2;r=[0]*(n+1);r[n]=int(sqrt_mod(A[-1],p));i2=pow(2*r[n],-1,p)
    for k in range(n-1,-1,-1):
        s=sum(r[i]*r[n+k-i] for i in range(k+1,n))%p
        r[k]=(A[n+k]-s)*i2%p
    return r
def polymul(a,b,p):
    r=[0]*(len(a)+len(b)-1)
    for i,x in enumerate(a):
        for j,y in enumerate(b):r[i+j]=(r[i+j]+x*y)%p
    return r
def bus(pairs):
    "canonical->exported label pairs; returns perm with exported[j]=canonical[perm[j]]"
    from collections import Counter
    n=len(pairs[0][0]);z=[Counter(i for c,e in pairs for i in range(n) if c[i]==e[j]) for j in range(n)]
    print('bus votes',[c.most_common(2) for c in z]);return [c.most_common(1)[0][0] for c in z]
def fitlin(X,Y,p,nbad,affine=True):
    "Y[i]=A X[i] + b, whole rows bad; returns A(rows),b,badidx"
    import random
    X=[list(x)+([1] if affine else []) for x in X];n=len(X[0]);m=len(Y[0]);it=0
    while 1:
        s=random.sample(range(len(X)),n);c=solvemod([X[i] for i in s],[Y[i][0] for i in s],p)
        if not c:continue
        if sum(sum(u*v for u,v in zip(c,X[i]))%p==Y[i][0] for i in range(len(X)))<len(X)-nbad:continue
        C=[solvemod([X[i] for i in s],[Y[i][k] for i in s],p) for k in range(m)]
        bad=[i for i in range(len(X)) if any(sum(u*v for u,v in zip(C[k],X[i]))%p!=Y[i][k] for k in range(m))]
        if len(bad)<=nbad:
            print('bad',len(bad));return ([c[:-1] for c in C],[c[-1] for c in C],bad) if affine else (C,[0]*m,bad)
def twin(rows,deg,nbad,p):
    S,b1=bw([(x,sum(u)%p) for x,u in rows],deg+1,nbad,p);M,b2=bw([(x,u[0]*u[1]%p) for x,u in rows],2*deg+1,nbad,p);print(sorted(b1)==sorted(b2),len(b1))
    D=polysqrt([(x-4*y)%p for x,y in zip(polymul(S,S,p),M)],p);h=pow(2,-1,p)
    P=[(s+d)*h%p for s,d in zip(S,D)];Q=[(s-d)*h%p for s,d in zip(S,D)];assert polymul(P,Q,p)==M
    return sorted([P,Q])+[sorted(b1)]
J=lambda v:','.join(map(str,v))
def gf2solve(rows,n):
    "rows: int with n var bits, bit n = rhs; returns mask or None"
    piv={}
    for r in rows:
        for k,v in piv.items():
            if r>>k&1:r^=v
        lo=r&((1<<n)-1)
        if not lo:
            if r:return None
            continue
        k=lo.bit_length()-1
        for t in piv:
            if piv[t]>>k&1:piv[t]^=r
        piv[k]=r
    if len(piv)<n:return None
    return sum((v>>n)<<k for k,v in piv.items())
def gf2fit(F,y,n,maxbad):
    import random
    N=len(F)
    while 1:
        c=gf2solve([F[i]|y[i]<<n for i in random.sample(range(N),n+3)],n)
        if c is None:continue
        bad=[i for i in range(N) if (bin(F[i]&c).count('1')&1)!=y[i]]
        if len(bad)<=maxbad:return c,bad


OPS='XOR ADD ROL SWAP MIX MUL XORMIX'.split();REG=('SWAP','MIX','XORMIX')
def step(r,op,x,b):
    if op=='XOR':r[x]^=b
    elif op=='ADD':r[x]=(r[x]+b)&255
    elif op=='ROL':b&=7;r[x]=(r[x]<<b|r[x]>>(8-b))&255
    elif op=='SWAP':r[x],r[b]=r[b],r[x]
    elif op=='MIX':r[x]=(r[x]+r[b])&255
    elif op=='MUL':r[x]=r[x]*(b|1)&255
    else:r[x]^=r[b]
def undo(r,op,x,b):
    if op=='ADD':r[x]=(r[x]-b)&255
    elif op=='ROL':step(r,op,x,-b%8)
    elif op=='MIX':r[x]=(r[x]-r[b])&255
    elif op=='MUL':r[x]=r[x]*pow(b|1,-1,256)&255
    else:step(r,op,x,b)
def infer(traces,nums,n):
    "traces: (before bytes, [(op,a,b)], after bytes)"
    out=[]
    for p in itertools.permutations(OPS):
        M=dict(zip(nums,p));c=[set(range(n)) for _ in range(n)];ok=True
        for b,ins,e in traces:
            r=list(b)
            for o,x,y in ins:
                if M[o] in REG and (y>=n or x==y):ok=False;break
                step(r,M[o],x,y)
            if not ok or sorted(r)!=sorted(e):ok=False;break
            for s in range(n):c[s]={k for k in c[s] if r[k]==e[s]}
        if ok:out.append((M,c))
    return out


# --- capture handling ---
def datagrams(path):
    """Reassemble IPv4 fragments. Yields every candidate payload per IP ID."""
    data = Path(path).read_bytes()
    groups, off, packets = defaultdict(list), 24, 0
    while off + 16 <= len(data):
        caplen = struct.unpack('<I', data[off + 8:off + 12])[0]
        ip = data[off + 16:off + 16 + caplen][14:]
        off += 16 + caplen
        packets += 1
        ihl, total = (ip[0] & 15) * 4, int.from_bytes(ip[2:4], 'big')
        frag = (int.from_bytes(ip[6:8], 'big') & 0x1FFF) * 8
        groups[int.from_bytes(ip[4:6], 'big')].append((frag, ip[ihl:total], ip[12:20]))
    print(f'[*] {packets} packets, {len(groups)} datagrams')
    for parts in groups.values():
        at = defaultdict(list)
        for frag, chunk, _ in parts:
            if chunk not in at[frag]:
                at[frag].append(chunk)
        yield [b''.join(c)[8:] for c in itertools.product(*[at[k] for k in sorted(at)])]


def load_capture(path):
    manifest, arch, total, disp = None, defaultdict(dict), {}, defaultdict(set)
    kinds, rejected = Counter(), 0
    for cands in datagrams(path):
        magic = cands[0][:4]
        kinds[magic.decode('latin1')] += 1
        if magic == b'LDC3':
            manifest = json.loads(cands[0][4:])
        if magic not in (b'LDA3', b'LDP3'):
            continue
        good = [p for p in cands if zlib.crc32(p[:-4]) == int.from_bytes(p[-4:], 'big')]
        if not good:
            rejected += 1
        for p in good:
            seq, part, tot, ln = struct.unpack('>HHHH', p[4:12])
            body = p[12:12 + ln]
            if magic == b'LDP3':
                disp[part].add(body)
            else:
                assert arch[seq].get(part, body) == body, 'conflicting CRC-valid parts'
                arch[seq][part], total[seq] = body, tot
    print(f'[*] record types {dict(kinds)}; {rejected} failed CRC')
    archives = {s: b''.join(arch[s][i] for i in range(total[s])) for s in arch}
    # Some dispatch parts have CRC-valid decoys: only the anchor digest decides.
    for combo in itertools.product(*[sorted(disp[i]) for i in sorted(disp)]):
        blob = b''.join(combo)
        if hashlib.sha256(blob).hexdigest() == manifest['anchor_sha256']:
            print(f'[*] dispatch parts have {[len(disp[i]) for i in sorted(disp)]} variants')
            return manifest, archives, zlib.decompress(blob)
    sys.exit('no dispatch matches the anchor')


def open_archive(archives, seq, previous):
    enc = archives[seq]
    key = hashlib.shake_256(b'LL' + struct.pack('>I', seq) + previous).digest(len(enc))
    return zlib.decompress(bytes(x ^ y for x, y in zip(enc, key)))


def records(blob):
    off, out = 4, []
    while off < len(blob):
        n = struct.unpack('<I', blob[off:off + 4])[0]
        out.append(json.loads(blob[off + 4:off + 4 + n]))
        off += 4 + n
    return out



# --- one function per archive ---
def stage01(R, a):
    q=obs(R[0])['automaton.json'];T=q['transition_cost'];E=q['emission_cost'];O=q['observations'];n=8
    f=[None]*len(O);f[-1]=[0 if j==q['terminal'] else 10**9 for j in range(n)]
    for t in range(len(O)-2,-1,-1):f[t]=[min(T[i][j]+E[j][O[t+1]]+f[t+1][j] for j in range(n)) for i in range(n)]
    c=q['start'];p='';tot=0
    for t,o in enumerate(O):
        j=min(range(n),key=lambda j:(T[c][j]+E[j][o]+f[t][j],j));tot+=T[c][j]+E[j][o];c=j;p+=q['states'][j]
    a.append(f'{tot}|{p}')
    q=obs(R[1])['observations.json'];pm=[];mk=[]
    for j in range(7):
        b=max(((Counter(e[j]^o[i] for o,e in q['probes']).most_common(1)[0][::-1])+(i,) for i in range(7)));print(b);pm.append(b[2]);mk.append(b[1])
    M=0
    for m in mk:M^=m
    out=b''
    for r in q['target']:
        x=M
        for v in r:x^=v or 0
        r=[x if v is None else v for v in r];o=[0]*7
        for j in range(7):o[pm[j]]=r[j]^mk[j]
        out+=bytes(o[:6])
    print(out,hashlib.sha256(out).hexdigest()==q['answer_sha256']);a.append(out.decode())


def stage02(R, a):
    q=obs(R[0])['seating.json'];N=q['names'];C=q['constraints'];print({c['kind'] for c in C},C[:3])
    def ok(c,p):
        if c['a'] not in p or c['b'] not in p:return True
        d=p[c['b']]-p[c['a']];k=c['kind'];v=c['value']
        return {'before':d>0,'distance':abs(d)==v,'parity':abs(d)%2==v,'gap':abs(d)>=v}[k]
    sol=[]
    def go(i,p,u):
        if i==10:sol.append(dict(p));return
        for s in range(10):
            if s not in u:
                p[N[i]]=s
                if all(ok(c,p) for c in C if N[i] in(c['a'],c['b'])):go(i+1,p,u|{s})
                del p[N[i]]
    go(0,{},frozenset());print(len(sol));a.append(','.join(sorted(N,key=sol[0].get)))
    q=obs(R[1])['spectrum-graph.json'];W=q['costs'];n=len(W);adj=[[] for _ in W]
    for x,y in q['edges']:adj[max(x,y)].append(min(x,y))
    lb=[0]*(n+1)
    for i in range(n-1,-1,-1):lb[i]=lb[i+1]+min(W[i])
    best=[10**9,None]
    def g(i,v,c):
        if c+lb[i]>=best[0]:return   # lexicographic order -> first found wins
        if i==n:best[:]=[c,v[:]];return
        for k in range(4):
            if all(v[j]!=k for j in adj[i]):
                v.append(k);g(i+1,v,c+W[i][k]);v.pop()
    g(0,[],0);a.append(f"{best[0]}|{''.join(map(str,best[1]))}")


def stage03(R, a):
    o=obs(R[0]);cp=o['control-points.json'];sv=o['surveys.json']
    Ms=[(sx,0,0,sy) for sx in(1,-1) for sy in(1,-1)]+[(0,sx,sy,0) for sx in(1,-1) for sy in(1,-1)]
    cand={}
    for F in 'ABC':
        V=defaultdict(list)
        for t in cp['ties']:
            if t['frame']!=F:continue
            x,y=t['local']
            for m in Ms:
                for s in cp['scales']:
                    V[m,s,t['global'][0]-s*(m[0]*x+m[1]*y),t['global'][1]-s*(m[2]*x+m[3]*y)].append(t['id'])
        top=sorted(V.items(),key=lambda z:-len(z[1]))[:4];print(F,[(k,len(v)) for k,v in top]);cand[F]=[z for z in top if len(z[1])==10]
    L=2048
    for cb in itertools.product(*[cand[F] for F in 'ABC']):
        tf={F:c[0] for F,c in zip('ABC',cb)};pts=[]
        for s in sv['stations']:
            m,k,tx,ty=tf[s['frame']];x,y=s['local'];pts.append((k*(m[0]*x+m[1]*y)+tx,k*(m[2]*x+m[3]*y)+ty,s['square_range'],s['id']))
        c=Counter();seen=set()
        for (x1,y1,r1,_),(x2,y2,r2,_) in itertools.combinations(pts,2):
            dx,dy=x2-x1,y2-y1;d2=dx*dx+dy*dy
            if not d2:continue
            A=(r1-r2+d2)/(2*d2);h=r1/d2-A*A
            if h<-1e-9:continue
            h=math.sqrt(max(0,h))
            for g in(h,-h):
                X=round(x1+A*dx-g*dy);Y=round(y1+A*dy+g*dx)
                if abs(X)<=L and abs(Y)<=L and (X-x1)**2+(Y-y1)**2==r1 and (X-x2)**2+(Y-y2)**2==r2:seen.add((X,Y))
        for X,Y in seen:c[X,Y]=sum((X-x)**2+(Y-y)**2==r for x,y,r,_ in pts)
        print(tf,c.most_common(4))
        for (X,Y),n in c.items():
            if n==19:
                good=set(sum((c_[1] for c_ in cb),[]))
                ans=f"{X},{Y}|"+','.join(sorted(t['id'] for t in cp['ties'] if t['id'] not in good))+'|'+','.join(sorted(i for x,y,r,i in pts if (X-x)**2+(Y-y)**2!=r));print(ans)
    a.append(ans)
    q=obs(R[1])['telegraph.json'];B=q['transmitted_bits'];n=len(B);mis=[k for k,v in q['partial_lengths'].items() if v is None]
    order=[i for l in range(q['lanes']) for i in range(l,n,q['lanes'])];res=[]
    bs=[[(s,l) for l in q['burst_lengths'] for s in range(w,e-l+1)] for w,e in q['burst_windows']]
    for pm in set(itertools.permutations(q['erased_length_multiset'])):
        LN=dict(q['partial_lengths']);LN.update(zip(mis,pm));code=0;pl=0;D={}
        for l,ch in sorted((l,ch) for ch,l in LN.items()):
            code<<=l-pl;pl=l;D[format(code,'0%db'%l)]=ch;code+=1
        for b1 in bs[0]:
            for b2 in bs[1]:
                t=list(B)
                for s,l in(b1,b2):
                    for i in range(s,s+l):t[i]='10'[int(t[i])]
                u=[0]*n
                for i,p in enumerate(order):u[p]=t[i]
                w='';out=[]
                for ch in u:
                    w+=ch
                    if w in D:out.append(D[w]);w=''
                    elif len(w)>9:break
                if w=='' and len(out)==q['plaintext_length'] and zlib.crc32(''.join(out).encode())==q['crc32']:
                    res.append(f"{''.join(out)}|{b1[0]}:{b1[1]},{b2[0]}:{b2[1]}|"+','.join(f'{k}:{LN[k]}' for k in sorted(mis)))
    print(res);a.append(res[0])


def stage04(R, a):
    q=obs(R[0])['projection.json']
    def solve(ban=None):
        m=cp_model.CpModel();x=[m.NewIntVar(0,3,'') for _ in range(36)];f=[]
        for r in range(6):m.Add(sum(x[6*r:6*r+6])==q['row_totals'][r]);m.Add(sum(x[r::6])==q['column_totals'][r])
        for t in q['measurements']:
            b=m.NewBoolVar('');f.append(b);m.Add(sum(c*v for c,v in zip(t['mask'],x))==t['reading']).OnlyEnforceIf(b.Not())
        m.Add(sum(f)<=q['faults'])
        if ban:
            ds=[]
            for v,k in zip(x,ban):
                d=m.NewBoolVar('');m.Add(v!=k).OnlyEnforceIf(d);ds.append(d)
            m.AddBoolOr(ds)
        s=cp_model.CpSolver();s.parameters.num_workers=2;s.parameters.max_time_in_seconds=60
        st=s.Solve(m);print(s.StatusName(st),s.WallTime());return [s.Value(v) for v in x] if st in(2,4) else None
    g=solve();print(solve(g))
    bad=[t['id'] for t in q['measurements'] if sum(c*v for c,v in zip(t['mask'],g))!=t['reading']]
    a.append(''.join(map(str,g))+'|'+','.join(sorted(bad)));print(a)
    o=obs(R[1]);card=o['plate-card.json']
    def bmp(n):
        b=base64.b64decode(o[n]['base64']);off=struct.unpack('<I',b[10:14])[0];w,h=struct.unpack('<ii',b[18:26]);st=(w*3+3)//4*4
        A=np.frombuffer(b[off:off+st*abs(h)],np.uint8).reshape(abs(h),st)[:,:w*3].reshape(abs(h),w,3)
        return (A[::-1] if h>0 else A).astype(int)
    fr=[]
    for p in range(4):
        E_,F=bmp(f'plate-{p}-exposed.bmp'),bmp(f'plate-{p}-reference.bmp');X=E_^F;H,W=F.shape[:2]
        P=[[(int(x),int(y)) for y,x in np.argwhere((F==c).all(2))] for c in card['fiducial_bgr']];print(p,[len(z) for z in P])
        for A in P[0]:
            for B in P[1]:
                for C in P[2]:
                    u=(B[0]-A[0],B[1]-A[1]);v=(C[0]-A[0],C[1]-A[1])
                    if u[0]*v[0]+u[1]*v[1] or u[0]*u[1] or u[0]**2+u[1]**2!=v[0]**2+v[1]**2:continue
                    pt=lambda x,y:(A[0]+x*u[0]+y*v[0],A[1]+x*u[1]+y*v[1])
                    if not all(0<=pt(i,j)[0]<W and 0<=pt(i,j)[1]<H for i in(0,15) for j in(0,15)):continue
                    for c in range(3):
                        bits=''.join(str(X[pt(x,y)[1],pt(x,y)[0],(x+2*y+c)%3]&1) for y in range(1,16) for x in range(1,16))
                        d=int(bits[:208],2).to_bytes(26,'big')
                        if zlib.crc32(d[:22])==int.from_bytes(d[22:],'big'):print(p,A,u,v,c,d);fr.append(d)
    for t in itertools.product(fr,repeat=3):
        if [z[0] for z in t]==[0,1,2]:
            m=b''.join(z[2:22] for z in t)
            if zlib.crc32(m)==card['combined_crc32']:a.append(m.decode());break


def stage05(R, a):
    o=obs(R[0]);tr=o['calibration.json']['compound_traces'];pr=o['program.json'];ops='XOR ADD ROL SWAP MIX MUL XORMIX'.split()
    def step(r,op,x,b):
        if op=='XOR':r[x]^=b
        elif op=='ADD':r[x]=(r[x]+b)&255
        elif op=='ROL':b&=7;r[x]=(r[x]<<b|r[x]>>(8-b))&255
        elif op=='SWAP':r[x],r[b]=r[b],r[x]
        elif op=='MIX':r[x]=(r[x]+r[b])&255
        elif op=='MUL':r[x]=r[x]*(b|1)&255
        else:r[x]^=r[b]
    nums=sorted({i[0] for t in tr for i in t['instructions']}|{i[0] for i in pr['instructions']});print(nums)
    def run(t,M):
        r=list(bytes.fromhex(t['before']))
        for n,x,b in t['instructions']:
            if M[n] in('SWAP','MIX','XORMIX') and b>=20:return None
            step(r,M[n],x,b)
        return r
    for p in itertools.permutations(ops):
        M=dict(zip(nums,p))
        if any((lambda r:r is None or sorted(r)!=sorted(bytes.fromhex(t['exported_after'])))(run(t,M)) for t in tr):continue
        c=[set(range(20)) for _ in range(20)]
        for t in tr:
            r=run(t,M);e=bytes.fromhex(t['exported_after'])
            for s in range(20):c[s]={k for k in c[s] if r[k]==e[s]}
        print(M,c)
        if all(len(k)==1 for k in c):
            bus=[min(k) for k in c];r=[0]*20
            for s,v in enumerate(bytes.fromhex(pr['exported_terminal'])):r[bus[s]]=v
            for n,x,b in reversed(pr['instructions']):
                op=M[n]
                if op=='ADD':r[x]=(r[x]-b)&255
                elif op=='ROL':step(r,op,x,-b%8)
                elif op=='MIX':r[x]=(r[x]-r[b])&255
                elif op=='MUL':r[x]=r[x]*pow(b|1,-1,256)&255
                else:step(r,op,x,b)
            a.append(bytes(r).hex()+'|'+','.join(map(str,bus))+'|'+','.join(f'{n}:{M[n]}' for n in nums))
    assert len(a)==1
    o=obs(R[1]);q=o['impulse-calibration.json'];z=o['shuffled-ring.json']
    m=cp_model.CpModel();c=[m.NewIntVar(-3,3,'') for _ in range(9)];B=m.NewIntVar(-50,50,'');f=[];m.Add(c[0]==1)
    for x,y in q['trials']:
        b=m.NewBoolVar('');f.append(b);m.Add(sum(u*v for u,v in zip(x,c))+B==y).OnlyEnforceIf(b.Not())
    m.Add(sum(f)==9);s=cp_model.CpSolver();print(s.StatusName(s.Solve(m)));c=[s.Value(v) for v in c];B=s.Value(B);print(c,B)
    S=z['samples'];n=len(S)
    for r in range(n):
        h=list(z['history_oldest_first'])
        for t in range(n):
            v=S[(t+r)%n]-B-sum(c[k]*h[-k] for k in range(1,9))
            if not 0<=v<128:break
            h.append(v)
        else:
            w=bytes(h[8:]);print(r,w)
            if zlib.crc32(w)==z['message_crc32']:a.append(w.decode()+'|'+','.join(map(str,c+[B])))


def stage06(R, a):
    q=obs(R[0])['cargo.json'];W=q['weights'];n=len(W);I={tuple(e) for e in q['incompatibilities']}
    def blocks(mask):
        i=min(k for k in range(n) if mask>>k&1);out=[]
        def g(b,w,st):
            out.append(tuple(b))
            for k in range(st,n):
                if mask>>k&1 and w+W[k]<=q['capacity'] and all((min(j,k),max(j,k)) not in I for j in b):g(b+[k],w+W[k],k+1)
        g([i],W[i],i+1);return out
    rm=lambda m,b:m&~sum(1<<k for k in b)
    @lru_cache(None)
    def f(m):return 0 if not m else 1+min(f(rm(m,b)) for b in blocks(m))
    m=(1<<n)-1;tot=f(m);V=[]
    while m:
        b=min(b for b in blocks(m) if f(rm(m,b))==f(m)-1);V.append(b);m=rm(m,b)
    a.append(f"{tot}|"+';'.join(','.join(map(str,b)) for b in V))
    q=obs(R[1])['parity-card.json'];K={int(k):v for k,v in (q['known'].items() if isinstance(q['known'],dict) else q['known'])}
    N=q['width']**2;piv={}
    for t in q['parities']+[{'cells':[k],'parity':v} for k,v in K.items()]:
        r=t['parity']<<N
        for c in t['cells']:r^=1<<c
        for p,v in piv.items():
            if r>>p&1:r^=v
        lo=r&((1<<N)-1)
        if not lo:assert not r;continue
        p=lo.bit_length()-1
        for k in piv:
            if piv[k]>>p&1:piv[k]^=r
        piv[p]=r
    print(len(piv));s=''.join(str(piv[i]>>N) for i in range(N));print(zlib.crc32(s.encode())==q['checksum']);a.append(s)


def stage07(R, a):
    o=obs(R[0]);q=o['captures.json'];cal={c['channel']:c for c in o['channel-calibration.json']['channels']};rs={}
    for r in q['records']:
        c=cal[r['channel']];p=c['modulus'];best=(0,)
        for (x,y),(u,v) in itertools.combinations(c['test_vectors'],2):
            if (x-u)%p==0:continue
            g=(y-v)*pow(x-u,-1,p)%p;b=(y-g*x)%p;best=max(best,(sum((g*X+b-Y)%p==0 for X,Y in c['test_vectors']),g,b))
        assert best[0]==11,best
        rs[r['channel']]=(p,(r['captured']-best[2])*pow(best[1],-1,p)%p)
    ks=sorted(rs)
    while 1:
        s=random.sample(ks,16);x=int(crt([rs[k][0] for k in s],[rs[k][1] for k in s])[0])
        if x<1<<150 and sum(x%p==v for p,v in rs.values())==19:break
    assert hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==q['sha256']
    a.append(f"{x}|"+','.join(k for k in ks if x%rs[k][0]!=rs[k][1]))
    o=obs(R[1]);ge=o['gate-experiments.json'];N=o['network.json'];G={}
    for g in ge['gates']:
        c=[(p,h,s) for p in range(ge['period_range'][0],ge['period_range'][1]+1) for h in range(p) for s in range(1,p) if sum(((t-h)%p<s)!=bool(v) for t,v in g['observations'])==g['faults']]
        print(g['gate'],c);G[g['gate']]=c[0]
    def solve(first):
        adj={}
        for e in N['edges']:adj.setdefault(e[1],[]).append(e)
        cps=N['checkpoints'];end=N['nodes'][-1];H=[(0,0,('N00',),'',0,0,'N00',0,-1,0,0)];seen={};n=0
        while H:
            cost,t,path,ve,en,rk,u,cm,lc,cp,vs=heapq.heappop(H)
            L=seen.setdefault((u,cm,lc,cp,vs),[])
            if any(y[1]<=t and y[4]<=en and y[5]<=rk and (y[0]<cost or y[2:4]<=(path,ve)) for y in L):continue
            L.append((cost,t,path,ve,en,rk));n+=1
            if u==end:
                if cm==15 and cp==3 and vs==2:return cost,t,path,ve,en,rk,n
                continue
            for i,_,v,toll,d,e_,r_,c,g in adj.get(u,[]):
                p,h,s=G[g];T=t
                while (T-h)%p>=s:T+=1
                T+=d
                if T>N['deadline'] or en+e_>N['energy'] or rk+r_>N['risk']:continue
                fee=N['change_fee'] if lc not in(-1,c) else 0
                k=cp|(1 if v==cps[0] else 0)|(2 if v==cps[1] else 0)
                def st(w):return 1 if w==0 and ((k&1) if first else k) else w
                heapq.heappush(H,(cost+toll+fee,T,path+(v,),ve,en+e_,rk+r_,v,cm|1<<c,c,k,st(vs)))
                if vs==1 and c==N['permit_color']:heapq.heappush(H,(cost+max(0,toll-N['permit_discount'])+fee,T,path+(v,),i,en+e_,rk+r_,v,cm|1<<c,c,k,2))
    x=solve(1);print(x,solve(0))
    a.append(';'.join(f"{g}:{','.join(map(str,G[g]))}" for g in sorted(G))+f"|{'>'.join(x[2])}|{x[3]}|{x[0]}|{x[1]}")


def stage08(R, a):
    q=obs(R[0])['clock-register.json'];P={};lo,hi=q['step_period_bounds']
    for d in sorted({c['device'] for c in q['calibration']}):
        c=[(x['reference'],x['raw']) for x in q['calibration'] if x['device']==d];r=[]
        for g in q['gain_options']:
            for p in range(lo,hi+1):
                bs=[y-g*t-t//p for t,y in c];b=max(set(bs),key=bs.count);r.append((bs.count(b),g,b,p))
        r.sort(reverse=True);print(d,len(c),r[:2]);P[d]=r[0][1:]
    ev=[]
    for e in q['events']:
        g,b,p=P[e['device']];v=e['raw']-b;l,h=0,v
        while l<h:
            m=(l+h)//2
            if g*m+m//p>=v:h=m
            else:l=m+1
        assert g*l+l//p==v;ev.append((l,e['id']))
    assert len({x for x,_ in ev})==len(ev)
    a.append(','.join(i for _,i in sorted(ev))+'|'+';'.join(f"{d}:{','.join(map(str,P[d]))}" for d in sorted(P)))
    o=obs(R[1]);card=o.pop('mural-card.json');n=card['size'];T={}
    for k,x in o.items():
        b=base64.b64decode(x['base64']);assert b[:13]==b'P6\n24 24\n255\n';im=np.frombuffer(b[13:],np.uint8).reshape(24,24,3).astype(int)
        for r in range(4):
            z=np.rot90(im,-r);E=[z[0,1:23],z[1:23,23],z[23,1:23][::-1],z[1:23,0][::-1]]
            T[k[6:-4],r]=(E,[e.max()<=6 for e in E])
    ks=list(T);sol=[]
    RM={k:[] for k in ks};DM={k:[] for k in ks}
    for u in ks:
        for v in ks:
            if u[0]==v[0]:continue
            for s,t,M in((1,3,RM),(2,0,DM)):
                if not T[u][1][s] and not T[v][1][t] and abs(T[u][0][s]-T[v][0][t][::-1]).sum()<=card['threshold']:M[u].append(v)
    print(sum(map(len,RM.values()))/len(ks));RS={k:set(v) for k,v in RM.items()};DS={k:set(v) for k,v in DM.items()}
    def go(i,pl,used):
        if i==n*n:sol.append(pl[:]);return
        y,x=divmod(i,n);c=set(ks)
        if x:c&=RS[pl[-1]]
        if y:c&=DS[pl[-n]]
        if not i:c={k for k in ks if k[0]==card['anchor']}
        for k in c:
            if k[0] in used:continue
            if T[k][1]!=[y==0,x==n-1,y==n-1,x==0]:continue
            go(i+1,pl+[k],used|{k[0]})
    go(0,[],frozenset());print(len(sol));a.append(','.join(f'{t}:{k}' for t,k in sol[0]))


def stage09(R, a):
    q=obs(R[0])['placement.json'];D=q['distance'];I=q['interaction'];P=q['placement'];n=11
    best=[10**9,[]];INF=10**9
    def go(i,v,used,c,add):
        if i==n:
            if c<best[0]:best[:]=[c,[v[:]]]
            elif c==best[0]:best[1].append(v[:])
            return
        lb=sum(min(add[k][s] for s in range(n) if not used>>s&1) for k in range(i,n))
        if c+lb>best[0]:return
        for s in sorted((s for s in range(n) if not used>>s&1),key=lambda s:add[i][s]):
            if add[i][s]>=INF:continue
            na=[None]*(i+1)+[[add[k][t]+I[i][k]*D[s][t] for t in range(n)] for k in range(i+1,n)]
            go(i+1,v+[s],used|1<<s,c+add[i][s],na)
    go(0,[],0,0,[[INF if x is None else x for x in r] for r in P]);print(best)
    a.append(','.join(map(str,best[1][0]))+f"|{best[0]}")
    q=obs(R[1])['observations.json'];S={}
    for s,r,c in q['records']:
        c=c[-r:]+c[:-r] if r else c
        for i,v in enumerate(c):assert S.setdefault((s+i)%101,v)==v
    t=','.join(str(S[i]) for i in q['indices']);print(hashlib.sha256(t.encode()).hexdigest()==q['answer_sha256']);a.append(t)


def stage10(R, a):
    N=obs(R[0])['network.json'];adj={}
    for e in N['edges']:adj.setdefault(e[1],[]).append(e)
    cps=N['checkpoints'];end=N['nodes'][-1];nc=len({e[7] for e in N['edges']});full=sum(1<<c for c in {e[7] for e in N['edges']});print(nc)
    H=[(0,0,(N['nodes'][0],),'',0,0,N['nodes'][0],0,-1,0,0)];seen={}
    while H:
        cost,t,path,ve,en,rk,u,cm,lc,cp,vs=heapq.heappop(H)
        L=seen.setdefault((u,cm,lc,cp,vs),[])
        if any(y[1]<=t and y[4]<=en and y[5]<=rk and (y[0]<cost or y[2:4]<=(path,ve)) for y in L):continue
        L.append((cost,t,path,ve,en,rk))
        if u==end:
            if cm==full and cp==2 and vs==2:break
            continue
        for i,_,v,toll,d,e_,r_,c,p,h,s in adj.get(u,[]):
            T=t
            while (T-h)%p>=s:T+=1
            T+=d
            if T>N['deadline'] or en+e_>N['energy'] or rk+r_>N['risk']:continue
            fee=N['change_fee'] if lc not in(-1,c) else 0
            k=cp+(cp<2 and v==cps[cp]);w=1 if vs==0 and k else vs
            heapq.heappush(H,(cost+toll+fee,T,path+(v,),ve,en+e_,rk+r_,v,cm|1<<c,c,k,w))
            if vs==1 and c==N['permit_color']:heapq.heappush(H,(cost+max(0,toll-N['permit_discount'])+fee,T,path+(v,),i,en+e_,rk+r_,v,cm|1<<c,c,k,2))
    a.append(f"{'>'.join(path)}|{ve}|{cost}|{t}")
    q=obs(R[1])['observations.json'];p=257;n=17;C=Counter()
    circ=lambda x:[[x[(i-j)%n] for j in range(n)] for i in range(n)]
    for x,y in q['probes']:
        k=solvemod(circ(x),y,p)
        if k:C[tuple(k)]+=1
    print(C.most_common(2));k=C.most_common(1)[0][0]
    m=bytes(sum([solvemod(circ(k),t,p) for t in q['target']],[])).rstrip(b'\0');print(m,sha(m)==q['answer_sha256']);a.append(m.decode())


def stage11(R, a):
    q=obs(R[0])['foundry.json'];s=polyo(q['width'],q['height'],q['holes'],q['pieces'],q['anchors']);print(len(s))
    a.append('|'.join(f"{k}:"+','.join(f'{x}.{y}' for x,y in sorted(s[0][k],key=lambda c:c[::-1])) for k in sorted(s[0])))
    q=obs(R[1])['observations.json'];p=q['p'];mp={((x*x+17*x+9)%p,(x**3+3*x)%p):x for x in range(1,101)}
    c,bad=bw([(mp[u,v],w) for u,v,w in q['shares']],12,9,p);t=','.join(map(str,c));print(len(bad),sha(t)==q['answer_sha256']);a.append(t)


def stage12(R, a):
    q=obs(R[0])['recurrence.json'];p=q['modulus'];n=11
    def pred(c,s,k):
        h=list(s)
        for _ in range(k):h.append(sum(x*y for x,y in zip(c,h[::-1]))%p)
        return h[len(s):]
    while 1:
        s=random.sample(q['traces'],n);c=solvemod([t[:n][::-1] for t in s],[t[n] for t in s],p)
        if c and all(sum(x!=y for x,y in zip(pred(c,t[:n],7),t[n:]))==1 for t in q['traces']):break
    a.append(','.join(map(str,c))+'|'+','.join(map(str,pred(c,q['terminal_seed'],q['forecast_count']))))
    q=obs(R[1])['paired-shares.json'];p=q['modulus'];rows=[(r['x'],r['unordered_pair']) for r in q['rows'] if r['unordered_pair'] and None not in r['unordered_pair']];print(len(rows))
    S,b1=bw([(x,sum(u)%p) for x,u in rows],8,9,p);M,b2=bw([(x,u[0]*u[1]%p) for x,u in rows],15,9,p);print(sorted(b1)==sorted(b2),len(b1))
    S2=polymul(S,S,p);D=polysqrt([(x-4*y)%p for x,y in zip(S2,M)],p);h=pow(2,-1,p)
    P=[(s+d)*h%p for s,d in zip(S,D)];Q=[(s-d)*h%p for s,d in zip(S,D)];assert polymul(P,Q,p)==M
    P,Q=sorted([P,Q]);a.append('|'.join(','.join(map(str,z)) for z in(P,Q,sorted(b1))))


def stage13(R, a):
    q=obs(R[0])['fractional.json'];p=q['prime'];n=q['numerator_degree']+1;d=q['denominator_degree']
    while 1:
        s=random.sample(q['rows'],n+d)
        z=solvemod([[pow(x,i,p) for i in range(n)]+[-y*pow(x,i,p)%p for i in range(d)] for x,y in s],[y*pow(x,d,p)%p for x,y in s],p)
        if not z:continue
        N=z[:n];D=z[n:]+[1];bad=[x for x,y in q['rows'] if (polyval(N,x,p)-y*polyval(D,x,p))%p]
        if len(bad)==q['faults']:break
    a.append('|'.join(','.join(map(str,v)) for v in(N,D,sorted(bad))))
    q=obs(R[1])['preferences.json'];n=9
    L=[{v:i for i,v in enumerate(r)} for r in q['left_preferences']];Rr=[{v:i for i,v in enumerate(r)} for r in q['right_preferences']];best=None
    for m in itertools.permutations(range(n)):
        ok=True;inv=None
        for i in range(n):
            for j in range(i):
                if L[i][m[j]]<L[i][m[i]] and Rr[m[j]][i]<Rr[m[j]][j] or L[j][m[i]]<L[j][m[j]] and Rr[m[i]][j]<Rr[m[i]][i]:ok=False;break
            if not ok:break
        if ok:
            k=(sum(q['costs'][i][m[i]] for i in range(n)),m);print(k);best=min(best,k) if best else k
    a.append(f"{best[0]}|{','.join(map(str,best[1]))}")


def stage14(R, a):
    o=obs(R[0]);F=o['assembler-fixtures.json']['fixtures'];pm=[];mk=[]
    for j in range(3):
        b=max(Counter(bytes.fromhex(f['packed'])[j]^f['logical'][i] for f in F).most_common(1)[0][::-1]+(i,) for i in range(3));print(b);pm.append(b[2]);mk.append(b[1])
    def unp(b):
        out=[]
        for i in range(0,len(b),3):
            l=[0]*3
            for j in range(3):l[pm[j]]=b[i+j]^mk[j]
            out.append(tuple(l))
        return out
    t=o['compound-traces.json'];n=t['registers'];T=[(bytes.fromhex(x['before']),unp(bytes.fromhex(x['packed_stream'])),bytes.fromhex(x['exported_after'])) for x in t['traces']]
    pr=o['program.bin'];pr=unp(base64.b64decode(pr['base64']));nums=sorted({i[0] for i in pr}|{i[0] for x in T for i in x[1]});print(nums,max(i[1] for i in pr))
    z=infer(T,nums,n);print(z);assert len(z)==1;M,c=z[0];bus=[min(k) for k in c]
    r=[0]*n
    for s,v in enumerate(bytes.fromhex(o['terminal.json']['exported'])):r[bus[s]]=v
    for op,x,b in reversed(pr):undo(r,M[op],x,b)
    J=lambda v:','.join(map(str,v))
    a.append(f"{bytes(r).hex()}|{J(pm)}|{J(mk)}|{J(bus)}|"+','.join(f'{k}:{M[k]}' for k in nums))
    q=obs(R[1])['observations.json'];p=q['p'];ex=[]
    for g,y in q['calibration']:
        v=1
        for e in range(65536):
            if v==y:ex.append(e);break
            v=v*g%p
    m=''.join(next(chr(s) for s in range(32,127) if pow(s,ex[j%8],p)==y) for j,y in enumerate(q['target']));print(m,sha(m)==q['answer_sha256']);a.append(m)


def stage15(R, a):
    q=obs(R[0])['observations.json'];a+=[f'{x},{y}' for x in range(1,12) for y in range(1,12) if sha(f'{x},{y}')==q['answer_sha256']]
    q=obs(R[1])['inscriptions.json'];A=q['alphabet'];n=q['original_length'];out={}
    def ed(s,t):
        d=list(range(len(t)+1))
        for i,x in enumerate(s,1):
            p=d;d=[i]
            for j,y in enumerate(t,1):d.append(min(p[j]+1,d[-1]+1,p[j-1]+(x!=y)))
        return d[-1]
    for r in q['records']:
        s=max(r['copies'],key=len);C=set()
        if len(s)==n+1:base={s[:i]+s[i+1:] for i in range(n+1)}
        else:base={s[:i]+c+s[i:] for i in range(n) for c in A}
        for b in base:
            C.add(b)
            for i in range(n):
                for c in A:C.add(b[:i]+c+b[i+1:])
        g=[c for c in C if zlib.crc32(c.encode())==r['crc32'] and all(ed(c,t)<=2 for t in r['copies'])];assert len(g)==1,g;out[r['index']]=g[0]
    a.append(''.join(out[i] for i in sorted(out)))


def stage16(R, a):
    q=obs(R[0])['observations.json'];cand=[]
    for t in q['tables']:
        p=t['p'];S=set()
        for s in itertools.combinations(t['rows'],5):
            z=solvemod([r[:5] for r in s],[r[5] for r in s],p)
            if z and sum(sum(x*y for x,y in zip(z,r))%p==r[5] for r in t['rows'])==len(t['rows'])-3:S.add(tuple(z));break
        print(p,S);cand.append((p,S.pop()))
    v=','.join(str(int(crt([p for p,_ in cand],[z[i] for _,z in cand])[0])) for i in range(5));print(sha(v)==q['answer_sha256']);a.append(v)
    o=obs(R[1]);c=o['calibration.json'];q=o['capture.json'];p=c['modulus'];P=bus([(l['canonical'],l['exported']) for l in c['channel_labels']])
    def un(e):
        r=[0]*len(e)
        for j,v in enumerate(e):r[P[j]]=v
        return r
    A,b,bad=fitlin([s['stimulus'] for s in c['samples']],[un(s['exported']) for s in c['samples']],p,c['sample_faults'])
    f=q['initial_feedback'];out=''
    for B in q['blocks']:
        y=un(B);x=solvemod(A,[(u-v)%p for u,v in zip(y,b)],p);out+=''.join(q['alphabet'][(u-v)%p] for u,v in zip(x,f));f=y
    print(out,zlib.crc32(out.encode())==q['crc32']);a.append(out+'|'+','.join(sorted(c['samples'][i]['id'] for i in bad)))


def stage17(R, a):
    q=obs(R[0])['observations.json'];p=251;best=[]
    for T in range(5,11):
        for A in range(p):
            K=[Counter() for _ in range(T)]
            for m,c in q['probes']:
                for i in range(1,len(c)):K[i%T][(c[i]-m[i]-A*c[i-1])%p]+=1
            s=sum(k.most_common(1)[0][1] for k in K);best.append((s,T,A,[k.most_common(1)[0][0] for k in K]))
    best.sort(key=lambda z:-z[0]);print(best[:2],sum(len(c)-1 for m,c in q['probes']));_,T,A,K=best[0]
    ivk=Counter((c[0]-m[0]-K[0])%p for m,c in q['probes']).most_common(2);print(ivk)
    c=q['target'];m=bytes([(c[0]-K[0]-ivk[0][0])%p]+[(c[i]-K[i%T]-A*c[i-1])%p for i in range(1,len(c))]);print(m,sha(m)==q['answer_sha256']);a.append(m.decode())
    o=obs(R[1]);q=o['compound-traces.json'];r=o['recording.json'];Q=q['states'];X=q['input_symbols'];O={};V=defaultdict(Counter)
    print(Counter(len(t['inputs']) for t in q['traces']))
    for t in q['traces']:assert O.setdefault((t['start'],t['inputs'][0]),t['outputs'][0])==t['outputs'][0]
    print(len(O),len(Q)*4)
    for t in q['traces']:
        k=(t['start'],t['inputs'][0])
        if len(t['inputs'])>1:
            for s in Q:
                if O[s,t['inputs'][1]]==t['outputs'][1]:V[k][s]+=1
        else:V[k][t['end']]+=1000
    # refine using entire trace consistency
    N={k:V[k].most_common(1)[0][0] for k in O}
    def score(N,ts):
        n=0
        for t in ts:
            s=t['start']
            for i,x in enumerate(t['inputs']):
                if i!=1 and O[s,x]!=t['outputs'][i]:n+=5
                elif O[s,x]!=t['outputs'][i]:n+=1
                s=N[s,x]
            n+=5*(s!=t['end'])
        return n
    cur=score(N,q['traces']);print(cur,[(k,V[k].most_common(2)) for k in list(O)[:4]])
    ch=True
    while ch and cur>0:
        ch=False
        for k in O:
            for s in Q:
                z=N[k]
                if s==z:continue
                N[k]=s;w=score(N,q['traces'])
                if w<cur:cur=w;ch=True
                else:N[k]=z
    print('final',cur)
    st={r['initial']:''}
    for y in r['encoded']:
        n={}
        for s,w in st.items():
            for x in X:
                if O[s,x]==y:n[N[s,x]]=w+x
        st=n
    w=st[r['terminal']];print(zlib.crc32(w.encode())==r['crc32'])
    a.append(w+'|'+sha('\n'.join(f'{s},{x},{O[s,x]},{N[s,x]}' for s in sorted(Q) for x in X)))


def stage18(R, a):
    o=obs(R[0]);q=o['bench.json'];m=o['mirrors.json']
    ps=[p for p in primerange(q['prime_interval'][0],q['prime_interval'][1]+1) if sum((x*y+c-r)%p==0 for x,y,c,r in q['register_tests'])==len(q['register_tests'])-5];print(ps);p=ps[0]
    T=q['tag_calibration'];g=max((sum((G*x+B-t)%p==0 for x,t in T),G,B) for (x1,t1),(x2,t2) in itertools.combinations(T,2) for G in[(t1-t2)*pow(x1-x2,-1,p)%p] for B in[(t1-G*x1)%p]);print(g);_,G,B=g
    z=twin([((r['tag']-B)*pow(G,-1,p)%p,r['pair']) for r in m['rows']],m['degree'],m['corrupted_pairs'],p)
    a.append(f'{p},{G},{B}|'+'|'.join(map(J,z)))
    q=obs(R[1])['experiments.json'];ops={'ADD':lambda a,b:a+b,'SUB':lambda a,b:a-b,'MUL':lambda a,b:a*b,'XOR':lambda a,b:a^b,'ROL':lambda a,b:a<<b%8|a>>8-b%8,'MIX':lambda a,b:3*a+5*b}
    def ev(e,M):
        s=[]
        for t in e:
            if isinstance(t,str):b=s.pop();s.append(ops[M[t]](s.pop(),b)&255)
            else:s.append(t)
        assert len(s)==1;return s[0]
    for pm in itertools.permutations(ops):
        M=dict(zip(q['operators'],pm));n=sum(ev(c['expression'],M)!=c['result'] for c in q['calibration'])
        if n==q['faults']:
            w=bytes(ev(e,M) for e in q['program']);print(w,zlib.crc32(w)==q['crc32']);a.append(w.decode()+'|'+','.join(f'{k}:{M[k]}' for k in sorted(M)))


def stage19(R, a):
    o=obs(R[0]);c=o['calibration.json'];A=o['instrument-a.json'];B=o['instrument-b.json'];P=bus([(z['canonical'],z['sensor_b']) for z in c['feature_pairs']]);Qn=c['quantum']
    gb=[(g,b) for g in c['gain_options'] for b in range(c['bias_bounds'][0],c['bias_bounds'][1]+1) if sum((g*z['level']+b)//Qn*Qn!=z['reading'] for z in c['gain_calibration'])==c['gain_faults']];print(gb)
    p=1000003;X=[([1]+r['features'],r['reading']) for r in A['rows']];M={}
    random.seed(1)
    for _ in range(60000):
        s=random.sample(X,9);z=solvemod([x for x,_ in s],[y for _,y in s],p)
        if not z:continue
        z=tuple(v-p if v>p//2 else v for v in z)
        if max(map(abs,z))>27 or z in M:continue
        M[z]=sum(sum(u*v for u,v in zip(z,x))==y for x,y in X);print(z,M[z])
        if len(M)==2:break
    res=[]
    for z in M:
        for g,b in gb:
            bad=[]
            for r in B['rows']:
                f=[0]*8
                for j,v in enumerate(r['features']):f[P[j]]=v
                m=z[0]+sum(u*v for u,v in zip(z[1:],f))
                if (g*m+b)//Qn*Qn!=r['reading']:bad.append(r['id'])
            print(M[z],g,b,len(bad))
            if len(bad)==B['bad_count'] and len(X)-M[z]==A['bad_count']:
                ba=[r['id'] for r,(x,y) in zip(A['rows'],X) if sum(u*v for u,v in zip(z,x))!=y];res.append(f"{J(z)}|{J(P)}|{g},{b}|{J(sorted(ba+bad))}")
    assert len(res)==1;a+=res
    o=obs(R[1]);q=o['capture.json'];k=o['known-experiments.json'];par=lambda x:bin(x).count('1')&1;mk=[]
    for ch in range(3):
        b=[]
        for m in range(1,32):
            e=n=0
            for t in k['training']:
                h=0
                for i,u in enumerate(t['input']):
                    x=h<<1|int(u);h=x&15;e+=par(x&m)!=int(t['output'][3*i+ch]);n+=1
            b+=[(e,m,0),(n-e,m,1)]
        b.sort();print(b[:2],n);mk.append(b[0][1:])
    E=q['encoded'];st={0:(0,'')}
    for i in range(len(E)//3):
        w=[int(v) for v in E[3*i:3*i+3]];n={}
        for h,(d,s) in st.items():
            for u in(0,1):
                x=h<<1|u;c_=d+sum((par(x&m)^po)!=v for (m,po),v in zip(mk,w))
                if x&15 not in n or c_<n[x&15][0]:n[x&15]=(c_,s+str(u))
        st=n
    d,s=st[0];s=s[:-4];b=int(s,2).to_bytes(len(s)//8,'big');print(d,b,zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'big'))
    a.append(b[:-4].decode()+'|'+J(m for m,_ in mk)+'|'+''.join(str(v) for _,v in mk))


def stage20(R, a):
    q=obs(R[0])['schedule.json'];JB=q['jobs'];C=q['crews'];n=14;opt=[]
    for i,c in enumerate(C):
        L=[]
        for x in range(n):
            for y in range(n):
                if x==y or q['fees'][i][x] is None or q['fees'][i][y] is None or q['transfer_time'][x][y] is None or q['transfer_fee'][x][y] is None:continue
                s=max(JB[x]['earliest'],c['ready']+q['initial_travel'][i][x]);f=s+JB[x]['duration'];s2=max(JB[y]['earliest'],f+q['transfer_time'][x][y]);f2=s2+JB[y]['duration']
                if f>JB[x]['latest_finish'] or f2>JB[y]['latest_finish']:continue
                rx=((1<<f)-(1<<s)) if JB[x]['equipment'] else 0;ry=((1<<f2)-(1<<s2)) if JB[y]['equipment'] else 0
                if rx&ry:continue
                L.append((x,y,1<<x|1<<y,rx|ry,q['fees'][i][x]+q['fees'][i][y]+q['transfer_fee'][x][y]+q['initial_travel'][i][x]*q['travel_charge']))
        opt.append(L)
    @lru_cache(None)
    def f(i,m):return 0 if i==7 else min((o[4]+f(i+1,m|o[2]) for o in opt[i] if not o[2]&m),default=10**9)
    best=[10**9,None]
    def go(i,m,r,c,v):
        if i==7:best[:]=[c,v];return
        for o in opt[i]:
            if not o[2]&m and not o[3]&r and c+o[4]+f(i+1,m|o[2])<best[0]:go(i+1,m|o[2],r|o[3],c+o[4],v+[o])
    go(0,0,0,0,[]);print(f(0,0),best[0])
    a.append('|'.join(f"{C[i]['id']}:{JB[o[0]]['id']}>{JB[o[1]]['id']}" for i,o in enumerate(best[1]))+f'|{best[0]}')
    o=obs(R[1]);t=o['codebook-calibration.json'];q=o['capture.json']
    def enc(v):
        d=[v>>3&1,v>>2&1,v>>1&1,v&1];return [d[0]^d[1]^d[3],d[0]^d[2]^d[3],d[0],d[1]^d[2]^d[3],d[1],d[2],d[3]]
    P=[];pol=[]
    for j in range(7):
        b=sorted((sum(enc(v)[k]^z!=w[j] for v,w in t['training']),k,z) for k in range(7) for z in(0,1));print(b[:2]);P.append(b[0][1]);pol.append(b[0][2])
    W=q['word_count'];tg={x['tag']:x['actual_plane'] for x in t['plane_tags']};pl={tg[g]:q['bits'][i*W:(i+1)*W] for i,g in enumerate(q['planes'])};ni=[]
    for i in range(W):
        w=[0]*7
        for j in range(7):w[P[j]]=int(pl[j][i])^pol[j]
        ni.append(next(v for v in range(16) if sum(x!=y for x,y in zip(enc(v),w))<=1))
    b=bytes(ni[i]<<4|ni[i+1] for i in range(0,W,2));print(b,zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'big'));a.append(b[:-4].decode()+f"|{J(P)}|{''.join(map(str,pol))}")


def stage21(R, a):
    q=obs(R[0])['echo-ranges.json'];V=defaultdict(Counter)
    for x,y,h in q['replicates']:V[tuple(sorted((x,y)))][h]+=1
    H={k:c.most_common(1)[0] for k,c in V.items()};print(Counter(v[1] for v in H.values()))
    cl=[frozenset([l]) for l in q['leaves']];out=[]
    while len(cl)>1:
        h,(x,y)=min((H[tuple(sorted((min(u),min(v))))][0],(i,j)) for i,u in enumerate(cl) for j,v in enumerate(cl) if i<j)
        u,v=cl[x],cl[y];assert all(H[tuple(sorted((s,t)))][0]==h for s in u for t in v)
        cl=[c for c in cl if c not in(u,v)]+[u|v];out.append((h,u|v))
    a.append(';'.join(f"{h}:{J(sorted(s))}" for h,s in sorted(out,key=lambda z:z[0])))
    q=obs(R[1])['observations.json'];F=defaultdict(lambda:defaultdict(set))
    for g in q['pages']:
        b=bytes.fromhex(g)
        if zlib.crc32(b[:-4])!=int.from_bytes(b[-4:],'little'):continue
        F[b[:4],b[5]][b[4]].add(b[6:-4])
    G={}
    for (i,n),m in F.items():
        if len(m)<n:continue
        for c in itertools.product(*[m[k] for k in range(n)]):
            b=b''.join(c)
            if len(b)==38 and zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'little') and hashlib.blake2s(b[:22],digest_size=12).digest()==b[22:34]:G[b[22:34]]=b
    d=bytes.fromhex(q['terminal']);m=b''
    while d!=bytes(12):b=G[d];m=b[14:22]+m;d=b[2:14]
    print(len(G),m,sha(m)==q['answer_sha256']);a.append(m.decode())


def stage22(R, a):
    q=obs(R[0])['observations.json'];C=q['constraints'];N={x for c in C for x in c[:2]};print(len(N))
    while 1:
        random.shuffle(C);pos={min(N):0};ch=True
        while ch:
            ch=False
            for u,v,d in C:
                if u in pos and v not in pos:pos[v]=pos[u]+d;ch=True
                elif v in pos and u not in pos:pos[u]=pos[v]-d;ch=True
        if sum(pos[v]-pos[u]!=d for u,v,d in C)==6:break
    o=sorted(N,key=pos.get)
    for w in(o,o[::-1]):
        if sha(J(w))==q['answer_sha256']:a.append(J(w));print('ok')
    q=obs(R[1])['observations.json'];W=q['width'];I=[None]*(W*len(q['rows']))
    for y,p,m in q['rows']:
        r=[v^m^17 for v in p]
        if y&1:r=r[::-1]
        I[y*W:y*W+W]=r
    m=''.join(q['alphabet'][I[i]&31] for i in q['indices']);print(m,sha(m)==q['answer_sha256']);a.append(m)


def stage23(R, a):
    q=obs(R[0])['samples.json'];p=1000003;res=None
    for i,j in itertools.combinations(range(6),2):
        X=[([1]+r['features']+[r['features'][i]*r['features'][j]],r['output'],r['id']) for r in q['rows']]
        for _ in range(600):
            s=random.sample(X,8);z=solvemod([x[0] for x in s],[x[1] for x in s],p)
            if not z:continue
            z=[v-p if v>p//2 else v for v in z]
            if max(map(abs,z))>q['bound'] or not z[-1]:continue
            bad=[x[2] for x in X if sum(u*v for u,v in zip(z,x[0]))!=x[1]]
            if len(bad)==q['corrupt_rows']:res=f"{i},{j}|{J(z)}|{J(sorted(bad))}";break
        if res:break
    print(res);a.append(res)
    o=obs(R[1]);rc=o['relative-control.json'];br=o['beacon-ranges.json']
    Ms=[(p_,s) for p_ in itertools.permutations(range(3)) for s in itertools.product((1,-1),repeat=3)]
    ap=lambda T,l:tuple(T[1]*T[0][1][k]*l[T[0][0][k]]+T[2][k] for k in range(3))
    TF={'F0':(((0,1,2),(1,1,1)),1,(0,0,0))};prs=sorted({(t['a'],t['b']) for t in rc['ties']});print(prs)
    while len(TF)<5:
        for x,y in prs:
            for u,v,ku,kv in((x,y,'a_local','b_local'),(y,x,'b_local','a_local')):
                if u in TF and v not in TF:
                    C=Counter()
                    for t in rc['ties']:
                        if (t['a'],t['b'])!=(x,y):continue
                        g=ap(TF[u],t[ku])
                        for M in Ms:
                            for s in rc['scales']:
                                w=ap((M,s,(0,0,0)),t[kv]);C[M,s,tuple(g[k]-w[k] for k in range(3))]+=1
                    print(u,v,C.most_common(2));TF[v]=C.most_common(1)[0][0]
    bad=[t['id'] for t in rc['ties'] if ap(TF[t['a']],t['a_local'])!=ap(TF[t['b']],t['b_local'])];print(len(bad),Counter((t['a'],t['b']) for t in rc['ties'] if t['id'] in bad))
    S=[(ap(TF[s['frame']],s['local']),s['squared_range'],s['id']) for s in br['stations']];seen={}
    for c in itertools.combinations(S,4):
        (x0,r0,_)=c[0];A=np.array([[2*(x[k]-x0[k]) for k in range(3)] for x,_,_ in c[1:]],float);b=np.array([r0-r+sum(v*v for v in x)-sum(v*v for v in x0) for x,r,_ in c[1:]],float)
        if abs(np.linalg.det(A))<1:continue
        z=np.linalg.solve(A,b)
        if abs(z).max()>1e5:continue
        P=tuple(int(round(v)) for v in z)
        if P not in seen:seen[P]=[i for x,r,i in S if sum((u-v)**2 for u,v in zip(P,x))!=r]
    g=sorted(seen.items(),key=lambda k:len(k[1]))[:3];print([(k,35-len(v)) for k,v in g])
    P,b=next(z for z in g if 35-len(z[1])==17 and max(map(abs,z[0]))<=1500);a.append(f"{J(P)}|{J(sorted(bad))}|{J(sorted(b))}")


def stage24(R, a):
    o=obs(R[0]);c=o['receiver-card.json']
    def wav(n):
        b=base64.b64decode(o[n]['base64']);print(struct.unpack('<HHIIHH',b[20:36]),b[36:40]);x=np.frombuffer(b[44:],'<i2').reshape(-1,2).astype(float);return x[:,0]-x[:,1],struct.unpack('<I',b[24:28])[0]
    P,fs=wav('pilot.wav');nz=np.flatnonzero(P);g=np.flatnonzero(np.diff(nz)>20);st=[nz[0]]+[nz[i+1] for i in g];en=[nz[i] for i in g]+[nz[-1]];L=[int(e-s+1) for s,e in zip(st,en)];print(st,en,L)
    ratio=sum(L[:2])/1440;print(ratio,L[0]/640,L[1]/800)
    X,fs=wav('receiver.wav');n=len(X);print(n);A=c['alphabet'];lo,hi=c['low_nominal_hz'],c['high_nominal_hz']
    np.set_printoptions(suppress=True)
    nzz=np.flatnonzero(X);print(nzz[0],nzz[-1])
    def run(rt,verbose=0):
        t=np.arange(n);cum={f:np.concatenate([[0],np.cumsum(X*np.exp(-2j*np.pi*f/rt*t/fs))]) for f in lo+hi};best=[]
        for first in(0,1):
            D=[c['nominal_pilot_samples'][(i+first)%2]*rt for i in range(61)];E=np.concatenate([[0],np.cumsum(D)])
            for s in range(*c['start_interval']):
                B=np.round(E+s).astype(int)
                if B[-1]>n:continue
                sc=0;w='';mar=9
                for i in range(61):
                    p=[abs(cum[f][B[i+1]]-cum[f][B[i]]) for f in lo];q=[abs(cum[f][B[i+1]]-cum[f][B[i]]) for f in hi]
                    sc+=max(p)+max(q);w+=A[8*int(np.argmax(p))+int(np.argmax(q))]
                best.append((w[:6]==c['sync'],sc,s,first,w))
        best.sort(reverse=True);return best[:3]
    for w in run(ratio):
        m=w[4][6:54];k=0
        for ch in w[4][54:]:k=k*32+A.index(ch)
        print(w,k==zlib.crc32(m.encode()))
        if k==zlib.crc32(m.encode()) and not a:a.append(m)
    q=obs(R[1])['observations.json'];b=base64.b64decode(q['image']);G={}
    for i in range(len(b)):
        if b[i:i+3]==b'\x9d\x53\x52' and i+26<len(b):
            l=b[i+25];r=b[i+3:i+26+l+20];h=r[:23+l];d=r[23+l:39+l]
            if len(r)==43+l and zlib.crc32(r[:-4])==int.from_bytes(r[-4:],'big') and hashlib.sha256(h).digest()[:16]==d:G[d]=(h[6:22],h[23:])
    d=bytes.fromhex(q['terminal']);m=b''
    while d!=bytes(16):d,x=G[d];m=x+m
    print(len(G),m,sha(m)==q['answer_sha256']);a.append(m.decode())


def stage25(R, a):
    q=obs(R[0])['job-shop.json'];JB=q['jobs'];n=len(JB)
    @lru_cache(None)
    def f(c,j,m):
        b=10**9
        for i in range(n):
            if c[i]<3:b=min(b,f(*nx(c,j,m,i)))
        return b if b<10**9 else max(j)
    def nx(c,j,m,i):
        k,d=JB[i][c[i]];t=max(j[i],m[k])+d;r=lambda v,x,y:v[:x]+(y,)+v[x+1:]
        return r(c,i,c[i]+1),r(j,i,t),r(m,k,t)
    s=((0,)*n,(0,)*n,(0,)*q['machines']);T=f(*s);w=[]
    while len(w)<sum(map(len,JB)):
        i=next(i for i in range(n) if s[0][i]<3 and f(*nx(*s,i))==T);w.append(i);s=nx(*s,i)
    a.append(f"{T}|{J(w)}")
    q=obs(R[1])['observations.json'];G=defaultdict(list)
    for r in q['rows']:G[r[0]].append(r)
    m=b''
    for k in sorted(G):
        g=G[k];key,pv,cr=g[0][1],g[0][2],g[0][4];found=set()
        for c in itertools.product(*[sorted({r[3][i] for r in g},key=lambda v:-sum(r[3][i]==v for r in g)) for i in range(8)]):
            p=pv;o=[]
            for v in c:p=v^p^key;o.append(p)
            if zlib.crc32(bytes(o))==cr:found.add(bytes(o));break
        m+=found.pop()
    print(m,sha(m)==q['answer_sha256']);a.append(m.decode())


def stage26(R, a):
    q=obs(R[0])['alignment.json'];A=q['first'];B=q['second'];n=len(A);m=len(B);F=[[(0,'')]*(m+1) for _ in range(n+1)]
    for i in range(n,-1,-1):
        for j in range(m,-1,-1):
            c=[]
            if i<n:x=F[i+1][j];c.append((x[0]+q['deletion'][A[i]],'D'+x[1]))
            if j<m:x=F[i][j+1];c.append((x[0]+q['insertion'][B[j]],'I'+x[1]))
            if i<n and j<m:x=F[i+1][j+1];c.append((x[0]+q['substitution'][A[i]][B[j]],'M'+x[1]))
            if c:F[i][j]=min(c)
    a.append('%d|%s'%F[0][0])
    q=obs(R[1])['itinerary.json'];C=q['costs'];n=15;pre=[0]*n
    for x,y in q['precedence']:pre[y]|=1<<x
    @lru_cache(None)
    def f(u,m):
        if m==(1<<n)-1:return (0,()) if u==n-1 else (10**9,())
        b=(10**9,())
        for v in range(n):
            if m>>v&1 or C[u][v] is None or pre[v]&~m:continue
            if v==n-1 and m|1<<v!=(1<<n)-1:continue
            r=f(v,m|1<<v);b=min(b,(r[0]+C[u][v],(v,)+r[1]))
        return b
    r=f(0,1);a.append(f"{r[0]}|{J((0,)+r[1])}")


def stage27(R, a):
    q=obs(R[0])['chronology.json'];m=cp_model.CpModel();V={e:m.NewIntVar(0,23,e) for e in q['events']};m.AddAllDifferent(V.values())
    for x,y in q['precedence']:m.Add(V[x]<V[y])
    for g in q['groups']:
        s=sorted(g['members']);m.Add(sum(V[e] for e in s)==g['slot_sum']);m.Add(sum((i+1)*V[e] for i,e in enumerate(s))==g['weighted'])
    class C(cp_model.CpSolverSolutionCallback):
        n=0
        def on_solution_callback(s):
            s.n+=1;w=J(sorted(V,key=lambda e:s.Value(V[e])))
            if zlib.crc32(w.encode())==q['order_crc32']:a.append(w);s.StopSearch()
    s=cp_model.CpSolver();s.parameters.enumerate_all_solutions=True;c=C();print(s.StatusName(s.Solve(m,c)),c.n)
    q=obs(R[1])['observations.json'];pm=[];mk=0;P=q['probes'];sc=[]
    for j in range(32):
        b=max((sum((x>>i&1)^(y>>j&1)==z for x,y in P),i,z) for i in range(32) for z in(0,1));sc.append(b[0]);pm.append(b[1]);mk|=b[2]<<j
    print(sc,sorted(pm)==list(range(32)));w=b''
    for t in q['target']:
        t^=mk;w+=sum((t>>j&1)<<pm[j] for j in range(32)).to_bytes(4,'little')
    print(w,sha(w)==q['answer_sha256']);a.append(w.decode())


def stage28(R, a):
    q=obs(R[0])['observations.json'];pm=[];Smap=defaultdict(Counter)
    for j in range(7):
        b=[]
        for i in range(7):
            C=defaultdict(Counter)
            for x,y in q['probes']:
                for k in range(0,len(x),7):C[x[k+i]][y[k+j]]+=1
            b.append((sum(c.most_common(1)[0][1] for c in C.values()),i,C))
        b.sort(key=lambda z:-z[0]);print([z[:2] for z in b[:2]]);pm.append(b[0][1])
        for x,c in b[0][2].items():Smap[x]+=c
    I={c.most_common(1)[0][0]:x for x,c in Smap.items()};print(len(I),len(Smap));t=q['target'];w=''
    for k in range(0,len(t),7):
        r=['?']*7
        for j in range(7):r[pm[j]]=I[t[k+j]]
        w+=''.join(r)
    w=w[:q['length']];print(w,sha(w)==q['answer_sha256']);a.append(w)
    o=obs(R[1]);card=o['archive-card.json'];cal=o['codec-calibration.json'];T=[None]*95
    for r in cal['witnesses']:T[r['index']]=Counter(r['observations']).most_common(1)[0][0]
    assert len(set(T))==95;G=defaultdict(set)
    for n,x in o.items():
        if not n.endswith('.dat'):continue
        b=base64.b64decode(x['base64']);crc,size,prev=struct.unpack('>IHB',b[:7]);s=b[7:];M=T[:];out=[]
        try:
            for i in range(0,len(s),2):
                assert s[i]
                for _ in range(s[i]):v=M.pop(s[i+1]);M.insert(0,v);out.append(v)
            assert len(out)==size
        except Exception as e:continue
        # inverse bwt
        order=sorted(range(size),key=lambda i:out[i])
        for r in range(size):
            k=r;p=[]
            for _ in range(size):k=order[k];p.append(out[k])
            p=bytes(p)
            if zlib.crc32(p)==crc and p[2:3]==b'|':G[int(p[:2])].add((p,crc,prev));break
    print({k:len(v) for k,v in sorted(G.items())})
    sol=[]
    def go(i,pr,m):
        if i<0:sol.append(m);return
        for p,c,pv in G[i]:
            if (i==card['parts']-1 and c==card['terminal_crc32']) or (i<card['parts']-1 and c&255==pr):go(i-1,pv,[p]+m)
    go(card['parts']-1,None,[]);print(len(sol))
    for m in sol:
        w=b''.join(p[3:] for p in m);f=b''.join(m);print(m[0],[sha(z)==card['archive_sha256'] for z in(w,f)])
        if sha(w)==card['archive_sha256'] or sha(f)==card['archive_sha256']:a.append(w.decode())


def stage29(R, a):
    q=obs(R[0])['network.json'];n=25;P=bus([x if isinstance(x,list) else (x['canonical'],x['exported']) for x in q['label_calibration']]);assert sorted(P)==list(range(n))
    p=1000003;T=q['probe_tests'];adj=[None]*n
    for j in range(n):
        while 1:
            s=random.sample(T,n);z=solvemod([t['probe'] for t in s],[t['measured'][j] for t in s],p)
            if z and set(z)<={0,1}:
                e=sum(sum(u*v for u,v in zip(z,t['probe']))!=t['measured'][j] for t in T)
                if e<=q['max_corrupt_per_channel']:adj[P[j]]=z;break
    assert all(adj[i][j]==adj[j][i] and not adj[i][i] for i in range(n) for j in range(n))
    N=q['nodes'];a.append(','.join(f'{N[i]}>{N[j]}' for i in range(n) for j in range(i+1,n) if adj[i][j])+'|'+J(P))
    q=obs(R[1])['logic-samples.json'];mon=[()]+[(i,) for i in range(8)]+[(i,j) for i in range(8) for j in range(i+1,8)]
    F=[sum(all(x>>i&1 for i in m)<<k for k,m in enumerate(mon)) for x in range(256)];out=[0]*256
    for b in range(8):
        best=(999,)
        for _ in range(3000):
            S=random.sample(q['examples'],60);piv={}
            for x,y in S:
                r=F[x]|(y>>b&1)<<37
                for k,v in piv.items():
                    if r>>k&1:r^=v
                lo=r&(1<<37)-1
                if not lo:
                    if r:break
                    continue
                k=lo.bit_length()-1
                for t in piv:
                    if piv[t]>>k&1:piv[t]^=r
                piv[k]=r
                if len(piv)==37:break
            if len(piv)<37:continue
            c=sum((v>>37)<<k for k,v in piv.items());e=sum((bin(F[x]&c).count('1')^(y>>b))&1 for x,y in q['examples'])
            if e<best[0]:best=(e,c)
        print(b,best)
        for x in range(256):out[x]|=(bin(F[x]&best[1]).count('1')&1)<<b
    print(len(set(out)));m=bytes(out.index(c) for c in q['ciphertext']);print(m,zlib.crc32(m)==q['crc32']);a.append(m.decode()+'|'+bytes(out).hex())


def stage30(R, a):
    q=obs(R[0])['observations.json'];T={(s,o):(i,n) for s,i,o,n in q['probes']};print(len(T));s=0;w=''
    for o in q['target']:i,s=T[s,o];w+=str(i)
    print(sha(w)==q['answer_sha256']);a.append(w)
    o=obs(R[1]);L=o['left-register.json']['records'];r=o['right-register.json'];ax=[]
    for j in range(5):
        b=max((n,i,sg,of) for i in range(5) for sg in(1,-1) for of,n in Counter(y[j]-sg*x[i] for x,y in r['calibration']).most_common(1));print(b);ax.append(b[1:])
    M={}
    for l in L:
        im=[sg*l['signature'][i]+of for i,sg,of in ax];h=[x['id'] for x in r['records'] if sum(u==v for u,v in zip(im,x['signature']))>=4];assert len(h)==1,h;M[l['id']]=h[0]
    print(len(set(M.values())));a.append(','.join(f'{k}:{M[k]}' for k in sorted(M)))


def stage31(R, a):
    q=obs(R[0])['observations.json'];P=q['probes'];W=q['width'];n=len(P)
    X=[sum((x>>i&1)<<k for k,(x,y) in enumerate(P)) for i in range(W)];Y=[sum((y>>i&1)<<k for k,(x,y) in enumerate(P)) for i in range(W)]
    F=[];B=[]
    def red(v,t):
        for p,(b,bt) in B:
            if v>>p&1:v^=b;t^=bt
        return v,t
    def add(v,t):
        v,t=red(v,t)
        if v:B.append((v.bit_length()-1,(v,t)))
    add((1<<n)-1,1<<W)
    for i in range(W):
        y=Y[i]^X[i];got=[]
        if i<2:
            r,t=red(y,0);assert not r;got=[(t,None)]
        else:
            r0,t0=red(y,0)
            for u,v in itertools.combinations(range(i),2):
                r,t=red(X[u]&X[v],0)
                if r==r0:got.append((t^t0,(u,v)))
        if len(got)!=1:print(i,len(got))
        F.append(got[0]);add(X[i],1<<i)
    w=b''
    for y in q['target']:
        x=0
        for i in range(W):
            t,pr=F[i];b=(y>>i&1)^(t>>W&1)^(bin(t&x&((1<<W)-1)).count('1')&1)
            if pr:b^=(x>>pr[0]&1)&(x>>pr[1]&1)
            x|=b<<i
        w+=x.to_bytes(3,'little')
    w=w.rstrip(b'\0');print(w,sha(w)==q['answer_sha256']);a.append(w.decode())
    q=obs(R[1])['loom.json'];W=q['width'];mk=(1<<W)-1
    rr=lambda v,r:(v>>r|v<<(W-r))&mk if r else v
    def Fn(b,rule):
        l=(b<<1|b>>(W-1))&mk;r=(b>>1|b<<(W-1))&mk;o=0
        for k in range(8):
            if rule>>k&1:o|=(l if k&4 else ~l)&(b if k&2 else ~b)&(r if k&1 else ~r)
        return o&mk
    def fw(A,B,s,rule):
        for _ in range(s):A,B=B,A^Fn(B,rule)
        return A,B
    H=[]
    for rule in range(256):
        c=q['calibration'];res=[(fw(*z['initial'],z['steps'],rule),z['exported']) for z in c]
        for r in range(W):
            if all([rr(A,r),rr(B,r)]==e for (A,B),e in res):H.append((rule,r))
    print(H,sorted({z['steps'] for z in q['calibration']}));rule,r=H[0]
    A,B=[rr(v,(W-r)%W) for v in q['exported_terminal']]
    for _ in range(q['main_steps']):A,B=B^Fn(A,rule),A
    a.append(f"{rule},{(W-r)%W},{A},{B}")


def stage32(R, a):
    o=obs(R[0]);g=lambda n:np.frombuffer(base64.b64decode(o[n]['base64']),'<i2').astype(float);c=o['receiver.json'];pl=g('pilot.i16');x=g('capture.i16')
    s=np.sign(pl);ed=np.flatnonzero(np.diff(s))+1;rl=np.diff(np.concatenate([[0],ed,[len(s)]]));b=int(rl.min());ex=[i+1 for i,v in enumerate(rl) if v>b];print(b,ex,len(x));p=ex[0]
    n=c['payload_bytes']*2*7;ns=len(c['sync']);N=(n+ns)*31;L=np.array([b+(i%p==0) for i in range(1,N+1)]);E=np.concatenate([[0],np.cumsum(L)]);print(E[-1])
    cs=np.concatenate([[0],np.cumsum(x)]);sy=np.array([1 if v=='1' else -1 for v in c['sync']]);res=[]
    for ci,code in enumerate(c['chip_candidates']):
        code=np.array(code);
        for st in range(c['start_interval'][0],c['start_interval'][1]+1):
            if st+E[-1]>len(x):break
            e=E[:ns*31+1]+st;ch=(cs[e[1:]]-cs[e[:-1]]).reshape(ns,31)@code;res.append((abs(ch@sy),ci,st))
    res.sort(reverse=True);print(res[:6]);enc=lambda v:(lambda d:[d[0]^d[1]^d[3],d[0]^d[2]^d[3],d[0],d[1]^d[2]^d[3],d[1],d[2],d[3]])([v>>3&1,v>>2&1,v>>1&1,v&1])
    for _,ci,st in res[:8]:
        e=E+st;ch=(cs[e[1:]]-cs[e[:-1]]).reshape(-1,31)@np.array(c['chip_candidates'][ci]);pol=np.sign(ch[:ns]@sy);bt=(ch*pol>0).astype(int)
        W=bt[ns:].reshape(7,-1).T;ni=[min(range(16),key=lambda v:sum(u!=w for u,w in zip(enc(v),r))) for r in W];m=bytes(ni[i]<<4|ni[i+1] for i in range(0,len(ni),2));ok=zlib.crc32(m[:-4])==int.from_bytes(m[-4:],'big');print(ci,st,m,ok)
        if ok and not a:a.append(m[:-4].decode())
    q=obs(R[1])['observations.json'];Pk={u:v for u,v,w in q['probes']};Pk1={u:w for u,v,w in q['probes']};inv={Pk1[u]:Pk[u] for u in Pk}
    w=J(inv[t] for t in q['target']);print(sha(w)==q['answer_sha256']);a.append(w)


def stage33(R, a):
    q=obs(R[0])['partition.json'];best=None;Q=[(sum(1<<v for v in z['vertices']),z['left_count']) for z in q['quotas']]
    for c in itertools.combinations(range(1,22),10):
        m=1|sum(1<<v for v in c)
        if any(bin(m&s).count('1')!=k for s,k in Q):continue
        w=sum(e[2] for e in q['edges'] if (m>>e[0]^m>>e[1])&1);k=(w,(0,)+c)
        if best is None or k<best:best=k
    a.append(f"{best[0]}|{J(best[1])}")
    q=obs(R[1])['observations.json'];X=dict(q['lane_calibration']);print(Counter(p[0] for p in q['packets']),Counter(p[1] for p in q['packets']))
    for s,l in((0,1),(1,0)):
        G=defaultdict(list)
        for p in q['packets']:G[p[s]].append((X.get(p[l],0),p[2]))
        w=b''
        try:
            for k in sorted(G):
                z=solvemod([[pow(x,i,257) for i in range(6)] for x,_ in G[k][:6]],[y for _,y in G[k][:6]],257);w+=bytes(z)
        except Exception as e:continue
        w=w.rstrip(b'\0');print(w,sha(w)==q['answer_sha256'])
        if sha(w)==q['answer_sha256']:a.append(w.decode())


def stage34(R, a):
    o=obs(R[0]);H=o['headers.json'];F={}
    for m in('amber','obsidian'):
        c=Counter(z['trusted']-z['raw'] for z in H['clock_calibration'] if z['medium']==m).most_common(2);print(m,c);F[m]=[(f['raw_time']+c[0][0],f['fragment']) for f in o[m+'.json']['fragments']]
    V={}
    for h in H['headers']:
        A=[f for t,f in F['amber'] if abs(t-h['time'])<=2];B=[f for t,f in F['obsidian'] if abs(t-h['time'])<=2]
        for x in A:
            for y in B:
                if sha(f"{h['id']}|{h['sequence']}|{h['time']}|{x+y}|{h['parent']}")==h['digest']:V.setdefault(h['digest'],[]).append((h,x+y))
    print(len(V),max(map(len,V.values())))
    d=H['terminal'];ch=[]
    while d!=H['genesis']:h,p=V[d][0];ch.append((h,p));d=h['parent']
    ch=ch[::-1];print([h['sequence'] for h,_ in ch]==list(range(42)))
    a.append(J(h['id'] for h,_ in ch)+'|'+sha(''.join(p for _,p in ch)))
    q=obs(R[1])['observations.json'];p=257;A,b,bad=fitlin([x for x,_ in q['probes']],[y for _,y in q['probes']],p,5)
    w=b''.join(bytes(solvemod(A,[(u-v)%p for u,v in zip(y,b)],p)) for y in q['target']).rstrip(b'\0');print(w,sha(w)==q['answer_sha256']);a.append(w.decode())


def stage35(R, a):
    q=obs(R[0])['observations.json'];m=[];r=[]
    for p,s,P,A,B,t,c in q['rows']:
        z=[v for v in range(p) if (v*v-s*v+P)%p==0 and (A*v*v+B*v-t)%p==0 and (v**3+3*v+5-c)%p==0];print(p,z);m.append(p);r.append(z[0])
    x=str(int(crt(m,r)[0]));print(sha(x)==q['answer_sha256']);a.append(x)
    c=obs(R[1])['parallel-corpus.json'];N=defaultdict(Counter);V=defaultdict(Counter);TT=defaultdict(Counter)
    def split(u):
        w=u.split();s=o=v=None
        for i,x in enumerate(w):
            if x[-2:] in('um','es','ak') and not x.startswith(('qu','za')):v=x
            elif x.startswith('qu'):s=x[2:]
            elif x.startswith('za'):o=x[2:]
        assert s and o and v,u;return s,o,v
    for e in c['examples']:
        s,o,v=split(e['utterance']);g=e['gloss'];N[s][g[0],g[1]]+=1;N[o][g[3],g[4]]+=1;V[v[:-2]][g[2]]+=1;TT[v[-2:]][g[5]]+=1
    print(dict(TT));top=lambda C:[k for k in C.most_common() if '?' not in k[0]]
    for k,C in N.items():
        if len(top(C))!=1:print('amb',k,C)
    print({k:C.most_common(2) for k,C in V.items()})
    out=[]
    for u in c['queries']:
        s,o,v=split(u)
        ns=top(N[s])[0][0];no=top(N[o])[0][0];out.append('-'.join([*ns,top(V[v[:-2]])[0][0],*no,TT[v[-2:]].most_common(1)[0][0]]))
    a.append('|'.join(out))


def stage36(R, a):
    o=obs(R[0]);q=o['short-reads.json'];Br=o['paired-reads.json']['bridges'];k=q['k'];N=q['length'];tr=str.maketrans('ACGT','TGCA');rc=lambda s:s.translate(tr)[::-1];cn=lambda s:min(s,rc(s))
    C=Counter(cn(r) for r in q['reads']);M={s:int(c/6+.5) for s,c in C.items() if int(c/6+.5)};print(len(M),sum(M.values()),Counter(M.values()))
    B=[];
    for b in Br:B.append(((b['left'],b['right']),(rc(b['right']),rc(b['left'])),b['start_distance']))
    sols=set();anc=q['anchor'];cnt=0
    def check(s):
        e=s+s[:200]
        return all(any(e.startswith(l,i) and e.startswith(r,(i+d)%N) for l,r in(p1,p2) for i in range(N)) for p1,p2,d in B)
    def walk(s,M):
        nonlocal cnt
        st=[(s,M)]
        while st:
            s,M=st.pop()
            while 1:
                if len(s)==N+k-1:
                    if s[:k-1]==s[N:]:
                        cnt+=1
                        if check(s[:N]):sols.add(s[:N])
                    break
                nx=[c for c in 'ACGT' if M.get(cn(s[1-k:]+c),0)>0]
                if not nx:break
                for c in nx[1:]:
                    m=dict(M);m[cn(s[1-k:]+c)]-=1;st.append((s+c,m))
                M[cn(s[1-k:]+nx[0])]-=1;s+=nx[0]
    m=dict(M);m[cn(anc)]-=1;walk(anc,m);print(cnt,len(sols));a.append(min(sols))
    q=obs(R[1])['sensor.json'];g=lambda t:np.arange(t[0],t[1]+1)
    X0,V0,D=[z.ravel() for z in np.meshgrid(g(q['initial_x_bounds']),g(q['initial_v_bounds']),g(q['divisors']) if len(q['divisors'])==2 else np.array(q['divisors']),indexing='ij')]
    x,v=X0.copy(),V0.copy()
    for i in q['impulses']:v=v+i-x//D;x=x+v
    ok=(x==q['final_position'])&(v>=q['final_velocity_bounds'][0])&(v<=q['final_velocity_bounds'][1]);print(ok.sum());res=[]
    for x0,v0,d,fv in zip(X0[ok],V0[ok],D[ok],v[ok]):
        x0,v0,d=int(x0),int(v0),int(d);x_,v_=x0,v0;H=[]
        for i in q['impulses']:v_+=i-x_//d;x_+=v_;H.append(x_)
        for kk in range(q['clock_shifts'][0],q['clock_shifts'][1]+1):
            for gn in q['gain_options']:
                c=Counter(r['sensor']-gn*H[r['tick']+kk] for r in q['readings'] if 0<=r['tick']+kk<len(H));b,n=c.most_common(1)[0]
                if n>=len(q['readings'])-6-3:res.append((n,x0,v0,d,int(fv),kk,gn,b,sorted(r['tick'] for r in q['readings'] if not(0<=r['tick']+kk<len(H)) or r['sensor']-gn*H[r['tick']+kk]!=b)))
    res.sort(reverse=True);print(res[:3]);r=res[0];assert len(r[8])==6;a.append(J(r[1:8])+'|'+J(r[8]))


def stage37(R, a):
    q=obs(R[0])['observations.json'];B=q['bases']
    def dg(x):
        r=[]
        for b in B:r.append(x%b);x//=b
        return r
    P=bus([(dg(x),e) for x,e in q['probes']]);d=[0]*11
    for j,v in enumerate(q['target']):d[P[j]]=v
    x=0
    for b,v in zip(B[::-1],d[::-1]):x=x*b+v
    print(sha(str(x))==q['answer_sha256']);a.append(str(x))
    q=obs(R[1])['observations.json'];W=q['weights'];n=len(W);h=n//2
    def en(r):
        L=[(0,0,0,0)]
        for i in r:L+=[(c+1,s+W[i],k+(i+1)**3,m|1<<i) for c,s,k,m in L]
        return L
    D={}
    for c,s,k,m in en(range(h)):D.setdefault((c,s,k),[]).append(m)
    for c,s,k,m in en(range(h,n)):
        for u in D.get((15-c,q['sum']-s,q['check']-k),[]):
            w=J(i for i in range(n) if (u|m)>>i&1);print(w,sha(w)==q['answer_sha256'])
            if sha(w)==q['answer_sha256']:a.append(w)


def stage38(R, a):
    q=obs(R[0])['tracks.json'];x0,y0=q['anchored_position'];V=range(q['velocity_bounds'][0],q['velocity_bounds'][1]+1);A=range(q['acceleration_bounds'][0],q['acceleration_bounds'][1]+1)
    F=[(f['tick'],{tuple(p) for p in f['points']}) for f in q['frames']];ps=lambda s,v,c,t:s+v*t+c*t*(t-1)//2;sol=[]
    for vx,ax,vy,ay in itertools.product(V,A,V,A):
        if all((ps(x0,vx,ax,t),ps(y0,vy,ay,t)) in S for t,S in F[::-1]):sol.append((vx,vy,ax,ay))
    print(sol);vx,vy,ax,ay=sol[0];a.append(J([x0,y0,vx,vy,ax,ay])+'|'+';'.join(f'{ps(x0,vx,ax,t)},{ps(y0,vy,ay,t)}' for t,_ in sorted(F,key=lambda f:f[0])))
    o=obs(R[1]);c=o['rack-card.json'];p=c['field'];G=defaultdict(list)
    for k,x in o.items():
        if k.endswith('.bin'):b=base64.b64decode(x['base64']);G[b[:10]].append((b[10],struct.unpack('>20H',b[11:]),k[7:-4]))
    print({k:len(v) for k,v in G.items()});bad=[];ch={}
    for g,S in G.items():
        ok=[]
        for ex in itertools.combinations(range(len(S)),2):
            K=[s for i,s in enumerate(S) if i not in ex];C=[]
            for col in range(20):
                z=solvemod([[pow(s[0],i,p) for i in range(8)] for s in K[:8]],[s[1][col] for s in K[:8]],p)
                if any(polyval(z,s[0],p)!=s[1][col] for s in K):break
                C.append(z)
            else:ok.append((ex,C))
        assert len(ok)==1;ex,C=ok[0];bad+=[S[i][2] for i in ex];f=bytes(C[j][i] for i in range(8) for j in range(20));l=f[1];assert zlib.crc32(f[:2+l])==int.from_bytes(f[2+l:6+l],'big');ch[f[0]]=f[2:2+l].decode()
    print(sorted(ch));a.append(''.join(ch[i] for i in sorted(ch))+'|'+J(sorted(bad)))


def stage39(R, a):
    q=obs(R[0])['observations.json'];p=257;P=q['probes']
    def ap(m,x):
        A,B,C,D=m
        if x==p:return A*pow(C,-1,p)%p if C else p
        d=(C*x+D)%p;return (A*x+B)*pow(d,-1,p)%p if d else p
    def fit(t):
        # D=1: Ax+B - y(Cx+1)=0
        z=solvemod([[x,1,-x*y%p] for x,y in t],[y for x,y in t],p);return z+[1] if z else None
    for t in itertools.combinations([z for z in P if 257 not in z],3):
        m=fit(t)
        if m and sum(ap(m,x)!=y for x,y in P)==9:break
    print(m);inv={ap(m,x):x for x in range(258)};w=bytes(inv[t] for t in q['target']);print(w,sha(w)==q['answer_sha256']);a.append(w.decode())
    q=obs(R[1])['binary-calibration.json'];n=20;T=q['traces'];X=[x|1<<n for x,_ in T];M=[]
    for b in range(n):c,bad=gf2fit(X,[y>>b&1 for _,y in T],n+1,q['max_faults_per_output_bit']);M.append(c)
    out=[]
    for y in q['capture']:
        x=gf2solve([(M[b]&(1<<n)-1)|((y>>b&1)^(M[b]>>n))<<n for b in range(n)],n);out.append('%05x'%x)
    a.append(','.join(out))


def stage40(R, a):
    o=obs(R[0]);c=o['terminal-card.json'];g=lambda n:np.frombuffer(base64.b64decode(o[n]['base64'])[44:],'<i2').astype(float)
    T=g('training.wav');X=g('recording.wav');fs=8000;F=c['nominal_frequency_candidates'];ts=c['training_symbols'];D=len(T)//len(ts);rt=D/c['nominal_training_samples'];print(D,rt,len(X));book={}
    t=np.arange(D)
    for i,s in enumerate(ts):
        w=T[i*D:(i+1)*D]*np.hanning(D);m=[abs((w*np.exp(-2j*np.pi*f/rt/fs*t)).sum()) for f in F];k=np.argsort(m)[::-1];book[s]=tuple(sorted((F[k[0]],F[k[1]])))
        if m[k[1]]<2*m[k[2]]:print('weak',s,[(F[z],round(m[z])) for z in k[:4]])
    print(len(set(book.values())),book)
    n=len(X);tt=np.arange(n);cum={f:np.concatenate([[0],np.cumsum(X*np.exp(-2j*np.pi*f/rt/fs*tt))]) for f in F};A=c['alphabet'];N=6+c['payload_symbols']+7;best=[]
    sy=[book[s] for s in c['sync']]
    for d in c['actual_duration_delta_candidates']:
        for x,y in {(D,D+d),(D+d,D),(D-d,D),(D,D-d)}|({(D-d//2,D+d//2),(D+d//2,D-d//2)} if d%2==0 else set()):
            E=np.concatenate([[0],np.cumsum([(x,y)[i%2] for i in range(N)])])
            for s in range(c['start_interval'][0],c['start_interval'][1]+1):
                if s+E[-1]>n:break
                sc=sum(abs(cum[f][s+E[i+1]]-cum[f][s+E[i]]) for i,p in enumerate(sy) for f in p);best.append((sc,x,y,s))
    best.sort(reverse=True);print(best[:4])
    for sc,x,y,s in best[:300]:
        E=np.concatenate([[0],np.cumsum([(x,y)[i%2] for i in range(N)])])+s;w=''
        for i in range(N):
            m={f:abs(cum[f][E[i+1]]-cum[f][E[i]]) for f in F};w+=max(A,key=lambda z:m[book[z][0]]+m[book[z][1]])
        k=0
        for ch in w[-7:]:k=k*32+A.index(ch)
        if w[:6]==c['sync'] and k==zlib.crc32(w[6:-7].encode()):print(x,y,s,w);a.append(w[6:-7]+'|'+','.join('%d/%d'%book[z] for z in A));break
    q=obs(R[1])['observations.json'];b=q['bins'];n=q['block_samples']
    def pat(v):
        f=np.abs(np.fft.rfft(np.array(v,float)))[b];return frozenset(np.flatnonzero(f>f.max()*.5).tolist()),np.sort(f)[::-1][:3].round()
    P=[pat(q['pilot'][i:i+n]) for i in range(0,len(q['pilot']),n)];print(len({p for p,_ in P}),P[:2]);M={p:s for (p,_),s in zip(P,q['alphabet'])}
    w=''.join(M.get(pat(q['target'][i:i+n])[0],'?') for i in range(0,len(q['target']),n));print(w,sha(w)==q['answer_sha256']);a.append(w)


def stage41(R, a):
    q=obs(R[0])['observations.json'];p=q['p'];P=q['probes'];best=(0,)
    for u,v in itertools.combinations(P,2):
        z=solvemod([[u[0],u[1]],[v[0],v[1]]],[u[2],v[2]],p)
        if z:best=max(best,(sum((z[0]*x+z[1]*y-w)%p==0 for x,y,w in P),z))
    print(best);A,B=best[1];s=q['terminal'];ia=pow(A,-1,p)
    for i in q['inputs'][::-1]:s=(s-B*i)*ia%p
    print(sha(str(s))==q['answer_sha256']);a.append(str(s))
    q=obs(R[1])['damaged-clues.json'];n=q['size']
    def solve(ban):
        m=cp_model.CpModel();X=[[m.NewBoolVar('') for _ in range(n)] for _ in range(n)]
        def line(c,L):
            k=len(c['runs']);m.Add(sum(L)==c['total'])
            if not k:return
            S=[m.NewIntVar(0,n,'') for _ in range(k)];E=[];ln=[]
            for r,s in zip(c['runs'],S):
                l=m.NewIntVar(1,n,'') if r is None else r;ln.append(l);E.append(s+l)
            m.Add(E[-1]<=n);m.Add(sum(ln)==c['total'])
            for i in range(k-1):m.Add(S[i+1]>=E[i]+1)
            co=[[] for _ in range(n)]
            for i in range(k):
                for x in range(n):
                    u=m.NewBoolVar('');v=m.NewBoolVar('');w=m.NewBoolVar('')
                    m.Add(S[i]<=x).OnlyEnforceIf(u);m.Add(S[i]>x).OnlyEnforceIf(u.Not());m.Add(E[i]>x).OnlyEnforceIf(v);m.Add(E[i]<=x).OnlyEnforceIf(v.Not())
                    m.AddBoolAnd([u,v]).OnlyEnforceIf(w);m.AddBoolOr([u.Not(),v.Not(),w]);co[x].append(w)
            for x in range(n):m.Add(sum(co[x])==L[x])
        for i in range(n):line(q['rows'][i],X[i]);line(q['columns'][i],[r[i] for r in X])
        h=n//2
        for k,(y,x) in enumerate(((0,0),(0,h),(h,0),(h,h))):m.Add(sum(X[i][j] for i in range(y,y+h) for j in range(x,x+h))==q['quadrants'][k])
        m.Add(sum(X[i][i] for i in range(n))==q['diagonals'][0]);m.Add(sum(X[i][n-1-i] for i in range(n))==q['diagonals'][1])
        if ban:m.AddBoolOr([X[i//n][i%n].Not() if v=='1' else X[i//n][i%n] for i,v in enumerate(ban)])
        s=cp_model.CpSolver();s.parameters.num_workers=4;s.parameters.max_time_in_seconds=200;st=s.Solve(m);print(s.StatusName(st),s.WallTime());return ''.join(str(s.Value(v)) for r in X for v in r) if st in(2,4) else None
    w=solve(None);print(solve(w));a.append(w)


def stage42(R, a):
    o=obs(R[0]);b=o['balances.json'];c=o['clearing.json'];m=o['merchant.json']
    def dd(L):
        D={}
        for x in L:assert D.setdefault(x['id'],x)==x
        return list(D.values())
    ev,cr,rf=dd(m['events']),dd(c['credits']),dd(m['refunds']);print(len(ev),len(cr),len(rf));off={}
    for t in {x['terminal'] for x in c['clock_calibration']}:off[t],n=Counter(x['raw']-x['trusted'] for x in c['clock_calibration'] if x['terminal']==t).most_common(1)[0];assert n==5
    cv=lambda r,x:(2*c['rates'][r][0]*x+c['rates'][r][1])//(2*c['rates'][r][1])
    P=defaultdict(list);C=defaultdict(list)
    for e in ev:P[e['terminal'],e['auth'],e['rate'],cv(e['rate'],e['minor'])].append((e['time'],e['id'],e))
    for x in cr:C[x['terminal'],x['auth'],x['rate'],x['settled_minor']].append((x['raw_time']-off[x['terminal']],x['id'],x))
    B=Counter(b['opening']);M={};assert set(P)==set(C);col=0
    for k in P:
        p=sorted(P[k],key=lambda z:z[0]);q=sorted(C[k],key=lambda z:z[0]);assert len(p)==len(q)
        if len({z[0] for z in p})<len(p) or len({z[0] for z in q})<len(q):col+=1;print('tie',[(z[0],z[2]['source']) for z in p],[(z[0],z[2]['destination']) for z in q])
        for u,v in zip(p,q):
            assert v[0]-u[0] in(0,1);M[u[1]]=(u[2],v[2]);B[u[2]['source']]-=u[2]['minor'];B[v[2]['destination']]+=v[2]['settled_minor']
    for r in rf:e,x=M[r['payment']];B[e['source']]+=r['minor'];B[x['destination']]-=cv(e['rate'],r['minor'])
    D={k:b['reported_close'][k]-B[k] for k in b['opening'] if b['reported_close'][k]!=B[k]};print(len(D));a.append(','.join(f'{k}:{D[k]}' for k in sorted(D)))
    o=obs(R[1]);c=o['directory-card.json'];V=defaultdict(set)
    for k,x in o.items():
        if not k.endswith('.bin'):continue
        d=base64.b64decode(x['base64'])
        for rev in 'AB':
            if rev=='A':pt,od,ln,crc=struct.unpack('<BBHI',d[:8])
            else:crc,od,pt,ln=struct.unpack('>IBBH',d[:8])
            if ln>len(d)-8 or ln%2:continue
            y=bytes(v^((pt^od*29)&255) for v in d[8:8+ln]);w=b'';z=0;ok=True
            for i in range(0,ln,2):
                n,v=(y[i],y[i+1]) if rev=='A' else (y[i+1],y[i])
                if not n:ok=False;break
                for _ in range(n):z^=v;w+=bytes([z])
            if ok and zlib.crc32(w)==crc:V[crc].add((od,pt,w))
    print(len(V));by=defaultdict(list)
    for crc,s in V.items():
        for od,pt,w in s:by[od,crc&255].append((crc,pt,w))
    sol=[]
    def go(i,crcs,suf):
        for crc,pt,w in crcs:
            if i==0:
                if pt==0 and sha(w+suf)==c['archive_sha256']:sol.append(w+suf)
            else:go(i-1,by[(i-1)%8,pt],w+suf)
    go(c['blocks']-1,[(c['terminal_crc32'],pt,w) for od,pt,w in V[c['terminal_crc32']] if od==(c['blocks']-1)%8],b'')
    print(len(sol));a.append(sol[0].decode())


def stage43(R, a):
    o=obs(R[0]);q=o['compound-lexicon.json'];r=o['long-inscription.json'];C={s:None for s in q['symbols']};ch=True
    while ch:
        ch=False
        for e in q['examples']:
            g,w=e['gloss'],e['encoded'];S=[]
            for i in(2,3,4):
                for j in(2,3,4):
                    t=(w[:i],w[i:i+j],w[i+j:])
                    if 2<=len(t[2])<=4 and all(C[s] is None or x in C[s] for s,x in zip(g,t)) and all((t[u]==t[v])==(g[u]==g[v]) for u,v in((0,1),(0,2),(1,2))):S.append(t)
            for k in range(3):
                n={t[k] for t in S}
                if C[g[k]] is None or n<C[g[k]]:C[g[k]]=n if C[g[k]] is None else n&C[g[k]];ch=True
        F={s:min(c) for s,c in C.items() if c and len(c)==1}
        for s,c in C.items():
            if c and len(c)>1:
                n={x for x in c if not any(x.startswith(y) or y.startswith(x) for y in F.values())}
                if n!=c:C[s]=n;ch=True
    print({k:v for k,v in C.items() if not v or len(v)!=1});D={min(v):k for k,v in C.items()};w=r['encoded'];i=0;m=''
    while i<len(w):
        l=next(l for l in(2,3,4) if w[i:i+l] in D);m+=D[w[i:i+l]];i+=l
    print(len(m)==r['symbol_count'],zlib.crc32(m.encode())==r['crc32']);a.append(m+'|'+J(min(C[s]) for s in q['symbols']))
    q=obs(R[1])['phase-mesh.json'];p=q['modulus'];N=q['nodes'];d={}
    for e in q['readings']:d[e['a'],e['b']]=e['delta'];d[e['b'],e['a']]=-e['delta']%p
    r0,h=q['anchor'];ph={r0:h}
    for v in N:
        if v!=r0:ph[v]=(h+Counter([d[r0,v]]+[(d[r0,k]+d[k,v])%p for k in N if k not in(r0,v)]).most_common(1)[0][0])%p
    for _ in range(5):
        for v in N:
            if v!=r0:ph[v]=Counter((ph[k]+d[k,v])%p for k in N if k!=v).most_common(1)[0][0]
    bad=sorted(e['id'] for e in q['readings'] if (ph[e['b']]-ph[e['a']]-e['delta'])%p);print(len(bad),q['faults']);a.append(J(ph[v] for v in N)+'|'+J(bad))


def stage44(R, a):
    q=obs(R[0])['observations.json'];P=q['probes'];pm=[];mk=0
    for j in range(8):
        b=max((sum((x>>i&1)^(y>>j&1)==z for x,y in P),i,z) for i in range(8) for z in(0,1));print(b,end='');pm.append(b[1]);mk|=b[2]<<j
    assert sorted(pm)==list(range(8))
    def enc(v):
        d=[v>>3&1,v>>2&1,v>>1&1,v&1];return [d[0]^d[1]^d[3],d[0]^d[2]^d[3],d[0],d[1]^d[2]^d[3],d[1],d[2],d[3]]
    ni=[]
    for y in q['channel']:
        y^=mk;x=sum((y>>j&1)<<pm[j] for j in range(8));w=[x>>k&1 for k in range(7)];ni.append(min(range(16),key=lambda v:sum(s!=t for s,t in zip(enc(v),w))))
    for h in(0,1):
        m=bytes((ni[i]<<4|ni[i+1]) if not h else (ni[i+1]<<4|ni[i]) for i in range(0,len(ni),2));print(m)
        if sha(m)==q['answer_sha256']:a.append(m.decode());print('ok')
    q=obs(R[1])['parse.json'];T=q['terminals']
    @lru_cache(None)
    def f(s,i,j):
        if j==i+1:return q['leaf_costs'][s][T[i]],f'{s}({T[i]})'
        b=(10**9,'')
        for p,l,r,c in q['rules']:
            if p==s:
                for k in range(i+1,j):
                    x=f(l,i,k);y=f(r,k,j);b=min(b,(c+x[0]+y[0],f'{s}({x[1]},{y[1]})'))
        return b
    a.append('%d|%s'%f(q['root'],0,len(T)))


def stage45(R, a):
    q=obs(R[0])['observations.json'];G=defaultdict(list);M={}
    for c,x,y in q['tie_points']:G[c].append((x,y))
    for c,P in G.items():
        best=(0,)
        for (x,y),(u,v),(s,t) in itertools.combinations(P,3):
            if len({x,u,s})<3:continue
            d1=Fr(v-y,u-x);A=(Fr(t-v,s-u)-d1)/(s-x)
            if A.denominator!=1 or A<=0:continue
            B=d1-A*(x+u);C=y-A*x*x-B*x
            if B.denominator!=1:continue
            best=max(best,(sum(A*X*X+B*X+C==Y for X,Y in P),A,B,C))
        print(c,len(P),best[0]);M[c]=list(map(int,best[1:]))
    o=[]
    for c,y in q['targets']:
        A,B,C=M[c];h=[x for x in range(100000) if A*x*x+B*x+C==y];assert len(h)==1;o+=h
    print(sha(J(o))==q['answer_sha256']);a.append(J(o))
    q=obs(R[1])['press.json'];W=q['weights'];S=sum(W);t=Fr(int(q['tag_hex'],16),1<<q['denominator_power']);m=''
    for _ in range(q['length']):
        t*=S;c=0
        for ch,w in zip(q['alphabet'],W):
            if t<c+w:m+=ch;t=(t-c)/w;break
            c+=w
    print(m,zlib.crc32(m.encode())==q['crc32']);a.append(m)


def stage46(R, a):
    q=obs(R[0])['inventory.json'];I=q['items'];mn=min(x['class'] for x in I);print(sorted({x['class'] for x in I}))
    v=[x['mass']<<70|x['flux']<<25|1<<5*(x['class']-mn) for x in I];T=q['total_mass']<<70|q['total_flux']<<25|sum(c<<5*i for i,c in enumerate(q['class_counts']))
    def en(L):
        r=[0]
        for x in L:r+=[y+x for y in r]
        return r
    h=len(v)//2;D={s:i for i,s in enumerate(en(v[:h]))};s_=[]
    for i,s in enumerate(en(v[h:])):
        j=D.get(T-s)
        if j is not None:s_.append(sorted(x['id'] for k,x in enumerate(I) if (j|i<<h)>>k&1))
    print(len(s_));a.append(J(s_[0]))
    q=obs(R[1])['clouds.json'];o=[]
    for s in sorted(q['scans'],key=lambda s:s['id']):
        r=[]
        for p in itertools.permutations(range(3)):
            for g in itertools.product((1,-1),repeat=3):
                C=Counter(tuple(G[k]-g[k]*l[p[k]] for k in range(3)) for G in q['global'] for l in s['points']);t,n=C.most_common(1)[0];r.append((n,p,g,t))
        r.sort(reverse=True);print(r[:2]);n,p,g,t=r[0];o.append(f"{s['id']}:{J(p+g+t)}")
    a.append(';'.join(o))


def stage47(R, a):
    q=obs(R[0])['observations.json']
    for hi in(1,0):
        sp=(lambda x:(x>>4,x&15)) if hi else (lambda x:(x&15,x>>4))
        F={};G={};ok=True
        for x,y in q['probes']:
            L,r=sp(x);l,s=sp(y)
            if F.setdefault(r,L^l)!=L^l or G.setdefault(l,r^s)!=r^s:ok=False
        print(hi,ok,len(F),len(G))
        if ok:
            w=b''
            for y in q['target']:l,s=sp(y);r=s^G[l];L=l^F[r];w+=bytes([L<<4|r if hi else r<<4|L])
            print(w,sha(w)==q['answer_sha256']);a.append(w.decode());break
    q=obs(R[1])['budgets.json'];B=q['budgets'];D={(0,0,0):(0,())}
    for it in sorted(q['items'],key=lambda x:x['id']):
        N=dict(D)
        for k,(v,t) in D.items():
            z=tuple(x+y for x,y in zip(k,it['costs']))
            if any(x>y for x,y in zip(z,B)):continue
            c=(v+it['value'],t+(it['id'],));o=N.get(z)
            if o is None or c[0]>o[0] or c[0]==o[0] and c[1]<o[1]:N[z]=c
        D=N
    b=min(D.values(),key=lambda c:(-c[0],c[1]));a.append(f"{b[0]}|{J(b[1])}")


def stage48(R, a):
    q=obs(R[0])['phase-mesh.json'];p=q['modulus'];N=q['nodes'];d={}
    for e in q['readings']:d[e['a'],e['b']]=e['delta'];d[e['b'],e['a']]=-e['delta']%p
    r0,h=q['anchor'];ph={r0:h}
    for v in N:
        if v!=r0:ph[v]=(h+Counter([d[r0,v]]+[(d[r0,k]+d[k,v])%p for k in N if k not in(r0,v)]).most_common(1)[0][0])%p
    for _ in range(5):
        for v in N:
            if v!=r0:ph[v]=Counter((ph[k]+d[k,v])%p for k in N if k!=v).most_common(1)[0][0]
    bad=sorted(e['id'] for e in q['readings'] if (ph[e['b']]-ph[e['a']]-e['delta'])%p);print(len(bad),q['faults']);a.append(J(ph[v] for v in N)+'|'+J(bad))
    q=obs(R[1])['observations.json'];W=q['width'];I=[None]*(W*len(q['rows']))
    for y,p,m in q['rows']:
        r=[v^m^17 for v in p]
        if y&1:r=r[::-1]
        I[y*W:y*W+W]=r
    m=''.join(q['alphabet'][I[i]&31] for i in q['indices']);print(m,sha(m)==q['answer_sha256']);a.append(m)


def stage49(R, a):
    o=obs(R[0]);q=o['capture.json'];k=o['known-experiments.json'];par=lambda x:bin(x).count('1')&1;mk=[]
    for ch in range(3):
        b=[]
        for m in range(1,32):
            e=n=0
            for t in k['training']:
                h=0
                for i,u in enumerate(t['input']):
                    x=h<<1|int(u);h=x&15;e+=par(x&m)!=int(t['output'][3*i+ch]);n+=1
            b+=[(e,m,0),(n-e,m,1)]
        b.sort();print(b[:2],n);mk.append(b[0][1:])
    E=q['encoded'];st={0:(0,'')}
    for i in range(len(E)//3):
        w=[int(v) for v in E[3*i:3*i+3]];n={}
        for h,(d,s) in st.items():
            for u in(0,1):
                x=h<<1|u;c_=d+sum((par(x&m)^po)!=v for (m,po),v in zip(mk,w))
                if x&15 not in n or c_<n[x&15][0]:n[x&15]=(c_,s+str(u))
        st=n
    d,s=st[0];s=s[:-4];b=int(s,2).to_bytes(len(s)//8,'big');print(d,b,zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'big'))
    a.append(b[:-4].decode()+'|'+J(m for m,_ in mk)+'|'+''.join(str(v) for _,v in mk))
    q=obs(R[1])['observations.json'];p=257;P=q['probes']
    def ap(m,x):
        A,B,C,D=m
        if x==p:return A*pow(C,-1,p)%p if C else p
        d=(C*x+D)%p;return (A*x+B)*pow(d,-1,p)%p if d else p
    def fit(t):
        # D=1: Ax+B - y(Cx+1)=0
        z=solvemod([[x,1,-x*y%p] for x,y in t],[y for x,y in t],p);return z+[1] if z else None
    for t in itertools.combinations([z for z in P if 257 not in z],3):
        m=fit(t)
        if m and sum(ap(m,x)!=y for x,y in P)==9:break
    print(m);inv={ap(m,x):x for x in range(258)};w=bytes(inv[t] for t in q['target']);print(w,sha(w)==q['answer_sha256']);a.append(w.decode())


def stage50(R, a):
    o=obs(R[0]);c=o['calibration.json'];A=o['instrument-a.json'];B=o['instrument-b.json'];P=bus([(z['canonical'],z['sensor_b']) for z in c['feature_pairs']]);Qn=c['quantum']
    gb=[(g,b) for g in c['gain_options'] for b in range(c['bias_bounds'][0],c['bias_bounds'][1]+1) if sum((g*z['level']+b)//Qn*Qn!=z['reading'] for z in c['gain_calibration'])==c['gain_faults']];print(gb)
    p=1000003;X=[([1]+r['features'],r['reading']) for r in A['rows']];M={}
    random.seed(1)
    for _ in range(60000):
        s=random.sample(X,9);z=solvemod([x for x,_ in s],[y for _,y in s],p)
        if not z:continue
        z=tuple(v-p if v>p//2 else v for v in z)
        if max(map(abs,z))>27 or z in M:continue
        M[z]=sum(sum(u*v for u,v in zip(z,x))==y for x,y in X);print(z,M[z])
        if len(M)==2:break
    res=[]
    for z in M:
        for g,b in gb:
            bad=[]
            for r in B['rows']:
                f=[0]*8
                for j,v in enumerate(r['features']):f[P[j]]=v
                m=z[0]+sum(u*v for u,v in zip(z[1:],f))
                if (g*m+b)//Qn*Qn!=r['reading']:bad.append(r['id'])
            print(M[z],g,b,len(bad))
            if len(bad)==B['bad_count'] and len(X)-M[z]==A['bad_count']:
                ba=[r['id'] for r,(x,y) in zip(A['rows'],X) if sum(u*v for u,v in zip(z,x))!=y];res.append(f"{J(z)}|{J(P)}|{g},{b}|{J(sorted(ba+bad))}")
    assert len(res)==1;a+=res
    o=obs(R[1]);H=o['headers.json'];F={}
    for m in('amber','obsidian'):
        c=Counter(z['trusted']-z['raw'] for z in H['clock_calibration'] if z['medium']==m).most_common(2);print(m,c);F[m]=[(f['raw_time']+c[0][0],f['fragment']) for f in o[m+'.json']['fragments']]
    V={}
    for h in H['headers']:
        A=[f for t,f in F['amber'] if abs(t-h['time'])<=2];B=[f for t,f in F['obsidian'] if abs(t-h['time'])<=2]
        for x in A:
            for y in B:
                if sha(f"{h['id']}|{h['sequence']}|{h['time']}|{x+y}|{h['parent']}")==h['digest']:V.setdefault(h['digest'],[]).append((h,x+y))
    print(len(V),max(map(len,V.values())))
    d=H['terminal'];ch=[]
    while d!=H['genesis']:h,p=V[d][0];ch.append((h,p));d=h['parent']
    ch=ch[::-1];print([h['sequence'] for h,_ in ch]==list(range(42)))
    a.append(J(h['id'] for h,_ in ch)+'|'+sha(''.join(p for _,p in ch)))


def stage51(R, a):
    o=obs(R[0]);q=o['compound-lexicon.json'];r=o['long-inscription.json'];C={s:None for s in q['symbols']};ch=True
    while ch:
        ch=False
        for e in q['examples']:
            g,w=e['gloss'],e['encoded'];S=[]
            for i in(2,3,4):
                for j in(2,3,4):
                    t=(w[:i],w[i:i+j],w[i+j:])
                    if 2<=len(t[2])<=4 and all(C[s] is None or x in C[s] for s,x in zip(g,t)) and all((t[u]==t[v])==(g[u]==g[v]) for u,v in((0,1),(0,2),(1,2))):S.append(t)
            for k in range(3):
                n={t[k] for t in S}
                if C[g[k]] is None or n<C[g[k]]:C[g[k]]=n if C[g[k]] is None else n&C[g[k]];ch=True
        F={s:min(c) for s,c in C.items() if c and len(c)==1}
        for s,c in C.items():
            if c and len(c)>1:
                n={x for x in c if not any(x.startswith(y) or y.startswith(x) for y in F.values())}
                if n!=c:C[s]=n;ch=True
    print({k:v for k,v in C.items() if not v or len(v)!=1});D={min(v):k for k,v in C.items()};w=r['encoded'];i=0;m=''
    while i<len(w):
        l=next(l for l in(2,3,4) if w[i:i+l] in D);m+=D[w[i:i+l]];i+=l
    print(len(m)==r['symbol_count'],zlib.crc32(m.encode())==r['crc32']);a.append(m+'|'+J(min(C[s]) for s in q['symbols']))
    q=obs(R[1])['cargo.json'];W=q['weights'];n=len(W);I={tuple(e) for e in q['incompatibilities']}
    def blocks(mask):
        i=min(k for k in range(n) if mask>>k&1);out=[]
        def g(b,w,st):
            out.append(tuple(b))
            for k in range(st,n):
                if mask>>k&1 and w+W[k]<=q['capacity'] and all((min(j,k),max(j,k)) not in I for j in b):g(b+[k],w+W[k],k+1)
        g([i],W[i],i+1);return out
    rm=lambda m,b:m&~sum(1<<k for k in b)
    @lru_cache(None)
    def f(m):return 0 if not m else 1+min(f(rm(m,b)) for b in blocks(m))
    m=(1<<n)-1;tot=f(m);V=[]
    while m:
        b=min(b for b in blocks(m) if f(rm(m,b))==f(m)-1);V.append(b);m=rm(m,b)
    a.append(f"{tot}|"+';'.join(','.join(map(str,b)) for b in V))


def stage52(R, a):
    q=obs(R[0])['samples.json'];p=1000003;res=None
    for i,j in itertools.combinations(range(6),2):
        X=[([1]+r['features']+[r['features'][i]*r['features'][j]],r['output'],r['id']) for r in q['rows']]
        for _ in range(600):
            s=random.sample(X,8);z=solvemod([x[0] for x in s],[x[1] for x in s],p)
            if not z:continue
            z=[v-p if v>p//2 else v for v in z]
            if max(map(abs,z))>q['bound'] or not z[-1]:continue
            bad=[x[2] for x in X if sum(u*v for u,v in zip(z,x[0]))!=x[1]]
            if len(bad)==q['corrupt_rows']:res=f"{i},{j}|{J(z)}|{J(sorted(bad))}";break
        if res:break
    print(res);a.append(res)
    q=obs(R[1])['observations.json'];F=defaultdict(lambda:defaultdict(set))
    for g in q['pages']:
        b=bytes.fromhex(g)
        if zlib.crc32(b[:-4])!=int.from_bytes(b[-4:],'little'):continue
        F[b[:4],b[5]][b[4]].add(b[6:-4])
    G={}
    for (i,n),m in F.items():
        if len(m)<n:continue
        for c in itertools.product(*[m[k] for k in range(n)]):
            b=b''.join(c)
            if len(b)==38 and zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'little') and hashlib.blake2s(b[:22],digest_size=12).digest()==b[22:34]:G[b[22:34]]=b
    d=bytes.fromhex(q['terminal']);m=b''
    while d!=bytes(12):b=G[d];m=b[14:22]+m;d=b[2:14]
    print(len(G),m,sha(m)==q['answer_sha256']);a.append(m.decode())


def stage53(R, a):
    q=obs(R[0])['observations.json'];cand=[]
    for t in q['tables']:
        p=t['p'];S=set()
        for s in itertools.combinations(t['rows'],5):
            z=solvemod([r[:5] for r in s],[r[5] for r in s],p)
            if z and sum(sum(x*y for x,y in zip(z,r))%p==r[5] for r in t['rows'])==len(t['rows'])-3:S.add(tuple(z));break
        print(p,S);cand.append((p,S.pop()))
    v=','.join(str(int(crt([p for p,_ in cand],[z[i] for _,z in cand])[0])) for i in range(5));print(sha(v)==q['answer_sha256']);a.append(v)
    q=obs(R[1])['placement.json'];D=q['distance'];I=q['interaction'];P=q['placement'];n=11
    best=[10**9,[]];INF=10**9
    def go(i,v,used,c,add):
        if i==n:
            if c<best[0]:best[:]=[c,[v[:]]]
            elif c==best[0]:best[1].append(v[:])
            return
        lb=sum(min(add[k][s] for s in range(n) if not used>>s&1) for k in range(i,n))
        if c+lb>best[0]:return
        for s in sorted((s for s in range(n) if not used>>s&1),key=lambda s:add[i][s]):
            if add[i][s]>=INF:continue
            na=[None]*(i+1)+[[add[k][t]+I[i][k]*D[s][t] for t in range(n)] for k in range(i+1,n)]
            go(i+1,v+[s],used|1<<s,c+add[i][s],na)
    go(0,[],0,0,[[INF if x is None else x for x in r] for r in P]);print(best)
    a.append(','.join(map(str,best[1][0]))+f"|{best[0]}")


def stage54(R, a):
    o=obs(R[0]);b=o['balances.json'];c=o['clearing.json'];m=o['merchant.json']
    def dd(L):
        D={}
        for x in L:assert D.setdefault(x['id'],x)==x
        return list(D.values())
    ev,cr,rf=dd(m['events']),dd(c['credits']),dd(m['refunds']);print(len(ev),len(cr),len(rf));off={}
    for t in {x['terminal'] for x in c['clock_calibration']}:off[t],n=Counter(x['raw']-x['trusted'] for x in c['clock_calibration'] if x['terminal']==t).most_common(1)[0];assert n==5
    cv=lambda r,x:(2*c['rates'][r][0]*x+c['rates'][r][1])//(2*c['rates'][r][1])
    P=defaultdict(list);C=defaultdict(list)
    for e in ev:P[e['terminal'],e['auth'],e['rate'],cv(e['rate'],e['minor'])].append((e['time'],e['id'],e))
    for x in cr:C[x['terminal'],x['auth'],x['rate'],x['settled_minor']].append((x['raw_time']-off[x['terminal']],x['id'],x))
    B=Counter(b['opening']);M={};assert set(P)==set(C);col=0
    for k in P:
        p=sorted(P[k],key=lambda z:z[0]);q=sorted(C[k],key=lambda z:z[0]);assert len(p)==len(q)
        if len({z[0] for z in p})<len(p) or len({z[0] for z in q})<len(q):col+=1;print('tie',[(z[0],z[2]['source']) for z in p],[(z[0],z[2]['destination']) for z in q])
        for u,v in zip(p,q):
            assert v[0]-u[0] in(0,1);M[u[1]]=(u[2],v[2]);B[u[2]['source']]-=u[2]['minor'];B[v[2]['destination']]+=v[2]['settled_minor']
    for r in rf:e,x=M[r['payment']];B[e['source']]+=r['minor'];B[x['destination']]-=cv(e['rate'],r['minor'])
    D={k:b['reported_close'][k]-B[k] for k in b['opening'] if b['reported_close'][k]!=B[k]};print(len(D));a.append(','.join(f'{k}:{D[k]}' for k in sorted(D)))
    q=obs(R[1])['observations.json'];Pk={u:v for u,v,w in q['probes']};Pk1={u:w for u,v,w in q['probes']};inv={Pk1[u]:Pk[u] for u in Pk}
    w=J(inv[t] for t in q['target']);print(sha(w)==q['answer_sha256']);a.append(w)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    manifest, archives, key = load_capture(sys.argv[1])
    print('[*] dispatch:', key.decode())
    for seq in range(1, manifest['count']):
        R = records(open_archive(archives, seq, key))
        random.seed(seq)
        start, log = time.time(), io.StringIO()
        a = []
        with contextlib.redirect_stdout(log):
            globals()[f'stage{seq:02d}'](R, a)
        if len(a) != 2:
            sys.exit(f'stage {seq} failed:\n{log.getvalue()[-2000:]}')
        key = '\n'.join(a).encode()
        names = ' + '.join(r['record'] for r in R)
        print(f'[+] {seq:2d}/54 {names} ({time.time() - start:.1f}s)', flush=True)
    print('\nFLAG:', open_archive(archives, manifest['count'], key).decode())


if __name__ == '__main__':
    main()
