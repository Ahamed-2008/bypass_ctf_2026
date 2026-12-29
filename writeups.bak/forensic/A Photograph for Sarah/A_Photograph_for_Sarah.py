#!/usr/bin/env python3
"""
A Photograph for Sarah - BYPASS CTF - full solver (original BMP -> flag)

Install: pip install numpy pillow ortools
Usage:   python3 A_Photograph_for_Sarah.py A_Photograph_for_Sarah.bmp

Use the original .bmp. Previews and chat uploads re-encode it and drop the
hidden data. Each note is SHA-256 checked, so a wrong answer stops the run.
"""
import base64, collections, glob, hashlib, hmac, itertools, json, os, random
import struct, sys, tempfile, time, zlib
from fractions import Fraction as Fr
import numpy as np
from PIL import Image

sys.setrecursionlimit(10000)
ANS = {}


def save(n, text):
    ANS[n] = text


def load_container(path):
    raw = open(path, 'rb').read()
    if raw[:2] != b'BM':
        sys.exit('Not a BMP: use the original challenge file.')
    tail = raw[int.from_bytes(raw[2:6], 'little'):]
    if tail[:6] != b'PHOT4\0':
        sys.exit('No PHOT4 data after the image: this copy was re-encoded.')
    size = int.from_bytes(tail[6:10], 'little')
    return json.loads(tail[10:10 + size])


def open_note(book, n, answer):
    """key = SHA256(answer || salt); HMAC-SHA256 counter keystream; zlib."""
    page = book['pages'][n - 1]
    body = base64.b64decode(page['body'])
    key = hashlib.sha256(answer.encode() + bytes.fromhex(book['salt'])).digest()
    stream = b''.join(hmac.new(key, struct.pack('>HI', n, i), hashlib.sha256).digest()
                      for i in range(len(body) // 32 + 1))
    out = zlib.decompress(bytes(a ^ b for a, b in zip(body, stream)))
    if hashlib.sha256(out).hexdigest() != page['sha256']:
        raise ValueError(f'note {n}: hash mismatch')
    return out


def unpack(n, data):
    os.makedirs(f'n{n}', exist_ok=True)
    for e in json.loads(data)['evidence']:
        dst = os.path.join(f'n{n}', e['name'].replace('\\', '_').replace('/', '_'))
        if 'base64' in e:
            blob = base64.b64decode(e['base64'])
        else:
            v = next(v for k, v in e.items() if k != 'name')
            blob = (v if isinstance(v, str) else json.dumps(v)).encode()
        with open(dst, 'wb') as f:
            f.write(blob)


def photo_token(path, J):
    """Undo the mod-19 affine move and mod-251 brightness change per pair."""
    g=np.array(Image.open(path).convert('RGB'))[:,:,0].astype(int)
    bits=''
    for q in J['panels']:
        i=q['panel'];L=g[:,i*39:i*39+19];R=g[:,i*39+20:i*39+39];C=q['calibration']
        def fit(t):
            return [(a,b,c) for a in range(19) for b in range(19) for c in range(19) if all((a*x+b*y+c-v[t])%19==0 for v in C for x,y in[v[:2]])]
        X,Y=fit(2),fit(3);assert len(X)==len(Y)==1;X,Y=X[0],Y[0]
        S=[(s,o) for s in range(1,251) for o in range(251) if all((s*L[y,x]+o-R[v,u])%251==0 for x,y,u,v in C)]
        assert len(S)==1;s,o=S[0];si=pow(s,-1,251)
        for x,y in q['readout']:
            u=(X[0]*x+X[1]*y+X[2])%19;v=(Y[0]*x+Y[1]*y+Y[2])%19
            e=(si*(int(R[v,u])-o)-int(L[y,x]))%251;assert e in(1,250),e
            bits+='1' if e==1 else '0'
    t=int(bits,2).to_bytes(len(bits)//8,'big').hex()
    return t


def solve_1():
    """LSB plates: find the true lattice, XOR LSBs, CRC32 check"""
    D='n1/';card=json.load(open(D+'plate-card.json'));F=card['fiducial_bgr'];fr={}
    for p in range(4):
      R=np.array(Image.open(D+f'plate-{p}-reference.bmp').convert('RGB'))[:,:,::-1].astype(int);X=np.array(Image.open(D+f'plate-{p}-exposed.bmp').convert('RGB'))[:,:,::-1].astype(int)
      P=[[(x,y) for y,x in np.argwhere((R==f).all(2)).tolist()] for f in F];print(p,R.shape,[len(q) for q in P]);H,W=R.shape[:2]
      for a in P[0]:
       for b in P[1]:
        for c in P[2]:
          u=(b[0]-a[0],b[1]-a[1]);v=(c[0]-a[0],c[1]-a[1])
          if u[0]*v[0]+u[1]*v[1] or abs(u[0])+abs(u[1])!=abs(v[0])+abs(v[1]) or (u[0] and u[1]):continue
          try:cells=[(x,y,a[0]+x*u[0]+y*v[0],a[1]+x*u[1]+y*v[1]) for y in range(1,16) for x in range(1,16)]
          except:continue
          if any(not(0<=m<W and 0<=n<H) for *_,m,n in cells):continue
          for k in range(3):
            bits=''.join(str((X[n,m,(x+2*y+k)%3]^R[n,m,(x+2*y+k)%3])&1) for x,y,m,n in cells)[:208]
            t=int(bits,2).to_bytes(26,'big')
            if zlib.crc32(t[:22])==int.from_bytes(t[22:],'big'):print(p,k,u,v,t);fr.setdefault(t[0],set()).add(t[2:22])
    for c in itertools.product(fr[0],fr[1],fr[2]):
      m=b''.join(c)
      if zlib.crc32(m)==card['combined_crc32']:print('ANS',m.decode());save(1, m.decode())


def solve_2():
    """Star matching: similarity transform from five fiducials"""
    D='n2/';S=json.load(open(D+'catalog.json'))['stars'];p=json.load(open(D+'plate.json'))
    ids=[s[0] for s in S];C=np.array([complex(s[1],s[2]) for s in S]);ix={k:i for i,k in enumerate(ids)}
    cand=np.array([ix[k] for k in p['possible_fiducial_ids']]);F=np.array([complex(*f) for f in p['fiducials']]);O=np.array([complex(*f) for f in p['detected_stars']])
    best=[]
    for rf in(0,1):
      Z=C.conj() if rf else C
      for a in cand:
        for b in cand:
          if a==b:continue
          m=(F[1]-F[0])/(Z[b]-Z[a])if Z[a]!=Z[b] else 0
          if not .79<abs(m)<2.41:continue
          t=F[0]-m*Z[a];d=abs(F[:,None]-(m*Z[cand]+t)[None]);
          if (d.min(1)>40).any():continue
          f=cand[d.argmin(1)]
          if len(set(f))<5:continue
          A=np.c_[Z[f],np.ones(5)];m,t=np.linalg.lstsq(A,F,rcond=None)[0]
          if abs(m*Z[f]+t-F).max()>4:continue
          for _ in range(5):
            D2=abs(O[:,None]-(m*Z+t)[None]);w=D2.argmin(1);ok=D2.min(1)<=4
            A=np.c_[np.r_[Z[f],Z[w[ok]]],np.ones(5+ok.sum())];m,t=np.linalg.lstsq(A,np.r_[F,O[ok]],rcond=None)[0]
          best.append((int(ok.sum()),len(set(w[ok])),abs(m),rf,sorted(ids[i] for i in w[ok]),sorted(ids[i] for i in f),D2.min(1)[ok].max()))
    best.sort(key=lambda r:-r[0])
    for b in best[:3]:print(b[:4],b[5:])
    b=best[0];save(2, ','.join(b[4])+'|'+','.join(b[5]))


def solve_3():
    """Two-instrument calibration: RANSAC integer model"""
    D='n3/';c=json.load(open(D+'calibration.json'));A=json.load(open(D+'instrument-a.json'));B=json.load(open(D+'instrument-b.json'))
    cnt=collections.Counter(p for q in c['feature_pairs'] for p in [tuple(q['canonical'].index(v) if q['canonical'].count(v)==1 else -1 for v in q['sensor_b'])]);print(cnt.most_common(4));perm=cnt.most_common(1)[0][0]
    X=np.array([[1]+r['features'] for r in A['rows']],float);y=np.array([r['reading'] for r in A['rows']],float)
    rng=np.random.default_rng(1);M=collections.Counter()
    def ransac(I,n):
      for _ in range(n):
        s=rng.choice(I,9,replace=False)
        try:w=np.linalg.solve(X[s],y[s])
        except:continue
        r=np.rint(w)
        if abs(w-r).max()<1e-5 and abs(r).max()<=27:return r
      return None
    I=np.arange(len(y));mods=[]
    while len(I)>9:
      r=ransac(I,400000)
      if r is None:break
      ok=X@r==y;mods.append((r.astype(int),ok));print(r,ok.sum());I=np.array([i for i in I if not ok[i]])
    G=c['gain_calibration'];Q=c.get('quantum') or B.get('quantum') or 11
    R=[]
    for g in range(1,200):
      for b in range(-600,601):
        k=sum((g*t['level']+b)//Q*Q==t['reading'] for t in G)
        if k>=len(G)-5:R.append((g,b,k))
    print('Q',Q,R[:20],len(R))
    Xb=np.zeros((len(B['rows']),9),int);Xb[:,0]=1
    for i,r in enumerate(B['rows']):
      for k,p in enumerate(perm):Xb[i,p+1]=r['features'][k]
    yb=np.array([r['reading'] for r in B['rows']])
    res=[]
    for m,ok in mods:
      for g,b,k in R:
        o=(g*(Xb@m)+b)//Q*Q==yb;res.append((int(o.sum()),g,b,k,m,ok,o))
    res.sort(key=lambda t:-t[0])
    for r in res[:5]:print(r[:5],'badA',(~r[5]).sum(),'badB',(~r[6]).sum())
    r=res[0];bad=sorted([A['rows'][i]['id'] for i in np.where(~r[5])[0]]+[B['rows'][i]['id'] for i in np.where(~r[6])[0]])
    a=','.join(map(str,r[4]))+'|'+','.join(map(str,perm))+f'|{r[1]},{r[2]}|'+','.join(bad);print(a);save(3, a)


def solve_4():
    """7x7 tile mural: edge matching with backtracking"""
    D='n4/';card=json.load(open(D+'mural-card.json'));T={}
    for f in glob.glob(D+'*.ppm'):
      b=open(f,'rb').read();T[os.path.basename(f)[6:-4]]=np.frombuffer(b[-24*24*3:],np.uint8).reshape(24,24,3).astype(int)
    def ed(a):return [a[0,1:-1],a[1:-1,-1],a[-1,1:-1][::-1],a[1:-1,0][::-1]]
    ids=sorted(T);O={}
    for t in ids:
      for k in range(4):
        E=ed(np.rot90(T[t],-k));O[t,k]=(E,[bool((e<=6).all()) for e in E])
    th=card['threshold'];ops=list(O)
    right={};down={}
    Lf=np.array([O[o][0][3][::-1] for o in ops]);Tp=np.array([O[o][0][0][::-1] for o in ops])
    dl=[O[o][1][3] for o in ops];dt=[O[o][1][0] for o in ops]
    for o in ops:
      E,d=O[o]
      right[o]=set() if d[1] else {p for p,s,x in zip(ops,abs(Lf-E[1]).sum((1,2)),dl) if s<=th and not x and p[0]!=o[0]}
      down[o]=set() if d[2] else {p for p,s,x in zip(ops,abs(Tp-E[2]).sum((1,2)),dt) if s<=th and not x and p[0]!=o[0]}
    print('avg cand',np.mean([len(v) for v in right.values()]))
    sol=[];n=7
    def rec(g,used):
      i=len(g)
      if i==49:sol.append(list(g));return
      r,c=divmod(i,n)
      C=set(ops) if i==0 else right[g[-1]] if c else down[g[-n]]
      if c and r:C=C&down[g[-n]]
      for o in C:
        if o[0] in used or (i==0 and o[0]!=card['anchor']):continue
        if O[o][1]!=[r==0,c==n-1,r==n-1,c==0]:continue
        g.append(o);used.add(o[0]);rec(g,used);g.pop();used.discard(o[0])
        if len(sol)>3:return
    rec([],set());print(len(sol))
    save(4, ','.join(f'{t}:{k}' for t,k in sol[0]))


def solve_5():
    """Noisy affine map over GF(2): Walsh-Hadamard transform"""
    j=json.load(open('n5/binary-calibration.json'));M=[];C=0
    for b in range(20):
      a=np.zeros(1<<20,np.int32)
      for x,y in j['traces']:a[x]+=1-2*(y>>b&1)
      for i in range(20):
        a=a.reshape(-1,2,1<<i);a=np.stack([a[:,0]+a[:,1],a[:,0]-a[:,1]],1)
      a=a.ravel();m=int(abs(a).argmax());s=np.sort(abs(a))[-2:];print(b,(len(j['traces'])-s)//2,end='; ')
      M.append(m)
      if a[m]<0:C|=1<<b
    # invert
    R=[[M[b],1<<b] for b in range(20)]
    for c in range(20):
      p=next(i for i in range(c,20) if R[i][0]>>c&1);R[c],R[p]=R[p],R[c]
      for i in range(20):
        if i!=c and R[i][0]>>c&1:R[i][0]^=R[c][0];R[i][1]^=R[c][1]
    f=lambda y:sum((bin(R[c][1]&(y^C)).count('1')&1)<<c for c in range(20))
    save(5, ','.join('%05x'%f(y) for y in j['capture']))


def solve_6():
    """3D survey: frame alignment, then beacon trilateration"""
    B=json.load(open('n6/beacon-ranges.json'));T=json.load(open('n6/relative-control.json'))
    RR=[(p,s) for p in itertools.permutations(range(3)) for s in itertools.product((1,-1),repeat=3)]
    rot=lambda r,v:tuple(r[1][i]*v[r[0][i]] for i in range(3))
    tf={'F0':(1,RR[0],(0,0,0))}
    ap=lambda f,v:tuple(f[0]*a+b for a,b in zip(rot(f[1],v),f[2]))
    P=collections.defaultdict(list)
    for t in T['ties']:P[t['a'],t['b']].append(t)
    while len(tf)<5:
      n=len(tf)
      for (a,b),L in P.items():
        for u,v,ku,kv in((a,b,'a_local','b_local'),(b,a,'b_local','a_local')):
          if u in tf and v not in tf:
            best=[]
            for s in(1,2,3):
              for r in RR:
                c=collections.Counter(tuple(x-s*y for x,y in zip(ap(tf[u],t[ku]),rot(r,t[kv]))) for t in L).most_common(1)[0]
                best.append((c[1],s,r,c[0]))
            best.sort(key=lambda z:-z[0])
            print(u,v,best[:2])
            if best[0][0]>=10:tf[v]=best[0][1:]
      assert len(tf)>n
    bad=[];
    for k,L in P.items():
      q=[t['id'] for t in L if ap(tf[t['a']],t['a_local'])!=ap(tf[t['b']],t['b_local'])];print(k,len(L),len(q));bad+=q
    S=[(s['id'],ap(tf[s['frame']],s['local']),s['squared_range']) for s in B['stations']]
    res=collections.Counter()
    A=np.array([s[1] for s in S],float);d=np.array([s[2] for s in S],float);random.seed(1)
    for _ in range(60000):
      i=random.sample(range(len(S)),4)
      M=2*(A[i[1:]]-A[i[0]]);v=(A[i[1:]]**2).sum(1)-(A[i[0]]**2).sum()-d[i[1:]]+d[i[0]]
      if abs(np.linalg.det(M))<1:continue
      x=np.linalg.solve(M,v);q=np.rint(x)
      if abs(x-q).max()<1e-3:
        n=int((((A-q)**2).sum(1)==d).sum())
        if n>=6:res[tuple(int(z) for z in q),n]+=1
    print(res)
    x=[k for k in res if k[1]==17][0][0]
    br=sorted(s[0] for s in S if sum((a-b)**2 for a,b in zip(s[1],x))!=s[2])
    a=','.join(map(str,x))+'|'+','.join(sorted(bad))+'|'+','.join(br);print(a);save(6, a)


def solve_7():
    """Polynomial shards over GF(257): interpolation with bad-shard rejection"""
    G=collections.defaultdict(list);p=257
    for f in glob.glob('n7/*.bin'):
      b=open(f,'rb').read();G[b[:10]].append((f.split('_')[-1][:-4],b[10],struct.unpack('>20H',b[11:])))
    def interp(xs,ys):
      n=len(xs);A=[[pow(x,k,p) for k in range(n)]+list(y) for x,y in zip(xs,ys)]
      for c in range(n):
        q=next(i for i in range(c,n) if A[i][c]);A[c],A[q]=A[q],A[c];v=pow(A[c][c],-1,p);A[c]=[a*v%p for a in A[c]]
        for i in range(n):
          if i!=c and A[i][c]:
            m=A[i][c];A[i]=[(a-m*b)%p for a,b in zip(A[i],A[c])]
      return [r[n:] for r in A]
    out={};bad=[]
    for g,S in G.items():
      for c in itertools.combinations(S,8):
        C=interp([s[1] for s in c],[s[2] for s in c])
        ng=[s[0] for s in S if any(sum(C[k][j]*pow(s[1],k,p) for k in range(8))%p!=s[2][j] for j in range(20))]
        if len(ng)<=2:
          b=bytes(x for r in C for x in r);n=b[1];assert zlib.crc32(b[:2+n])==int.from_bytes(b[2+n:6+n],'big')
          out[b[0]]=b[2:2+n].decode();bad+=ng;break
      else:print('fail',g)
    a=''.join(out[k] for k in sorted(out))+'|'+','.join(sorted(bad));print(sorted(out),a);save(7, a)


def solve_8():
    """Grid reconstruction: CP-SAT with exactly bounded faults"""
    from ortools.sat.python import cp_model
    j=json.load(open('n8/projection.json'));print({k:v for k,v in j.items() if k!='measurements'},len(j['measurements']))
    bad_n=j.get('faulty_measurements') or j.get('fault_count') or 7
    prev=[]
    for it in range(2):
      m=cp_model.CpModel();x=[m.NewIntVar(0,3,f'x{i}') for i in range(36)];b=[]
      for r in range(6):m.Add(sum(x[6*r:6*r+6])==j['row_totals'][r]);m.Add(sum(x[r::6])==j['column_totals'][r])
      for q in j['measurements']:
        v=m.NewBoolVar('');b.append(v);m.Add(sum(c*y for c,y in zip(q['mask'],x))==q['reading']).OnlyEnforceIf(v.Not())
      m.Add(sum(b)<=bad_n)
      for p in prev:
        d=[]
        for y,pv in zip(x,p):
          z=m.NewBoolVar('');m.Add(y!=pv).OnlyEnforceIf(z);d.append(z)
        m.AddBoolOr(d)
      s=cp_model.CpSolver();s.parameters.max_time_in_seconds=250;s.parameters.num_workers=4
      st=s.Solve(m);print(s.StatusName(st))
      if st not in(2,4):break
      g=[s.Value(v) for v in x];prev.append(g)
      bad=sorted(q['id'] for q in j['measurements'] if sum(c*y for c,y in zip(q['mask'],g))!=q['reading'])
      a=''.join(map(str,g))+'|'+','.join(bad);print(a)
      if it==0:save(8, a)


def solve_9():
    """Affine model with one interaction: random sampling"""
    j=json.load(open('n9/samples.json'));R=j['rows'];F=np.array([r['features'] for r in R],float);y=np.array([r['output'] for r in R],float);n=len(R);rng=np.random.default_rng(0);S=set()
    print(n)
    for a,b in itertools.combinations(range(6),2):
      X=np.c_[np.ones(n),F,F[:,a]*F[:,b]]
      I=np.argsort(rng.random((20000,n)),1)[:,:8]
      M=X[I];d=np.linalg.det(M);ok=abs(d)>1e-3
      w=np.linalg.solve(M[ok],y[I[ok]][...,None])[...,0];r=np.rint(w)
      g=(abs(w-r).max(1)<1e-4)&(abs(r).max(1)<=15)
      for q in np.unique(r[g],axis=0):
        bad=X@q!=y
        if bad.sum()<=14 and q[7]:S.add((a,b,tuple(int(v) for v in q),','.join(sorted(R[i]['id'] for i in np.where(bad)[0]))))
    print(S);(a,b,q,z),=S
    save(9, f'{a},{b}|'+','.join(map(str,q))+'|'+z)


def solve_10():
    """Registry matching: signed axis permutation"""
    j=json.load(open('n10/right-register.json'));L=json.load(open('n10/left-register.json'))['records'];C=j['calibration']
    tf=[]
    for k in range(5):
      b=max(((collections.Counter(r[k]-s*l[a] for l,r in C).most_common(1)[0],a,s) for a in range(5) for s in(1,-1)),key=lambda t:t[0][1]);tf.append((b[1],b[2],b[0][0]));print(b)
    out=[]
    for l in L:
      m=[r['id'] for r in j['records'] if sum(s*l['signature'][a]+o==v for (a,s,o),v in zip(tf,r['signature']))>=4];assert len(m)==1,(l,m);out.append(l['id']+':'+m[0])
    assert len({o[-7:] for o in out})==23
    save(10, ','.join(sorted(out)))


def solve_11():
    """Site assignment: branch and bound"""
    j = json.load(open('n11/placement.json'))
    P, D, I = j['placement'], j['distance'], j['interaction']; n = len(P); best = [10**9, None]
    def rec(a, cost):
      if len(a) == n:
        if cost < best[0]: best[:] = [cost, a[:]]
        return
      free = [s for s in range(n) if s not in a]; bound = cost; opts = []
      for i in range(len(a), n):
        row = [(P[i][s] + sum(I[i][k] * D[s][a[k]] for k in range(len(a))), s) for s in free if P[i][s] is not None]
        if not row: return
        bound += min(row)[0]
        if i == len(a): opts = sorted(row)
      if bound >= best[0]: return
      for c, s in opts: rec(a + [s], cost + c)
    rec([], 0)
    save(11, ','.join(map(str, best[1])) + '|' + str(best[0]))


def solve_12():
    """Point clouds: vote on translation for all signed permutations"""
    j=json.load(open('n12/clouds.json'));o=[]
    for s in sorted(j['scans'],key=lambda s:s['id']):
      b=[]
      for p in itertools.permutations(range(3)):
        for g in itertools.product((1,-1),repeat=3):
          t,n=collections.Counter(tuple(G[i]-g[i]*q[p[i]] for i in range(3)) for q in s['points'] for G in j['global']).most_common(1)[0];b.append((n,p,g,t))
      b.sort(reverse=True);print(s['id'],b[0],b[1][0]);o.append(s['id']+':'+','.join(map(str,b[0][1]+b[0][2]+b[0][3])))
    save(12, ';'.join(o))


def solve_13():
    """Masked scanlines"""
    j=json.load(open('n13/observations.json'));A=j['alphabet']
    for par in(0,1,2):
     for k in(17,0):
      for m in('^','-','+'):
       P=[]
       for y,px,q in sorted(j['rows']):
        q^=k;px=[(p^q if m=='^' else p-q if m=='-' else p+q)%32 for p in px]
        P+=px[::-1] if y%2==par else px
       a=''.join(A[P[i]] for i in j['indices'])
       if hashlib.sha256(a.encode()).hexdigest()==j['answer_sha256']:print(par,k,m,a);save(13, a)


def solve_14():
    """PPM film to archive bytes"""
    c=json.load(open('n14/card.json'));b=open('n14/film.ppm','rb').read()[-3600:]
    m={s:q['nibble'] for q in c['calibration'] for s in q['samples']}
    for sg in(1,-1):
      N=[]
      for r in range(3):
        row=[m[v] for v in b[r*1200:(r+1)*1200:3]];k=sg*c['row_left_shifts'][r]%400
        N+=row[-k:]+row[:-k]
      o=bytes(N[i]*16+N[i+1] for i in range(0,1200,2))[:c['size']]
      if hashlib.sha256(o).hexdigest()==c['archive_sha256']:a=o[256:304].decode();print(a);save(14, a)


def solve_15():
    """Cyclically shifted scanlines"""
    j=json.load(open('n15/observations.json'));a='';mn=97
    for r,s,t in j['scans']:
      n,k=max((sum(x==y for x,y in zip(r[k:]+r[:k],s)),k) for k in range(97));mn=min(mn,n);a+=j['alphabet'][k-1]
    print(a,mn,{k:v for k,v in j.items() if k not in('scans',)});save(15, a)


def solve_16():
    """RGB LSB parity"""
    j=json.load(open('n16/observations.json'));print({k:(str(v)[:200]) for k,v in j.items() if k!='rgb'})
    R=base64.b64decode(j['rgb']);W=j['width']
    F=j.get('fiducials') or next(v for k,v in j.items() if isinstance(v,list))
    for sw in(0,1):
      try:
        b=''
        for f in F:
          i=f if isinstance(f,int) else (f[1]*W+f[0] if not sw else f[0]*W+f[1])
          b+=str((R[3*i]^R[3*i+1]^R[3*i+2])&1)
        a=bytes(int(b[k:k+8],2) for k in range(0,len(b)//8*8,8));print(a, hashlib.sha256(a).hexdigest()==j.get('answer_sha256'))
        if hashlib.sha256(a).hexdigest()==j.get('answer_sha256'):save(16, a.decode())
      except Exception as e:print(e)


def solve_17():
    """Ultrametric merge tree: majority vote"""
    j=json.load(open('n17/echo-ranges.json'));D=collections.defaultdict(list)
    for a,b,h in j['replicates']:D[tuple(sorted((a,b)))].append(h)
    H={k:collections.Counter(v).most_common(1)[0] for k,v in D.items()};print(len(H),min(v[1] for v in H.values()))
    par={l:frozenset([l]) for l in j['leaves']};out=[]
    for h in sorted({v[0] for v in H.values()}):
      P=[k for k,v in H.items() if v[0]==h];S={par[x] for k in P for x in k};assert len(S)==2,(h,len(S))
      A,B=S;assert len(P)==len(A)*len(B);U=A|B
      for x in U:par[x]=U
      out.append(f'{h}:'+','.join(sorted(U)))
    print(len(out));save(17, ';'.join(out))


def solve_18():
    """Polyform exact cover"""
    j=json.load(open('n18/foundry.json'));W,H=j['width'],j['height'];B={(x,y) for x in range(W) for y in range(H)}-{tuple(h) for h in j['holes']}
    pl={}
    for k,c in j['pieces'].items():
      S=set();a=tuple(j['anchors'][k])
      for f in range(8):
        q=[(x,y) if f<4 else (-x,y) for x,y in c]
        for _ in range(f%4):q=[(-y,x) for x,y in q]
        for u,v in q:
          s=frozenset((x-u+a[0],y-v+a[1]) for x,y in q)
          if s<=B:S.add(s)
      pl[k]=S
    sol=[]
    def rec(rem,left,g):
      if not left:
        if not rem:sol.append(dict(g))
        return
      O={k:[s for s in pl[k] if s<=rem] for k in left}
      k=min(O,key=lambda k:len(O[k]))
      for s in O[k]:g[k]=s;rec(rem-s,left-{k},g);del g[k]
    rec(frozenset(B),frozenset(pl),{});print(len(sol))
    a='|'.join(k+':'+','.join(f'{x}.{y}' for x,y in sorted(sol[0][k],key=lambda t:(t[1],t[0]))) for k in sorted(pl));print(a);save(18, a)


def solve_19():
    """Phase mesh modulo 257: cycle voting"""
    j=json.load(open('n19/phase-mesh.json'));p=j['modulus'];N=j['nodes'];r0,a0=j['anchor'];d={}
    for r in j['readings']:d[r['a'],r['b']]=r['delta'];d[r['b'],r['a']]=-r['delta']
    ph={r0:a0}
    for n in N:
      if n==r0:continue
      c=collections.Counter((d[r0,m]+d[m,n])%p if m!=n else d[r0,n]%p for m in N if m!=r0).most_common(2);ph[n]=(a0+c[0][0])%p;print(c[0][1],c[1][1],end=' ')
    for _ in range(10):
      for n in N:
        if n!=r0:ph[n]=collections.Counter((ph[m]+d[m,n])%p for m in N if m!=n).most_common(1)[0][0]
    bad=sorted(r['id'] for r in j['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p)
    print(len(bad),len(j['readings']),{k:v for k,v in j.items() if k not in('nodes','readings')})
    save(19, ','.join(str(ph[n]) for n in N)+'|'+','.join(bad))


def solve_20():
    """Damaged inscriptions: edit-distance search with CRC32"""
    j = json.load(open('n20/inscriptions.json')); A = j['alphabet']; n = j['original_length']; out = {}
    def ed(a, b):
      p = list(range(len(b) + 1))
      for i, x in enumerate(a, 1):
        c = [i]
        for k, y in enumerate(b, 1): c.append(min(p[k] + 1, c[-1] + 1, p[k-1] + (x != y)))
        p = c
      return p[-1]
    for r in j['records']:
      hits = set()
      # A copy with an insertion: delete one character, then fix one substitution.
      for c in (c for c in r['copies'] if len(c) == n + 1):
        for i in range(n + 1):
          t = c[:i] + c[i+1:]
          for k in range(n):
            for ch in A:
              s = t[:k] + ch + t[k+1:]
              if zlib.crc32(s.encode()) == r['crc32'] and max(ed(s, q) for q in r['copies']) <= 2: hits.add(s)
        if hits: break
      assert len(hits) == 1
      out[r['index']] = hits.pop()
    save(20, ''.join(out[k] for k in sorted(out)))


def main():
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 A_Photograph_for_Sarah.py A_Photograph_for_Sarah.bmp')
    path = os.path.abspath(sys.argv[1])
    J = load_container(path)
    answer = photo_token(path, J)
    print('photo token:', answer)
    home = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            for n in range(1, 21):
                unpack(n, open_note(J['notebook'], n, answer))
                start, out = time.time(), sys.stdout
                with open(os.devnull, 'w') as sys.stdout:
                    try:
                        globals()[f'solve_{n}']()
                    finally:
                        sys.stdout = out
                answer = ANS[n]
                print(f'note {n:2d} solved in {time.time() - start:5.1f}s', flush=True)
            print('FLAG:', open_note(J['notebook'], 21, answer).decode())
        finally:
            os.chdir(home)


if __name__ == '__main__':
    main()
