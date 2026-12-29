import base64,collections,contextlib,functools,glob,hashlib,heapq,io,itertools
import json,math,os,random,statistics,struct,subprocess,sys,tempfile,wave,zlib
from fractions import Fraction
from functools import lru_cache
import numpy as np
from scipy.optimize import milp,LinearConstraint,Bounds
from sympy import isprime,sqrt_mod
from sympy.ntheory.modular import crt
Fr=Fraction
sys.setrecursionlimit(10000)
IMAGE=b''

def gauss(M,p):
    M=[r[:] for r in M];n=len(M[0])-1;piv=[];r=0
    for c in range(n):
        q=next((i for i in range(r,len(M)) if M[i][c]%p),None)
        if q is None: continue
        M[r],M[q]=M[q],M[r];iv=pow(M[r][c],-1,p);M[r]=[x*iv%p for x in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][c]:
                f=M[i][c];M[i]=[(x-f*y)%p for x,y in zip(M[i],M[r])]
        piv.append(c);r+=1
    if any(x[n]%p for x in M[r:]): return None
    s=[0]*n
    for i,c in enumerate(piv): s[c]=M[i][n]
    return s
def ev(f,x,p):
    r=0
    for c in reversed(f): r=(r*x+c)%p
    return r
def divmodp(a,b,p):
    a=a[:];q=[0]*max(1,len(a)-len(b)+1);iv=pow(b[-1],-1,p)
    for i in range(len(a)-len(b),-1,-1):
        q[i]=a[i+len(b)-1]*iv%p
        for j,y in enumerate(b): a[i+j]=(a[i+j]-q[i]*y)%p
    return q,a[:len(b)-1]
def bw(xs,ys,d,e,p):
    M=[]
    for x,y in zip(xs,ys):
        M.append([pow(x,j,p) for j in range(d+e+1)]+[-y*pow(x,j,p)%p for j in range(e)]+[y*pow(x,e,p)%p])
    s=gauss(M,p)
    if s is None: return None
    E=s[d+e+1:]+[1];q,r=divmodp(s[:d+e+1],E,p)
    return (q+[0]*(d+1))[:d+1] if not any(r) else None

def route(N,edges,sched,c1,c2,energy,risk,deadline,pcolor,disc,fee,ncol):
    ix={x:i for i,x in enumerate(N)};assert all(ix[e[1]]<ix[e[2]] for e in edges)
    E=collections.defaultdict(list);[E[e[1]].append(e) for e in edges]
    INF=10**9;lb={x:[INF]*3 for x in N};lb[N[-1]]=[0]*3
    for u in reversed(N):
        for e in E[u]:
            for j,k in enumerate((4,5,6)): lb[u][j]=min(lb[u][j],e[k]+lb[e[2]][j])
    lab=collections.defaultdict(list);lab[N[0]]=[(0,0,0,0,(N[0],),'',(-1,0,0,0))];tot=0
    for u in N:
        G=collections.defaultdict(list)
        for l in sorted(lab[u]):
            for m in G[l[6]]:
                if m[1]<=l[1] and m[2]<=l[2] and m[3]<=l[3] and (m[0]<l[0] or (m[4],m[5])<=(l[4],l[5])): break
            else: G[l[6]].append(l)
        L=[l for v in G.values() for l in v];tot+=len(L);lab[u]=L
        if u==N[-1]: break
        for co,t,en,ri,pa,vid,(col,mask,v,s2) in L:
            for id,_,w,toll,du,e,r,cl,g in E[u]:
                p,a,s=sched[g];d=t
                while (d-a)%p>=s: d+=1
                if d+du+lb[w][0]>deadline or en+e+lb[w][1]>energy or ri+r+lb[w][2]>risk: continue
                f=fee if col not in(-1,cl) else 0
                for use in ((0,1) if v==1 and cl==pcolor else (0,)):
                    q=max(0,toll-disc) if use else toll;nv=2 if use else v
                    if w==c1 and nv==0: nv=1
                    if ix[w]>ix[c1] and nv==0: continue
                    if ix[w]>ix[c2] and not s2: continue
                    lab[w].append((co+q+f,d+du,en+e,ri+r,pa+(w,),id if use else vid,(cl,mask|1<<cl,nv,s2 or int(w==c2))))
    F=[l for l in lab[N[-1]] if l[6][1]==(1<<ncol)-1 and l[6][2]==2 and l[6][3]];F.sort(key=lambda l:(l[0],l[1],l[4],l[5]))
    print('labels',tot,F[:2]);return F[0]

def layer1():
    d=IMAGE; n=len(d)//512
    L={b'CLK2':13,b'HIX2':82,b'PLF2':25}
    clk={0:[],1:[]};hix={};plf={0:[],1:[]}
    for s in range(1,n):
        b=d[s*512:s*512+512]; l=L.get(b[:4])
        if not l or zlib.crc32(b[:l])!=struct.unpack('>I',b[l:l+4])[0]: continue
        if b[:4]==b'CLK2': m,r,o=struct.unpack('>BII',b[4:13]); clk[m].append(o-r)
        elif b[:4]==b'HIX2':
            q,t=struct.unpack('>HI',b[4:10]); hix[b[50:82]]=(s,q,t,b[10:18],b[18:50])
        else: m,o=struct.unpack('>BI',b[4:9]); plf[m].append((o,b[9:25],s))
    off={m:collections.Counter(v).most_common(1)[0][0] for m,v in clk.items()}; print('offsets',off)
    chain=[];h=d[6:38]
    while h!=bytes(32):
        r=hix[h]; chain.append((h,)+r); h=r[4]
    chain.reverse(); print('chain',[c[2] for c in chain])
    X=lambda a,b:bytes(x^y for x,y in zip(a,b))
    out=[]
    for h,s,q,t,i,prev in chain:
        c=[[f for f in plf[m] if abs(f[0]-off[m]-t)<=100] for m in (0,1)]
        hits=[]
        for a,b in itertools.product(*c):
            raw=a[1]+b[1]; pl=X(raw,prev)
            for nm,p in (('plain',pl),('raw',raw)):
                if hashlib.sha256(struct.pack('>HI',q,t)+i+prev+p).digest()==h: hits.append((nm,a[2],b[2],pl))
        print(q,s,[len(x) for x in c],[(x[0],x[1],x[2],x[3]) for x in hits]); out+=[hits[0][3]] if hits else [None]
    parts=sorted((p[1],p[3:3+p[2]]) for p in out if p[:1]==b'D')
    return zlib.decompress(b''.join(x for _,x in parts)).decode()

def packets():
    P=collections.defaultdict(dict)
    for s in range(len(IMAGE)//512):
        b=IMAGE[s*512:s*512+512]
        if b[:4]==b'PLX4':
            q,p,t,z=struct.unpack('>4H',b[4:12])
            if 12+z+4<=512 and zlib.crc32(b[:12+z])==struct.unpack('>I',b[12+z:16+z])[0]: P[q][p]=b[12:12+z]
    return P

def decrypt(P,q,prev):
    c=b''.join(P[q][k] for k in sorted(P[q]))
    ks=hashlib.shake_256(b'AT'+struct.pack('>I',q)+prev.encode()).digest(len(c))
    return zlib.decompress(bytes(a^b for a,b in zip(c,ks)))

def extract(q,r):
    i=4;k=0
    while i<len(r):
        h,f=struct.unpack('>II',r[i:i+8]);i+=8+h
        dd=f'st/{q}/{k}';os.makedirs(dd)
        for _ in range(f):
            nl,sz=struct.unpack('>HI',r[i:i+6]);i+=6
            nm=r[i:i+nl].decode();i+=nl
            with open(dd+'/'+nm.replace('/','_'),'wb') as o: o.write(r[i:i+sz])
            i+=sz
        k+=1
    return k

def stage_01a():
    D='st/1/0/'
    def rd(f):
        w=wave.open(D+f); x=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,w.getnchannels()).astype(float); return w.getframerate(),x[:,0]-x[:,1]
    fs,p=rd('pilot.wav'); c=json.load(open(D+'receiver-card.json'))
    nz=np.abs(p)>0; idx=np.flatnonzero(nz); sp=np.split(idx,np.flatnonzero(np.diff(idx)>20)+1)
    L=[(s[0],s[-1]+1,s[-1]+1-s[0]) for s in sp]; print(fs,len(p),L)
    fs,x=rd('receiver.wav'); print(len(x))
    al=c['alphabet']; sync=c['sync']; F=c['low_nominal_hz'];G=c['high_nominal_hz']
    n0,n1=c['nominal_pilot_samples']
    best=[]
    D0=[l[2] for l in L][:2]
    rat=(D0[0]+D0[1])/(n0+n1); print('ratio',rat,D0)
    t=np.arange(len(x))
    fr=[f/rat for f in F+G]
    cum=[np.concatenate([[0],np.cumsum(x*np.exp(-2j*np.pi*f*t/fs))]) for f in fr]
    def dec(st,a,b,k,phase=0):
        o=[];pos=st;sc=0
        for i in range(k):
            n=(a,b)[(i+phase)%2]
            e=np.array([abs(q[min(pos+n,len(x))]-q[min(pos,len(x))])/n for q in cum]); r=int(np.argmax(e[:4]));h=int(np.argmax(e[4:])); o.append(al[r*8+h]); sc+=e[r]+e[4+h]; pos+=n
        return ''.join(o),sc
    res=[]
    for st in range(c['start_interval'][0],c['start_interval'][1]+1):
        for a,b in (D0,D0[::-1]):
            s,_=dec(st,a,b,6)
            if s==sync:
                s,sc=dec(st,a,b,61); m=s[6:54]; v=0
                for ch in s[54:]: v=v*32+al.index(ch)
                res.append((v==zlib.crc32(m.encode()),sc,st,a,m))
    res.sort(); print(len(res),res[-3:])
    open('st/1/0/ans','w').write(res[-1][4])

def stage_01b():
    D='st/1/1/'; c=json.load(open(D+'directory-card.json'))
    B=collections.defaultdict(set)
    for f in glob.glob(D+'fragments_*'):
        b=open(f,'rb').read()
        for rev in 'AB':
            if rev=='A': pt,o,l,crc=struct.unpack('<BBHI',b[:8])
            else: crc,o,pt,l=struct.unpack('>IBBH',b[:8])
            p=b[8:]
            if len(p)!=l or l%2: continue
            w=(pt^(o*29))&255; p=bytes(x^w for x in p); out=bytearray();ok=1
            for i in range(0,l,2):
                n,v=(p[i],p[i+1]) if rev=='A' else (p[i+1],p[i])
                if n==0: ok=0;break
                out+=bytes([v])*n
            if not ok: continue
            q=0;r=bytearray()
            for v in out: q^=v; r.append(q)
            if zlib.crc32(r)==crc: B[(o,pt)].add((crc,bytes(r)))
    print({k:len(v) for k,v in B.items()})
    N=c['blocks'];sol=[]
    good=[None]*(N+1); allb=[(o,pt,crc,r) for (o,pt),v in B.items() for crc,r in v]
    def back(i): pass
    ok=[set() for _ in range(N)]
    ok[N-1]={(pt,crc,r) for o,pt,crc,r in allb if o==(N-1)%8 and crc==c['terminal_crc32']}
    for i in range(N-2,-1,-1):
        need={x[0] for x in ok[i+1]}; ok[i]={(pt,crc,r) for o,pt,crc,r in allb if o==i%8 and crc&255 in need}
    cnt=0
    def go(i,tag,h,ch):
        nonlocal cnt
        if i==N:
            cnt+=1
            if h.hexdigest()==c['archive_sha256']: sol.append(b''.join(ch)); return True
            return False
        for pt,crc,r in ok[i]:
            if pt==tag:
                h2=h.copy();h2.update(r)
                if go(i+1,crc&255,h2,ch+[r]): return True
    print([len(x) for x in ok])
    print(go(0,0,hashlib.sha256(),[]),cnt); print(sol)
    if sol: open(D+'ans','wb').write(sol[0])

def stage_02():
    c=json.load(open('st/2/0/seating.json')); N=c['names']; sols=[]
    C=c['constraints']; print({x['kind'] for x in C})
    def rec(slot,pos):
        if slot==10: sols.append(sorted(pos,key=pos.get)); return
        for n in N:
            if n in pos: continue
            pos[n]=slot
            ok=True
            for k in C:
                a,b=k['a'],k['b']; 
                if n not in(a,b): continue
                if a in pos and b in pos:
                    d=abs(pos[a]-pos[b]); v=k['value']
                    ok={'distance':d==v,'before':pos[a]<pos[b],'parity':d%2==v,'gap':d>=v}[k['kind']]
                elif k['kind']=='before' and b in pos: ok=False
                if not ok: break
            if ok: rec(slot+1,pos)
            del pos[n]
    rec(0,{}); print(sols); assert len(sols)==1
    open('st/2/0/ans','w').write(','.join(sols[0]))
    o=json.load(open('st/2/1/observations.json')); R=[]
    for p,s,t,a,b,q,cu in o['rows']:
        R.append([v for v in range(p) if (v*v-s*v+t)%p==0 and (a*v*v+b*v-q)%p==0 and (v**3+3*v+5-cu)%p==0])
    print(R)
    for r in itertools.product(*R):
        v=int(crt([x[0] for x in o['rows']],r)[0])
        if v<2**105: 
            print(v,hashlib.sha256(str(v).encode()).hexdigest()==o['answer_sha256'])
            if hashlib.sha256(str(v).encode()).hexdigest()==o['answer_sha256']: open('st/2/1/ans','w').write(str(v))

def stage_03():
    c=json.load(open('st/3/0/phase-mesh.json')); M=c['modulus'];N=c['nodes'];print({k:v for k,v in c.items() if k not in('readings','nodes')},len(c['readings']))
    ix={n:i for i,n in enumerate(N)};n=len(N);D=np.full((n,n),-1)
    for r in c['readings']:
        a,b=ix[r['a']],ix[r['b']];D[a,b]=r['delta']%M;D[b,a]=-r['delta']%M
    best=collections.Counter()
    def score(x): return sum((x[ix[r['b']]]-x[ix[r['a']]]-r['delta'])%M==0 for r in c['readings'])
    for a in range(n):
      for b in range(n):
        if a==b: continue
        x=[None]*n;x[a]=0;x[b]=int(D[a,b])
        for k in range(n):
            if k not in(a,b) and D[a,k]==(D[a,b]+D[b,k])%M: x[k]=int(D[a,k])
        if sum(v is not None for v in x)<4: continue
        for it in range(6):
            y=[]
            for k in range(n):
                q=collections.Counter((x[j]+int(D[j,k]))%M for j in range(n) if j!=k and x[j] is not None)
                y.append(q.most_common(1)[0][0])
            if y==x: break
            x=y
        s=(c['anchor'][1]-x[ix[c['anchor'][0]]])%M;x=tuple((v+s)%M for v in x);best[(score(x),x)]+=1
    t=sorted(best,reverse=True);print([(q[0],best[q]) for q in t[:5]])
    x=t[0][1];bad=sorted(r['id'] for r in c['readings'] if (x[ix[r['b']]]-x[ix[r['a']]]-r['delta'])%M)
    print(len(bad));open('st/3/0/ans','w').write(','.join(map(str,x))+'|'+','.join(bad))
    c=json.load(open('st/3/1/budgets.json'));I=sorted(c['items'],key=lambda z:z['id']);print([k for k in c]);m=len(I)
    S=np.zeros((1,4),np.int32)
    for it in I: S=np.concatenate([S,S+np.array(it['costs']+[it['value']],np.int32)])
    ok=(S[:,:3]<=np.array(c['budgets'])).all(1);v=np.where(ok,S[:,3],-1);mx=v.max();w=np.flatnonzero(v==mx)
    L=min([I[j]['id'] for j in range(m) if q>>j&1] for q in w.tolist());print(mx,len(w),L)
    open('st/3/1/ans','w').write(f'{mx}|'+','.join(L))

def stage_04():
    c=json.load(open('st/4/0/control-points.json'));s=json.load(open('st/4/0/surveys.json'));print({k:v for k,v in s.items() if k!='stations'},len(s['stations']))
    T=[lambda x,y,p=p,a=a,b=b:((a*x,b*y) if not p else (a*y,b*x)) for p in(0,1) for a in(1,-1) for b in(1,-1)]
    V=collections.defaultdict(lambda:collections.defaultdict(list))
    for t in c['ties']:
        for i,f in enumerate(T):
            for k in c['scales']:
                u=f(*t['local']);V[t['frame']][(i,k,t['global'][0]-k*u[0],t['global'][1]-k*u[1])].append(t['id'])
    dat={};badc=[]
    for fr,v in V.items():
        q=sorted(v.items(),key=lambda z:-len(z[1]));print(fr,[(a,len(b)) for a,b in q[:3]])
        dat[fr]=q[0][0];badc+=[t['id'] for t in c['ties'] if t['frame']==fr and t['id'] not in q[0][1]]
    W=collections.defaultdict(list)
    for r in s['stations']:
        i,k,dx,dy=dat[r['frame']];u=T[i](*r['local']);X,Y=k*u[0]+dx,k*u[1]+dy;R=r['square_range']
        pts=set()
        for a in range(math.isqrt(R)+1):
            b=math.isqrt(R-a*a)
            if a*a+b*b==R:
                for p in(a,-a):
                    for z in(b,-b): pts.add((X+p,Y+z))
        for p in pts:
            if max(abs(p[0]),abs(p[1]))<=2048: W[p].append(r['id'])
    q=sorted(W.items(),key=lambda z:-len(z[1]));print([(a,len(b)) for a,b in q[:4]])
    g=[z for z in q if len(z[1])==19];assert len(g)==1
    p,ok=g[0];open('st/4/0/ans','w').write(f'{p[0]},{p[1]}|'+','.join(sorted(badc))+'|'+','.join(sorted(r['id'] for r in s['stations'] if r['id'] not in ok)))
    print(open('st/4/0/ans').read())
    o=json.load(open('st/4/1/observations.json'));L=101
    for sg in(1,):
        cell={};conf=0
        for g,rot,f in o['records']:
            n=len(f)
            for mode in (0,):
                u=f[-rot%n:]+f[:-rot%n]
                for j,v in enumerate(u):
                    k=(g+j)%L
                    if cell.setdefault(k,v)!=v: conf+=1
        a=','.join(str(cell.get(i)) for i in o['indices']);print(conf,len(cell),a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256'])
    open('st/4/1/ans','w').write(a)

def stage_05():
    c=json.load(open('st/5/0/loom.json'));print([k for k in c],{k:v for k,v in c.items() if k!='calibration'})
    w=c['width'];M=(1<<w)-1
    rr=lambda x,r:((x>>r)|(x<<(w-r)))&M
    rl=lambda x,r:((x<<r)|(x>>(w-r)))&M
    def F(B,R):
        L=rl(B,1);Ri=rr(B,1);o=0
        for n in range(8):
            if R>>n&1: o|=(L if n&4 else ~L)&(B if n&2 else ~B)&(Ri if n&1 else ~Ri)
        return o&M
    S=[]
    for R in range(256):
        for sh in range(w):
            for t in c['calibration']:
                A,B=t['initial']
                for _ in range(t['steps']): A,B=B,A^F(B,R)
                if [rr(A,sh),rr(B,sh)]!=t['exported']: break
            else: S.append((R,sh))
    print(S);assert len(S)==1
    R,sh=S[0];m=[v for k,v in c.items() if isinstance(v,dict)]
    m=m[0] if m else c
    A,B=[rl(x,sh) for x in c['exported_terminal']]
    for _ in range(c['main_steps']): A,B=B^F(A,R),A
    a=f'{R},{(w-sh)%w},{A},{B}';print(a);open('st/5/0/ans','w').write(a)
    o=json.load(open('st/5/1/observations.json'));p={x[1]:x[2] for x in o['probes']};q={v:k for k,v in p.items()}
    a=','.join(str(q[t]) for t in o['target']);print(a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']);open('st/5/1/ans','w').write(a)

def stage_06():
    o=json.load(open('st/6/0/observations.json'));print({k:(v if k!='probes' else len(v)) for k,v in o.items()})
    P=251;best=[]
    for per in range(5,11):
        for a in range(P):
            V=collections.defaultdict(collections.Counter)
            for m,c in o['probes']:
                V[-1][(c[0]-m[0])%P]+=1
                for i in range(1,len(m)): V[i%per][(c[i]-m[i]-a*c[i-1])%P]+=1
            best.append((sum(v.total()-v.most_common(1)[0][1] for v in V.values()),per,a,{k:v.most_common(1)[0][0] for k,v in V.items()}))
    best.sort(key=lambda z:z[:3]);print(best[:2]);_,per,a,K=best[0]
    c=o.get('target') or o.get('ciphertext')
    m=[(c[0]-K[-1])%P]+[(c[i]-a*c[i-1]-K[i%per])%P for i in range(1,len(c))]
    s=bytes(m).decode();print(s,hashlib.sha256(s.encode()).hexdigest()==o.get('answer_sha256'));open('st/6/0/ans','w').write(s)
    r=json.load(open('st/6/1/recurrence.json'));print({k:v for k,v in r.items() if k!='traces'},len(r['traces']));q=r['modulus'];n=11
    def solve(A,b):
        M=[x[:]+[y] for x,y in zip(A,b)]
        for i in range(n):
            p=next((j for j in range(i,n) if M[j][i]%q),None)
            if p is None: return
            M[i],M[p]=M[p],M[i];iv=pow(M[i][i],-1,q);M[i]=[x*iv%q for x in M[i]]
            for j in range(n):
                if j!=i and M[j][i]: f=M[j][i];M[j]=[(x-f*y)%q for x,y in zip(M[j],M[i])]
        return [x[n] for x in M]
    def run(C,s,k):
        s=list(s)
        for _ in range(k): s.append(sum(a*b for a,b in zip(C,s[::-1][:n]))%q)
        return s[n:]
    random.seed(1)
    while 1:
        T=random.sample(r['traces'],n);C=solve([t[:n][::-1] for t in T],[t[n] for t in T])
        if C and sum(sum(x!=y for x,y in zip(run(C,t[:n],7),t[n:]))==1 for t in r['traces'])>=len(r['traces'])*.95: break
    print(C,collections.Counter(sum(x!=y for x,y in zip(run(C,t[:n],7),t[n:])) for t in r['traces']))
    sd=[v for k,v in r.items() if isinstance(v,list) and k!='traces'][0]
    open('st/6/1/ans','w').write(','.join(map(str,C))+'|'+','.join(map(str,run(C,sd,32))))

def stage_07():
    c=json.load(open('st/7/0/preferences.json'));L,R,C=c['left_preferences'],c['right_preferences'],c['costs'];n=9
    rl=[[p.index(j) for j in range(n)] for p in L];rr=[[p.index(j) for j in range(n)] for p in R];best=None;cnt=0
    for m in itertools.permutations(range(n)):
        ok=True
        for i in range(n):
            for j in L[i]:
                if j==m[i]: break
                if rr[j][i]<rr[j][m.index(j)]: ok=False;break
            if not ok: break
        if ok:
            cnt+=1;k=(sum(C[i][m[i]] for i in range(n)),m)
            if best is None or k<best: best=k
    print(cnt,best);open('st/7/0/ans','w').write(f'{best[0]}|'+','.join(map(str,best[1])))
    D='st/7/1/';c=json.load(open(D+'terminal-card.json'))
    def rd(f):
        w=wave.open(D+f);return w.getframerate(),np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(float)
    fs,t=rd('training.wav');fs,x=rd('recording.wav');F=c['nominal_frequency_candidates'];d=len(t)//32;k=d/c['nominal_training_samples'];print(fs,len(t),len(t)%32,d,k,len(x))
    def cum(x): 
        q=np.arange(len(x));return np.array([np.concatenate([[0],np.cumsum(x*np.exp(-2j*np.pi*f/k*q/fs))]) for f in F])
    T=cum(t);book={}
    for i,ch in enumerate(c['training_symbols']):
        e=abs(T[:,(i+1)*d]-T[:,i*d])/d;o=np.argsort(-e);book[ch]=tuple(sorted(int(z) for z in o[:2]));
        if e[o[2]]>.5*e[o[1]]: print('weak',ch,e[o[:4]])
    print(len(set(book.values())));al=c['alphabet'];X=cum(x);res=[]
    PA=np.array([book[a] for a in al])
    def dec(st,a,b,n):
        o='';p=st;sc=0
        for i in range(n):
            q=p+(a,b)[i%2];
            if q>len(x): return o,0
            e=abs(X[:,q]-X[:,p])/(q-p);v=e[PA[:,0]]+e[PA[:,1]];j=int(v.argmax());o+=al[j];sc+=v[j];p=q
        return o,sc
    S=set()
    for dl in c['actual_duration_delta_candidates']:
        for s,l in ((d,d+dl),(d-dl,d),(d-dl//2,d-dl//2+dl),(d-dl,d+dl)): S|={(s,l),(l,s)}
    for a,b in S:
        for st in range(c['start_interval'][0],c['start_interval'][1]+1,8):
            if dec(st,a,b,6)[0]==c['sync']:
                s,sc=dec(st,a,b,77)
                if len(s)<77: continue
                v=0
                for ch in s[70:]: v=v*32+al.index(ch)
                res.append((v==zlib.crc32(s[6:70].encode()),sc,a,b,st,s[6:70]))
    res.sort();print(len(res),res[-3:])
    if res[-1][0]: open(D+'ans','w').write(res[-1][5]+'|'+','.join(f'{F[book[a][0]]}/{F[book[a][1]]}' for a in al))

def stage_08():
    c=json.load(open('st/8/0/inscriptions.json'));al=c['alphabet'];Ln=c['original_length']
    def ed(a,b):
        p=list(range(len(b)+1))
        for i,x in enumerate(a,1):
            q=[i]
            for j,y in enumerate(b,1): q.append(min(p[j]+1,q[-1]+1,p[j-1]+(x!=y)))
            p=q
        return p[-1]
    def nb(s):
        for i in range(len(s)+1):
            for a in al: yield s[:i]+a+s[i:]
            if i<len(s):
                yield s[:i]+s[i+1:]
                for a in al:
                    if a!=s[i]: yield s[:i]+a+s[i+1:]
    out=[]
    for r in sorted(c['records'],key=lambda r:r['index']):
        cp=r['copies'];sc=lambda s:sum(ed(s,x) for x in cp);seen={};h=[]
        for s in cp: seen[s]=1;heapq.heappush(h,(sc(s),s))
        f=None;it=0
        while h and not f and it<60:
            d,s=heapq.heappop(h);it+=1
            for t in {*nb(s),s}:
                if len(t)==Ln and zlib.crc32(t.encode())==r['crc32'] and all(ed(t,x)<=2 for x in cp): f=t;break
                if t not in seen:
                    seen[t]=1;q=sc(t)
                    if q<=d+1: heapq.heappush(h,(q,t))
        print(r['index'],f,it);out.append(f)
    open('st/8/0/ans','w').write(''.join(out))
    o=json.load(open('st/8/1/alignment.json'));A,B,S,D,I=(o[k] for k in('first','second','substitution','deletion','insertion'));n,m=len(A),len(B);INF=10**9
    print([k for k in o])
    G=[[INF]*(m+1) for _ in range(n+1)];G[n][m]=0
    def opts(i,j):
        r=[]
        if i<n: r.append((D[A[i]]+G[i+1][j],'D'))
        if j<m: r.append((I[B[j]]+G[i][j+1],'I'))
        if i<n and j<m: r.append((S[A[i]][B[j]]+G[i+1][j+1],'M'))
        return r
    for i in range(n,-1,-1):
        for j in range(m,-1,-1):
            if (i,j)!=(n,m): G[i][j]=min(opts(i,j))[0]
    i=j=0;s=''
    while (i,j)!=(n,m):
        k=min(opts(i,j))[1];s+=k;i+=k!='I';j+=k!='D'
    print(G[0][0],s);open('st/8/1/ans','w').write(f'{G[0][0]}|{s}')

def stage_09():
    c=json.load(open('st/9/0/press.json'));W=c['weights'];T=sum(W);al=c['alphabet']
    x=Fr(int(c['tag_hex'],16),2**c['denominator_power']);s=''
    for _ in range(c['length']):
        y=x*T;a=0
        for i,w in enumerate(W):
            if y<a+w: break
            a+=w
        s+=al[i];x=(y-a)/w
    print(s,zlib.crc32(s.encode())==c['crc32']);open('st/9/0/ans','w').write(s)
    c=json.load(open('st/9/1/impulse-calibration.json'));r=json.load(open('st/9/1/shuffled-ring.json'))
    A=np.array([t[0][1:]+[1] for t in c['trials']],float);b=np.array([t[1]-t[0][0] for t in c['trials']],float);n=len(b);print(n)
    rng=np.random.default_rng(0)
    while 1:
        i=rng.choice(n,9,replace=False)
        try: z=np.linalg.solve(A[i],b[i])
        except Exception: continue
        k=np.round(z)
        if (abs(A@k-b)<1e-6).sum()>=n-c['faults']: break
    k=[1]+[int(v) for v in k];print(k)
    S=r['samples'];N=len(S)
    for rot in range(N):
        y=S[rot:]+S[:rot];h=r['history_oldest_first'][:];ok=1
        for v in y:
            m=v-k[9]-sum(k[j]*h[-j] for j in range(1,9))
            if not 32<=m<127: ok=0;break
            h.append(m)
        if ok:
            m=bytes(h[8:]);print(rot,m,zlib.crc32(m)==r['message_crc32'])
            if zlib.crc32(m)==r['message_crc32']: open('st/9/1/ans','w').write(m.decode()+'|'+','.join(map(str,k)))

def stage_10():
    D='st/10/0/'
    F=json.load(open(D+'assembler-fixtures.json'))['fixtures'];best=None
    for pm in itertools.permutations(range(3)):
        V=[collections.Counter(bytes.fromhex(f['packed'])[i]^f['logical'][pm[i]] for f in F).most_common(1)[0] for i in range(3)]
        k=(min(v[1] for v in V),pm,[v[0] for v in V]);best=max(best,k) if best else k
    _,pm,ms=best;print(best,len(F))
    def unp(b):
        r=[]
        for i in range(0,len(b),3):
            l=[0]*3
            for j in range(3): l[pm[j]]=b[i+j]^ms[j]
            r.append(l)
        return r
    T=[(bytes.fromhex(t['before']),unp(bytes.fromhex(t['packed_stream'])),bytes.fromhex(t['exported_after'])) for t in json.load(open(D+'compound-traces.json'))['traces']]
    C=[[sum(b[i]==e[j] for b,_,e in T) for i in range(16)] for j in range(16)]
    ex=[max(range(16),key=lambda i:C[j][i]) for j in range(16)];print(ex,sorted(ex)==list(range(16)))
    N=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX'];ops=sorted({o for _,p,_ in T for o,_,_ in p});print(ops)
    rol=lambda x,n:((x<<n)|(x>>(8-n)))&255 if n else x
    def step(r,n,a,b):
        a%=16
        if n=='XOR': r[a]^=b
        elif n=='ADD': r[a]=(r[a]+b)&255
        elif n=='ROL': r[a]=rol(r[a],b%8)
        elif n=='SWAP': b%=16;r[a],r[b]=r[b],r[a]
        elif n=='MIX': r[a]=(r[a]+r[b%16])&255
        elif n=='MUL': r[a]=r[a]*(b|1)&255
        else: r[a]^=r[b%16]
    res=[]
    for p in itertools.permutations(N):
        m=dict(zip(ops,p));s=0;bad=0
        for b,pr,e in T:
            r=list(b)
            for o,x,y in pr: step(r,m[o],x,y)
            if [r[i] for i in ex]==list(e): s+=1
            else:
                bad+=1
                if bad>len(T)//2: break
        res.append((s,p))
    res.sort(reverse=True);print(len(T),res[:3]);m=dict(zip(ops,res[0][1]))
    P=unp(open(D+'program.bin','rb').read());print(len(P),{o for o,_,_ in P},max(a for _,a,_ in P))
    t=bytes.fromhex(json.load(open(D+'terminal.json'))['exported']);r=[0]*16
    for j,i in enumerate(ex): r[i]=t[j]
    fin=r[:]
    for o,a,b in reversed(P):
        n=m[o]
        if n in('XOR','SWAP','XORMIX'): step(r,n,a,b)
        elif n=='ADD': step(r,n,a,-b)
        elif n=='ROL': step(r,n,a,-b%8)
        elif n=='MIX': r[a]=(r[a]-r[b%16])&255; assert a!=b%16
        else: r[a]=r[a]*pow(b|1,-1,256)&255
    q=r[:]
    for o,a,b in P: step(q,m[o],a,b)
    assert q==fin
    a='|'.join([bytes(r).hex(),','.join(map(str,pm)),','.join(map(str,ms)),','.join(map(str,ex)),','.join(f'{o}:{m[o]}' for o in ops)])
    print(a);open(D+'ans','w').write(a)

def stage_10b():
    D='st/10/1/';b=json.load(open(D+'bench.json'));m=json.load(open(D+'mirrors.json'))
    r=[(sum((x*y+c-z)%p==0 for x,y,c,z in b['register_tests']),p) for p in range(b['prime_interval'][0],b['prime_interval'][1]+1) if isprime(p)]
    r.sort(reverse=True);print(r[:3],len(b['register_tests']));p=r[0][1]
    V=collections.Counter();t=b['tag_calibration']
    for i in range(len(t)):
        for j in range(i):
            g=(t[i][1]-t[j][1])*pow(t[i][0]-t[j][0],-1,p)%p;V[g,(t[i][1]-g*t[i][0])%p]+=1
    print(V.most_common(2));g,bi=V.most_common(1)[0][0]
    R=[((q['tag']-bi)*pow(g,-1,p)%p,*q['pair']) for q in m['rows']];X=[q[0] for q in R];d=m['degree'];e=m['corrupted_pairs']
    s=bw(X,[q[1]+q[2] for q in R],d,e,p);u=bw(X,[q[1]*q[2]%p for q in R],2*d,e,p)
    bad=sorted(x for x,a,c in R if (a+c-ev(s,x,p))%p);bad2=sorted(x for x,a,c in R if (a*c-ev(u,x,p))%p);print(bad,bad==bad2)
    Q=[0]*(2*d+1)
    for i in range(d+1):
        for j in range(d+1): Q[i+j]+=s[i]*s[j]
    Q=[(x-4*y)%p for x,y in zip(Q,u)]
    h=[0]*(d+1);h[d]=sqrt_mod(Q[2*d],p);iv=pow(2*h[d],-1,p)
    for k in range(d-1,-1,-1):
        h[k]=(Q[d+k]-sum(h[i]*h[d+k-i] for i in range(k+1,d)))*iv%p
    i2=pow(2,-1,p);f=[(a+c)*i2%p for a,c in zip(s,h)];gg=[(a-c)*i2%p for a,c in zip(s,h)]
    print(all(({ev(f,x,p),ev(gg,x,p)}=={a,c})!=(x in bad) for x,a,c in R))
    f,gg=sorted([f,gg]);J=lambda v:','.join(map(str,v))
    a=f'{p},{g},{bi}|{J(f)}|{J(gg)}|{J(bad)}';print(a);open(D+'ans','w').write(a)

def stage_11():
    o=json.load(open('st/11/0/observations.json'));m={(s,y):(i,n) for s,i,y,n in o['probes']};s=0;a=''
    for y in o['target']: i,s=m[s,y];a+=str(i)
    print(a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']);open('st/11/0/ans','w').write(a)
    c=json.load(open('st/11/1/fractional.json'));p=c['prime'];n,d,e=c['numerator_degree'],c['denominator_degree'],c['faults']
    M=[[pow(x,j,p) for j in range(n+e+1)]+[-y*pow(x,j,p)%p for j in range(d+e)]+[y*pow(x,d+e,p)%p] for x,y in c['rows']]
    s=gauss(M,p);NE=s[:n+e+1];DE=s[n+e+1:]+[1]
    bad=sorted(x for x,y in c['rows'] if ev(DE,x,p)==0);E=[1]
    for x in bad: E=[((E[i-1] if i else 0)-x*(E[i] if i<len(E) else 0))%p for i in range(len(E)+1)]
    N,r1=divmodp(NE,E,p);D,r2=divmodp(DE,E,p);print(len(bad),any(r1+r2),N,D)
    print(sorted(x for x,y in c['rows'] if (ev(N,x,p)-y*ev(D,x,p))%p)==bad)
    J=lambda v:','.join(map(str,v));open('st/11/1/ans','w').write(f'{J(N)}|{J(D)}|{J(bad)}')

def stage_12():
    c=json.load(open('st/12/0/experiments.json'));print([k for k in c],len(c['calibration']))
    F={'ADD':lambda a,b:a+b,'SUB':lambda a,b:a-b,'MUL':lambda a,b:a*b,'XOR':lambda a,b:a^b,'ROL':lambda a,b:(a<<(b%8))|(a>>(8-b%8)),'MIX':lambda a,b:3*a+5*b}
    def run(e,m):
        s=[]
        for t in e:
            if isinstance(t,str): b=s.pop();a=s.pop();s.append(F[m[t]](a,b)&255)
            else: s.append(t)
        assert len(s)==1;return s[0]
    r=sorted(((sum(run(q['expression'],dict(zip(c['operators'],p)))==q['result'] for q in c['calibration']),p) for p in itertools.permutations(F)),reverse=True);print(r[:2])
    m=dict(zip(c['operators'],r[0][1]));mn=[v for k,v in c.items() if k not in('operators','faults','calibration')][0]
    s=''.join(chr(run(e if isinstance(e,list) else e['expression'],m)) for e in mn);print(s)
    open('st/12/0/ans','w').write(s+'|'+','.join(f'{k}:{m[k]}' for k in sorted(m)))
    c=json.load(open('st/12/1/placement.json'));n=11
    A=lambda n,M:'static const int %s[11][11]={%s};'%(n,','.join('{'+','.join(str(-1 if v is None else v) for v in r)+'}' for r in M))
    open('q.c','w').write('#include <stdio.h>\n'+A('D',c['distance'])+A('P',c['placement'])+A('W',c['interaction'])+'''
    int best=1<<30,cnt,p[11],bp[11];
    void go(int i,int u,int c){if(c>best)return;if(i==11){if(c<best){best=c;cnt=0;}cnt++;for(int k=0;k<11;k++)bp[k]=p[k];return;}
    for(int s=0;s<11;s++)if(!(u>>s&1)&&P[i][s]>=0){int x=c+P[i][s];for(int j=0;j<i;j++)x+=W[i][j]*D[s][p[j]];p[i]=s;go(i+1,u|1<<s,x);}}
    int main(){go(0,0,0);for(int i=0;i<11;i++)printf("%d%s",bp[i],i<10?",":"|");printf("%d %d",best,cnt);}''')
    subprocess.run('gcc -O3 q.c -o q',shell=True,check=True);o=subprocess.check_output('./q',text=True);print(o);open('st/12/1/ans','w').write(o.split()[0])

def stage_13():
    G=collections.defaultdict(list)
    for f in glob.glob('st/13/0/shards_*'):
        b=open(f,'rb').read();G[b[:10]].append((f.split('shards_')[1][:-4],b[10],struct.unpack('>20H',b[11:51])))
    print({k:len(v) for k,v in G.items()});p=257;bad=[];ch={}
    for g,S in G.items():
        c=[bw([s[1] for s in S],[s[2][k] for s in S],7,2,p) for k in range(20)]
        b=[s[0] for s in S if any(ev(c[k],s[1],p)!=s[2][k] for k in range(20))];assert len(b)==2;bad+=b
        r=bytes(c[k][i] for i in range(8) for k in range(20));n=r[1]
        assert zlib.crc32(r[:2+n])==struct.unpack('>I',r[2+n:6+n])[0] and not any(r[6+n:]);ch[r[0]]=r[2:2+n].decode()
    print(sorted(ch));a=''.join(ch[i] for i in sorted(ch))+'|'+','.join(sorted(bad));print(a);open('st/13/0/ans','w').write(a)
    c=json.load(open('st/13/1/gate-experiments.json'))
    for g in c['gates']:
        r=sorted((sum((((t-a)%p)<s)!=bool(v) for t,v in g['observations']),p,a,s) for p in range(c['period_range'][0],c['period_range'][1]+1) for a in range(p) for s in range(1,p));print(g['gate'],g['faults'],r[:2])
    n=json.load(open('st/13/1/network.json'));print({k:v for k,v in n.items() if k!='edges'},len(n['edges']))

def stage_13b():
    c=json.load(open('st/13/1/gate-experiments.json'));n=json.load(open('st/13/1/network.json'));S={}
    for g in c['gates']:
        r=min((sum((((t-a)%p)<s)!=bool(v) for t,v in g['observations']),p,a,s) for p in range(3,10) for a in range(p) for s in range(1,p));S[g['gate']]=r[1:]
    E=collections.defaultdict(list);N=n['nodes'];ix={x:i for i,x in enumerate(N)}
    dag=all(ix[e[1]]<ix[e[2]] for e in n['edges']);print('dag',dag)
    for e in n['edges']: E[e[1]].append(e)
    c1,c2=n['checkpoints'];lab=collections.defaultdict(list);tot=0
    lab[N[0]]=[(0,0,0,0,(N[0],),'',(-1,0,0,False))]
    assert dag
    for u in N:
        G=collections.defaultdict(list)
        for l in sorted(lab[u]): 
            k=l[6];ok=True
            for m in G[k]:
                if m[0]<=l[0] and m[1]<=l[1] and m[2]<=l[2] and m[3]<=l[3] and (m[0]<l[0] or (m[4],m[5])<=(l[4],l[5])): ok=False;break
            if ok: G[k].append(l)
        L=[l for v in G.values() for l in v];tot+=len(L);lab[u]=L
        if u==N[-1]: break
        for co,t,en,ri,pa,vid,(col,mask,v,s2) in L:
            for id,_,w,toll,du,e,r,cl,g in E[u]:
                p,a,s=S[g];d=t
                while (d-a)%p>=s: d+=1
                if d+du>n['deadline'] or en+e>n['energy'] or ri+r>n['risk']: continue
                fee=n['change_fee'] if col not in(-1,cl) else 0
                for use in ((0,1) if v==1 and cl==n['permit_color'] else (0,)):
                    q=max(0,toll-n['permit_discount']) if use else toll
                    nv=2 if use else v
                    if w==c1 and nv==0: nv=1
                    lab[w].append((co+q+fee,d+du,en+e,ri+r,pa+(w,),id if use else vid,(cl,mask|1<<cl,nv,s2 or w==c2)))
    F=sorted(l for l in lab[N[-1]] if l[6][1]==15 and l[6][2]==2 and l[6][3])
    F.sort(key=lambda l:(l[0],l[1],l[4],l[5]));print(tot,F[:3]);b=F[0]
    a=';'.join(f'{g}:{p},{q},{s}' for g,(p,q,s) in sorted(S.items()))+'|'+'>'.join(b[4])+f'|{b[5]}|{b[0]}|{b[1]}';print(a);open('st/13/1/ans','w').write(a)

def stage_14():
    D='st/14/0/';c=json.load(open(D+'compound-traces.json'));r=json.load(open(D+'recording.json'));S=c['states'];I=c['input_symbols']
    O=collections.defaultdict(collections.Counter);V=collections.defaultdict(collections.Counter)
    for t in c['traces']: O[t['start'],t['inputs'][0]][t['outputs'][0]]+=1
    print(len(O),max(len(v) for v in O.values()));O={k:v.most_common(1)[0][0] for k,v in O.items()}
    for t in c['traces']:
        i,o=t['inputs'],t['outputs']
        if len(i)>1:
            for n in S: V[t['start'],i[0]][n]+=O[n,i[1]]==o[1]
        else: V[t['start'],i[0]][t['end']]+=100
    print([v.most_common(2) for v in V.values()][:6]);T={k:v.most_common(1)[0][0] for k,v in V.items()}
    bad=0
    for t in c['traces']:
        s=t['start']
        for j,x in enumerate(t['inputs']):
            if O[s,x]!=t['outputs'][j] and j!=1: bad+=1
            s=T[s,x]
        bad+=s!=t['end']
    print('inconsistent',bad,len(c['traces']))
    s=r['initial'];a=''
    for y in r['encoded']:
        x=next(x for x in I if O[s,x]==y);a+=x;s=T[s,x]
    print(a,s==r['terminal'],zlib.crc32(a.encode())==r['crc32'])
    tab='\n'.join(f'{s},{x},{O[s,x]},{T[s,x]}' for s in S for x in I);print(tab[:40])
    open(D+'ans','w').write(a+'|'+hashlib.sha256(tab.encode()).hexdigest())
    n=json.load(open('st/14/1/network.json'));print({k:v for k,v in n.items() if k not in('edges','nodes')})
    ed=[tuple(e[:8])+(tuple(e[8:11]),) for e in n['edges']]
    b=route(n['nodes'],ed,{e[8]:e[8] for e in ed},*n['checkpoints'],n['energy'] if 'energy' in n else n['energy_budget'],n['risk'] if 'risk' in n else n['risk_budget'],n['deadline'],n['permit_color'],n['permit_discount'],n.get('change_fee',n.get('transfer_fee')),max(e[7] for e in ed)+1)
    a='>'.join(b[4])+f'|{b[5]}|{b[0]}|{b[1]}';print(a);open('st/14/1/ans','w').write(a)

def stage_15a():
    c=json.load(open('st/15/0/samples.json'));R=c['rows'];X=np.array([r['features'] for r in R],float);y=np.array([r['output'] for r in R],float);n=len(R);k=c['corrupt_rows']
    rng=np.random.default_rng(1);sol=set();P=list(itertools.combinations(range(6),2))
    AA={p:np.column_stack([np.ones(n),X,X[:,p[0]]*X[:,p[1]]]) for p in P}
    for it in range(3000):
        for p in P:
            A=AA[p];idx=np.array([rng.choice(n,8,replace=False) for _ in range(20)])
            try: z=np.linalg.solve(A[idx],y[idx][...,None])[...,0]
            except Exception: continue
            z=np.round(z)
            for q in z[(abs(z)<=c['bound']).all(1)]:
                if (abs(A@q-y)>.5).sum()<=k: sol.add((p,tuple(int(v) for v in q)))
        if sol and it>50: break
    print(it,sol);(p,q),=sol
    bad=sorted(r['id'] for r,e in zip(R,abs(AA[p]@np.array(q)-y)>.5) if e);print(len(bad))
    a=f'{p[0]},{p[1]}|'+','.join(map(str,q))+'|'+','.join(bad);print(a);open('st/15/0/ans','w').write(a)

def stage_15b():
    D='st/15/1/';B,C,M=[json.load(open(D+f+'.json')) for f in('balances','clearing','merchant')]
    def dd(L):
        d={}
        for x in L:
            assert d.setdefault(x['id'],x)==x
        return list(d.values())
    off=collections.defaultdict(collections.Counter)
    for c in C['clock_calibration']: off[c['terminal']][c['raw']-c['trusted']]+=1
    print({k:v.most_common(2) for k,v in off.items()});off={k:v.most_common(1)[0][0] for k,v in off.items()}
    cv=lambda r,a:(2*C['rates'][r][0]*a+C['rates'][r][1])//(2*C['rates'][r][1])
    P,K,R=dd(M['events']),dd(C['credits']),dd(M['refunds']);print(len(P),len(K),len(R))
    g=collections.defaultdict(lambda:([],[]))
    for p in P: g[p['terminal'],p['auth'],p['rate'],cv(p['rate'],p['minor'])][0].append((p['time'],p['id'],p))
    for k in K: g[k['terminal'],k['auth'],k['rate'],k['settled_minor']][1].append((k['raw_time']-off[k['terminal']],k['id'],k))
    b=dict(B['opening']);dst={};amb=0
    for key,(a,c) in g.items():
        a.sort(key=lambda x:x[:2]);c.sort(key=lambda x:x[:2]);assert len(a)==len(c)
        for (t,_,p),(u,_,k) in zip(a,c):
            assert u-t in(0,1),(key,t,u);dst[p['id']]=(p,k['destination']);b[p['source']]-=p['minor'];b[k['destination']]+=k['settled_minor']
        amb+=len({x[0] for x in a})<len(a)or len({x[0] for x in c})<len(c)
    for r in R:
        p,d=dst[r['payment']];b[p['source']]+=r['minor'];b[d]-=cv(p['rate'],r['minor'])
    o=[(k,B['reported_close'][k]-b[k]) for k in sorted(b) if B['reported_close'][k]!=b[k]];print('ties',amb,len(o))
    a=','.join(f'{k}:{v}' for k,v in o);print(a);open(D+'ans','w').write(a)

def stage_16():
    o=json.load(open('st/16/0/observations.json'));print({k:str(v)[:300] for k,v in o.items() if k!='probes'},len(o['probes']))
    mp=[]
    for j in range(7):
        b=max((collections.Counter(a[i]^e[j] for a,e in o['probes']).most_common(1)[0][::-1],i) for i in range(7));mp.append((b[1],b[0][1]));print(j,b)
    s=b''
    for t in o['target']:
        d=[None]*7
        for j,v in enumerate(t):
            if v is not None and v>=0: d[mp[j][0]]=v^mp[j][1]
        x=0
        for v in d: x^=v or 0
        assert d.count(None)==1;d[d.index(None)]=x;s+=bytes(d[:6])
    a=s.decode();print(a,hashlib.sha256(s).hexdigest()==o.get('answer_sha256'));open('st/16/0/ans','w').write(a)
    c=json.load(open('st/16/1/sensor.json'));I=c['impulses'];T=len(I);print(T,len(c['readings']))
    sol=[]
    R=[(r['tick'],r['sensor']) for r in c['readings']];n=len(R);ks=range(c['clock_shifts'][0],c['clock_shifts'][1]+1)
    for d in range(c['divisors'][0],c['divisors'][1]+1):
        for vf in range(c['final_velocity_bounds'][0],c['final_velocity_bounds'][1]+1):
            x,v=c['final_position'],vf;X=[0]*T;ok=1
            for t in range(T-1,-1,-1):
                X[t]=x;x-=v;v=v-I[t]+x//d
                if abs(x)>10**7: ok=0;break
            if not ok or not(c['initial_x_bounds'][0]<=x<=c['initial_x_bounds'][1] and c['initial_v_bounds'][0]<=v<=c['initial_v_bounds'][1]): continue
            for k in ks:
                if any(not 0<=t+k<T for t,_ in R): 
                    continue
                for g in c['gain_options']:
                    b,m=collections.Counter(s-g*X[t+k] for t,s in R).most_common(1)[0]
                    if m>=n-c['corrupt_count'] and abs(b)<=600: sol.append((x,v,d,vf,k,g,b,sorted(t for t,s in R if s!=g*X[t+k]+b)))
    print(sol)
    if len(sol)==1: z=sol[0];open('st/16/1/ans','w').write(','.join(map(str,z[:7]))+'|'+','.join(map(str,z[7])))

def stage_17():
    c=json.load(open('st/17/0/partition.json'));n=c['vertices'];print([k for k in c],len(c['quotas']))
    Q=[(sum(1<<v for v in q['vertices']),q['left_count']) for q in c['quotas']];best=None;f=0
    for L in itertools.combinations(range(1,n),c['left_size']-1):
        m=1
        for v in L: m|=1<<v
        if all((m&a).bit_count()==b for a,b in Q):
            f+=1;w=sum(w for a,b,w in c['edges'] if (m>>a^m>>b)&1);k=(w,(0,)+L)
            if best is None or k<best: best=k
    print(f,best);open('st/17/0/ans','w').write(f'{best[0]}|'+','.join(map(str,best[1])))
    o=json.load(open('st/17/1/observations.json'));G=collections.defaultdict(list)
    for s,k,p,b,crc in o['rows']: G[s,k,p,crc].append(b)
    out=b''
    for (s,k,p,crc),R in sorted(G.items()):
        r=set()
        for b in itertools.product(*[sorted({x[j] for x in R}) for j in range(8)]):
            if any(sum(x!=y for x,y in zip(b,z))>2 for z in R): continue
            q=p;m=bytearray()
            for x in b: q=x^k^q;m.append(q)
            if zlib.crc32(m)==crc: r.add(bytes(m))
        print(s,r);(z,)=r;out+=z
    print(out,hashlib.sha256(out).hexdigest()==o.get('answer_sha256'));open('st/17/1/ans','w').write(out.decode())

def stage_18():
    D='st/18/0/';c=json.load(open(D+'calibration.json'));A=json.load(open(D+'instrument-a.json'));B=json.load(open(D+'instrument-b.json'))
    F=c['feature_pairs'];pm=[max(range(8),key=lambda i:sum(p['canonical'][i]==p['sensor_b'][j] for p in F)) for j in range(8)]
    print(pm,sorted(pm)==list(range(8)),sum([p['canonical'][i] for i in pm]!=p['sensor_b'] for p in F))
    q=c['quantum'];r=sorted(((sum((g*l['level']+b)//q*q!=l['reading'] for l in c['gain_calibration']),g,b) for g in c['gain_options'] for b in range(c['bias_bounds'][0],c['bias_bounds'][1]+1)));print(r[:4])
    X=np.array([[1]+x['features'] for x in A['rows']],float);y=np.array([x['reading'] for x in A['rows']],float);rng=np.random.default_rng(0);mod=collections.Counter()
    for _ in range(400):
        i=np.array([rng.choice(48,9,replace=False) for _ in range(500)]);z=np.linalg.solve(X[i]+1e-12*rng.random((500,9,9)),y[i][...,None])[...,0];k=np.round(z)
        for w in k[(abs(z-k)<1e-3).all(1)&(abs(k)<=27).all(1)]: mod[tuple(int(v) for v in w)]=int((abs(X@w-y)<.5).sum())
    print(mod.most_common(4))
    bx=[]
    for x in B['rows']:
        v=[0]*8
        for j,i in enumerate(pm): v[i]=x['features'][j]
        bx.append(v)
    for m,n in mod.most_common(4):
        for e,g,b in r[:6]:
            bad=[x['id'] for x,v in zip(B['rows'],bx) if (g*(m[0]+sum(s*t for s,t in zip(m[1:],v)))+b)//q*q!=x['reading']]
            print(m,n,g,b,e,len(bad))
            if n==48-A['bad_count'] and len(bad)==B['bad_count'] and e==c['gain_faults']:
                ba=[x['id'] for x in A['rows'] if m[0]+sum(s*t for s,t in zip(m[1:],x['features']))!=x['reading']]
                J=lambda v:','.join(map(str,v));a=f'{J(m)}|{J(pm)}|{g},{b}|{J(sorted(ba+bad))}';print('ANS',a);open(D+'ans','w').write(a)

def stage_18b():
    o=json.load(open('st/18/1/observations.json'));C=collections.defaultdict(list)
    for ch,t,l in o['tie_points']: C[ch].append((t,l))
    M={}
    for ch,P in C.items():
        best=None
        for a,b,c in itertools.combinations(P,3):
            if len({a[0],b[0],c[0]})<3: continue
            s1=Fr(b[1]-a[1],b[0]-a[0]);s2=Fr(c[1]-a[1],c[0]-a[0]);A=(s2-s1)/(c[0]-b[0])
            if A.denominator!=1 or A<=0: continue
            B=s1-A*(a[0]+b[0]);D=a[1]-A*a[0]**2-B*a[0]
            if B.denominator!=1: continue
            k=sum(A*t*t+B*t+D==l for t,l in P)
            if best is None or k>best[0]: best=(k,int(A),int(B),int(D))
        print(ch,len(P),best);M[ch]=best[1:]
    tg=o.get('target') or o.get('targets');r=[]
    for ch,l in tg:
        A,B,D=M[ch];s=[t for t in range(100000) if A*t*t+B*t+D==l];assert len(s)==1,(ch,l,s);r.append(s[0])
    a=','.join(map(str,r));print(a,hashlib.sha256(a.encode()).hexdigest()==o.get('answer_sha256'));open('st/18/1/ans','w').write(a)

def stage_19():
    f=json.load(open('st/19/1/foundry.json'));W,H=f['width'],f['height'];ho={tuple(x) for x in f['holes']}
    def place(id):
        s=f['pieces'][id];an=tuple(f['anchors'][id]);r=set()
        for k in range(8):
            q=[(x,y) for x,y in s]
            if k&4: q=[(-x,y) for x,y in q]
            for _ in range(k&3): q=[(-y,x) for x,y in q]
            for x0,y0 in q:
                z=frozenset((x-x0+an[0],y-y0+an[1]) for x,y in q)
                if all(0<=x<W and 0<=y<H and (x,y) not in ho for x,y in z): r.add(z)
        return r
    P={i:place(i) for i in f['pieces']};cells={(x,y) for x in range(W) for y in range(H)}-ho;print(len(cells),sum(len(s) for s in f['pieces'].values()),{k:len(v) for k,v in P.items()})
    S=[]
    def go(left,free,ch):
        if not left:
            if not free: S.append(dict(ch))
            return
        o={i:[z for z in P[i] if z<=free] for i in left};i=min(o,key=lambda i:len(o[i]))
        cov=set().union(*[z for v in o.values() for z in v])
        if free-cov: return
        for z in o[i]: go(left-{i},free-z,ch+[(i,z)])
    go(frozenset(P),frozenset(cells),[]);print(len(S))
    a='|'.join(i+':'+','.join(f'{x}.{y}' for x,y in sorted(S[0][i],key=lambda c:(c[1],c[0]))) for i in sorted(S[0]));print(a);open('st/19/1/ans','w').write(a)

def stage_19b():
    j=json.load(open('st/19/0/observations.json'))
    for J in (sorted(j['journal']),):
        d={k:bytes.fromhex(v) for k,v in j['initial'].items()};C={}
        for _,op,*a in J:
            if op=='checkpoint': C[a[0]]=dict(d)
            elif op=='rollback': d=dict(C[a[0]])
            elif op=='rename': d[a[1]]=d.pop(a[0])
            else:
                b=bytearray(d[a[0]])
                for i,x in enumerate(bytes.fromhex(a[2])): b[a[1]+i]^=x
                d[a[0]]=bytes(b)
        h=d[j['target']];print(h.hex(),hashlib.sha256(h).hexdigest()==j['answer_sha256'],hashlib.sha256(h.hex().encode()).hexdigest()==j['answer_sha256'])
    open('st/19/0/ans','w').write(h.hex())

def stage_20():
    D='st/20/0/';cap=json.load(open(D+'captures.json'));cal=json.load(open(D+'channel-calibration.json'));R={}
    got={r['channel']:r['captured'] for r in cap['records']}
    for c in cal['channels']:
        p=c['modulus'];V=collections.Counter();t=c['test_vectors']
        for i in range(len(t)):
            for j in range(i):
                if (t[i][0]-t[j][0])%p: g=(t[i][1]-t[j][1])*pow(t[i][0]-t[j][0],-1,p)%p;V[g,(t[i][1]-g*t[i][0])%p]+=1
        (g,b),k=V.most_common(1)[0];assert k>=len(t)-4
        if g and got[c['channel']]<p: R[c['channel']]=(p,(got[c['channel']]-b)*pow(g,-1,p)%p)
    random.seed(1);K=list(R);
    while 1:
        s=random.sample(K,17);M=1;x=0
        for k in s: p,r=R[k];x+=M*((r-x)*pow(M,-1,p)%p);M*=p
        if x<1<<150: break
    print(x,hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==cap['sha256']);bad=sorted(k for k in got if k not in R or x%R[k][0]!=R[k][1]);print(bad)
    open(D+'ans','w').write(f'{x}|'+','.join(bad))
    o=json.load(open('st/20/1/observations.json'));p=o['p'];P=o['probes'];print({k:str(v)[:500] for k,v in o.items() if k!='probes'},len(P));A=[];b=[]
    for j in range(6):
        best=(0,)
        for _ in range(300):
            s=random.sample(P,7);z=gauss([x+[1,y[j]] for x,y in s],p)
            if z is None: continue
            k=sum((sum(u*v for u,v in zip(z,x))+z[6]-y[j])%p==0 for x,y in P)
            if k>best[0]: best=(k,z)
            if k>=len(P)-0: break
        print(j,best[0]);A.append(best[1][:6]);b.append(best[1][6])
    out=[]
    for t in o['target']: out+=gauss([A[i]+[(t[i]-b[i])%p] for i in range(6)],p)
    while out[-1]==0: out.pop()
    s=bytes(out).decode();print(s,hashlib.sha256(s.encode()).hexdigest()==o.get('answer_sha256'));open('st/20/1/ans','w').write(s)

def stage_21():
    c=json.load(open('st/21/0/binary-calibration.json'));w=c['width'];T=c['traces'];print({k:v for k,v in c.items() if k!='traces'},len(T));A=[];b=0
    for j in range(w):
        f=np.zeros(1<<w,np.int32)
        for x,y in T: f[x]+=1-2*(y>>j&1)
        f=f.reshape((2,)*w)
        for ax in range(w): f=np.stack([f.take(0,ax)+f.take(1,ax),f.take(0,ax)-f.take(1,ax)],ax)
        f=f.ravel();o=np.argsort(-abs(f))[:2];A.append(int(o[0]));b|=int(f[o[0]]<0)<<j
        if j<3 or f[o[0]]==-f[o[1]]: print(j,f[o])
    cap=[v for k,v in c.items() if k not in('width','traces') and isinstance(v,list)][0]
    def solve(y):
        y^=b;R=[(A[i],y>>i&1) for i in range(w)];x=0;piv=[]
        for col in range(w):
            k=next(i for i,r in enumerate(R) if r[0]>>col&1);m,v=R.pop(k)
            R=[(a^m,z^v) if a>>col&1 else (a,z) for a,z in R];piv=[(q,(a^m,z^v) if a>>col&1 else (a,z)) for q,(a,z) in piv]+[(col,(m,v))]
        return sum(v<<q for q,(m,v) in piv)
    r=[solve(y) for y in cap];assert all(sum(((x&A[i]).bit_count()&1)<<i for i in range(w))^b==y for x,y in zip(r,cap))
    a=','.join(f'{x:05x}' for x in r);print(a);open('st/21/0/ans','w').write(a)
    D='st/21/1/';card=json.load(open(D+'mural-card.json'));n=card['size'];thr=card['threshold'];I={}
    for f in glob.glob(D+'tiles_*'):
        q=open(f,'rb').read().split(b'\n',3);W,H=map(int,q[1].split());I[f.split('tiles_')[1][:-4]]=np.frombuffer(q[3],np.uint8).reshape(H,W,3).astype(int)
    E={}
    for t,im in I.items():
        for k in range(4):
            m=np.rot90(im,-k);e=[m[0,1:-1],m[1:-1,-1],m[-1,1:-1][::-1],m[1:-1,0][::-1]]
            E[t,k]=(e,[bool(x.max()<=6) for x in e])
    K=list(E);mt={}
    def fit(a,sa,b,sb):
        if E[a][1][sa] or E[b][1][sb]: return False
        return abs(E[a][0][sa]-E[b][0][sb][::-1]).sum()<=thr
    R={a:{b for b in K if b[0]!=a[0] and fit(a,1,b,3)} for a in K};Dn={a:{b for b in K if b[0]!=a[0] and fit(a,2,b,0)} for a in K};print(sum(map(len,R.values()))/len(K))
    S=[]
    def go(i,G,used):
        if i==n*n: S.append(G[:]);return
        r,q=divmod(i,n);C=None
        if q: C=R[G[-1]]
        if r: C=Dn[G[i-n]] if C is None else C&Dn[G[i-n]]
        if C is None: C=[k for k in K if k[0]==card['anchor']]
        for k in C:
            if k[0] in used: continue
            d=E[k][1]
            if d==[r==0,q==n-1,r==n-1,q==0]: go(i+1,G+[k],used|{k[0]})
    go(0,[],frozenset());print(len(S));a=','.join(f'{t}:{k}' for t,k in S[0]);print(a);open(D+'ans','w').write(a)

def stage_22():
    D='st/22/0/';c=json.load(open(D+'calibration.json'));cap=json.load(open(D+'capture.json'));p=c['modulus'];S=c['samples'];print({k:v for k,v in c.items() if k not in('samples','channel_labels')},len(S))
    pm=[max(range(6),key=lambda i:sum(l['canonical'][i]==l['exported'][j] for l in c['channel_labels'])) for j in range(6)];print(pm,sum([l['canonical'][i] for i in pm]!=l['exported'] for l in c['channel_labels']))
    random.seed(2);best=(0,)
    for _ in range(4000):
        s=random.sample(S,7);Z=[gauss([x['stimulus']+[1,x['exported'][j]] for x in s],p) for j in range(6)]
        if None in Z: continue
        bad=[x['id'] for x in S if any((sum(u*v for u,v in zip(z,x['stimulus']))+z[6]-e)%p for z,e in zip(Z,x['exported']))]
        if len(S)-len(bad)>best[0]: best=(len(S)-len(bad),Z,bad)
        if len(bad)<=9: break
    _,Z,bad=best;print(len(bad),bad);prev=cap['initial_feedback'];s=''
    for b in cap['blocks']:
        x=gauss([z[:6]+[(e-z[6])%p] for z,e in zip(Z,b)],p);s+=''.join(cap['alphabet'][(u-v)%p] if (u-v)%p<32 else '?' for u,v in zip(x,prev))
        prev=[0]*6
        for j in range(6): prev[pm[j]]=b[j]
    print(s,zlib.crc32(s.encode())==cap['crc32'])
    if zlib.crc32(s.encode())!=cap['crc32']:
        for k in range(1,6): print(k,zlib.crc32(s[:-k].encode())==cap['crc32'])
    open(D+'ans','w').write(s+'|'+','.join(sorted(bad)))
    D='st/22/1/';r=json.load(open(D+'receiver.json'));pi=np.fromfile(D+'pilot.i16','<i2').astype(float);x=np.fromfile(D+'capture.i16','<i2').astype(float)
    g=np.flatnonzero(np.diff(np.sign(pi)))+1;L=np.diff(np.concatenate([[0],g,[len(pi)]]));print(L[:60]);b=int(np.bincount(L).argmax());e=np.flatnonzero(L==b+1);P=int(e[0]+1);print(b,P,np.diff(e)[:5])
    nb=16+r['payload_bytes']*2*7;nc=nb*31;ln=np.full(nc,b);ln[P-1::P]+=1;of=np.concatenate([[0],np.cumsum(ln)]);print(of[-1],len(x))
    cs=np.concatenate([[0],np.cumsum(x)]);sy=np.array([2*int(v)-1 for v in r['sync']]);C=np.array(r['chip_candidates']);res=[]
    for st in range(r['start_interval'][0],r['start_interval'][1]+1):
        if st+of[-1]>len(x): break
        ch=np.diff(cs[st+of]).reshape(nb,31);d=ch@C.T
        for k in range(len(C)):
            q=d[:16,k]@sy;res.append((abs(q),q,st,k,d[:,k]))
    res.sort(key=lambda z:-z[0]);print([z[1:4] for z in res[:6]])
    for _,q,st,k,d in res[:12]:
        bits=(np.sign(q)*d>0).astype(int);cw=bits[16:].reshape(7,-1).T;o=[];fx=0
        for w in cw:
            w=list(w);sdr=0
            for i in range(7):
                if w[i]: sdr^=i+1
            if sdr: w[sdr-1]^=1;fx+=1
            o.append(w[2]*8+w[4]*4+w[5]*2+w[6])
        B=bytes(o[i]*16+o[i+1] for i in range(0,len(o),2));ok=zlib.crc32(B[:32])==int.from_bytes(B[32:],'big');print(st,k,''.join(map(str,bits[:16]))==r['sync'],fx,B,ok)
        if ok: open(D+'ans','wb').write(B[:32]);break

def stage_23():
    o=json.load(open('st/23/0/observations.json'));p=o['p'];n=17;print({k:str(v)[:300] for k,v in o.items() if k!='probes'},len(o['probes']))
    cir=lambda x:[[x[(i-j)%n] for j in range(n)] for i in range(n)]
    V=collections.Counter()
    for x,y in o['probes']:
        k=gauss([r+[y[i]] for i,r in enumerate(cir(x))],p)
        if k: V[tuple(k)]+=1
    print(V.most_common(2));k=list(V.most_common(1)[0][0]);s=[]
    for t in o['target']: s+=gauss([r+[t[i]] for i,r in enumerate(cir(k))],p)
    while s[-1]==0:s.pop()
    s=bytes(s).decode();print(s,hashlib.sha256(s.encode()).hexdigest()==o['answer_sha256']);open('st/23/0/ans','w').write(s)
    o=json.load(open('st/23/1/observations.json'));P=o['probes'];print({k:str(v)[:300] for k,v in o.items() if k!='probes'},len(P));m=[]
    for j in range(32):
        r=sorted((abs(sum((x>>i^y>>j)&1 for x,y in P)-len(P)/2),i) for i in range(32))[::-1];i=r[0][1];inv=sum((x>>i^y>>j)&1 for x,y in P)>len(P)/2;m.append((i,inv))
        if j<2:print(r[:2],len(P)/2)
    assert len({i for i,_ in m})==32
    s=b''.join(sum(((y>>j&1)^v)<<i for j,(i,v) in enumerate(m)).to_bytes(4,'little') for y in o['target']);print(s,hashlib.sha256(s).hexdigest()==o['answer_sha256']);open('st/23/1/ans','wb').write(s)

def stage_24():
    c=json.load(open('st/24/0/cargo.json'));w=c['weights'];n=len(w);inc=[0]*n
    for a,b in c['incompatibilities']: inc[a]|=1<<b;inc[b]|=1<<a
    bits=lambda m:[i for i in range(n) if m>>i&1]
    ok={}
    for m in range(1,1<<n):
        if sum(w[i] for i in bits(m))<=c['capacity'] and not any(inc[i]&m for i in bits(m)): ok[m]=bits(m)
    by={i:sorted((v,m) for m,v in ok.items() if v[0]==i) for i in range(n)}
    @functools.lru_cache(None)
    def f(m):
        if not m: return 0
        i=(m&-m).bit_length()-1;return 1+min(f(m&~q) for v,q in by[i] if q&~m==0)
    m=(1<<n)-1;k=f(m);o=[]
    while m:
        i=(m&-m).bit_length()-1;v,q=next((v,q) for v,q in by[i] if q&~m==0 and f(m&~q)==f(m)-1);o.append(v);m&=~q
    a=f'{k}|'+';'.join(','.join(map(str,v)) for v in o);print(a);open('st/24/0/ans','w').write(a)
    j=json.load(open('st/24/1/inventory.json'));print({k:v for k,v in j.items() if k!='items'},len(j['items']))
    I=sorted(j['items'],key=lambda x:x['id']);tk=[v for k,v in j.items() if k!='items']
    t=j.get('target') or j.get('audit') or j;M,F=t.get('mass') or t.get('total_mass'),t.get('flux') or t.get('total_flux');C=t.get('class_counts') or t.get('counts') or t.get('classes')
    if isinstance(C,dict): C=[C[str(i)] for i in range(5)]
    h=len(I)//2;B=1<<8;enc=lambda x:(x['mass'],x['flux'],B**x['class'])
    def subs(L):
        r=[(0,0,0)]
        for x in L: e=enc(x);r+=[(a+e[0],b+e[1],d+e[2]) for a,b,d in r]
        return r
    T=(M,F,sum(c*B**i for i,c in enumerate(C)));L=subs(I[:h]);R=subs(I[h:]);d={v:i for i,v in enumerate(L)};S=[]
    for i,v in enumerate(R):
        q=d.get(tuple(x-y for x,y in zip(T,v)))
        if q is not None: S.append(q|i<<h)
    print(len(S));a=','.join(x['id'] for i,x in enumerate(I) if S[0]>>i&1);print(a);open('st/24/1/ans','w').write(a)

def stage_25():
    j=json.load(open('st/25/0/chronology.json'));G=[]
    for i,g in enumerate(j['groups']):
        m=sorted(g['members']);assert g['slot_sum']==16*i+6
        G.append([dict(zip(m,p)) for p in itertools.permutations(range(4*i,4*i+4)) if sum((k+1)*q for k,q in enumerate(p))==g['weighted']])
    n=0
    for c in itertools.product(*G):
        P={k:v for d in c for k,v in d.items()}
        if all(P[a]<P[b] for a,b in j['precedence']):
            o=','.join(sorted(P,key=P.get));n+=1
            if zlib.crc32(o.encode())==j['order_crc32']: print('ok',o);open('st/25/0/ans','w').write(o)
    print(n)
    s=json.load(open('st/25/1/schedule.json'));J=s['jobs'];C=s['crews'];F=s['fees'];T=s['initial_travel'];TT=s['transfer_time'];TF=s['transfer_fee'];ch=s['travel_charge']
    O=[]
    for c,cr in enumerate(C):
        L=[]
        for a in range(14):
            for b in range(14):
                if a==b or None in(F[c][a],F[c][b],TF[a][b],TT[a][b]): continue
                x=max(J[a]['earliest'],cr['ready']+T[c][a]);y=x+J[a]['duration'];u=max(J[b]['earliest'],y+TT[a][b]);v=u+J[b]['duration']
                if y>J[a]['latest_finish'] or v>J[b]['latest_finish']: continue
                r=0;ok=1
                for k,p,q in((a,x,y),(b,u,v)):
                    if J[k]['equipment']: z=((1<<q)-(1<<p));ok&=not(r&z);r|=z
                if ok: L.append((F[c][a]+F[c][b]+TF[a][b]+T[c][a]*ch,(a,b),1<<a|1<<b,r))
        O.append(L)
    print([len(x) for x in O]);S={(0,0):(0,())}
    for L in O:
        N={}
        for (m,r),(co,v) in S.items():
            for f,p,q,z in L:
                if m&q or r&z: continue
                k=(m|q,r|z);w=(co+f,v+(p,));o=N.get(k)
                if o is None or w<o: N[k]=w
        S=N;print(len(S))
    b=min(S.values());a='|'.join(f'C{i:02}:J{x:02}>J{y:02}' for i,(x,y) in enumerate(b[1]))+f'|{b[0]}';print(a);open('st/25/1/ans','w').write(a)

def stage_26():
    c=json.load(open('st/26/0/projection.json'));M=c['measurements'];n=36;m=len(M);print({k:v for k,v in c.items() if k!='measurements'},m)
    bad=next(v for k,v in c.items() if k not in('width','height','max_cell','row_totals','column_totals','measurements'))
    A=np.array([x['mask'] for x in M]);b=np.array([x['reading'] for x in M]);RC=np.array([[int(i//6==r) for i in range(36)] for r in range(6)]+[[int(i%6==q) for i in range(36)] for q in range(6)]);t=c['row_totals']+c['column_totals']
    B=200;Z=np.zeros((12,m));I=np.eye(m)
    def sv(extra=None):
        co=[LinearConstraint(np.hstack([RC,Z]),t,t),LinearConstraint(np.hstack([A,-B*I]),-np.inf,b),LinearConstraint(np.hstack([A,B*I]),b,np.inf)]
        return milp(np.r_[np.zeros(n),np.ones(m)],constraints=co,integrality=np.ones(n+m),bounds=Bounds(0,np.r_[np.full(n,3),np.ones(m)]),options={'time_limit':500})
    r=sv();x=np.round(r.x[:n]).astype(int);d=[M[i]['id'] for i in range(m) if A[i]@x!=b[i]];print(r.status,r.fun,d,bad)
    a=''.join(map(str,x))+'|'+','.join(sorted(d));print(a);open('st/26/0/ans','w').write(a)
    o=json.load(open('st/26/1/observations.json'));p=10007;K=collections.defaultdict(list)
    for d,t,v in o['calibration']: K[d].append((t,v))
    C={}
    for d,P in K.items():
        C[d]=max((sum((g*t+f-v)%p==0 for t,v in P),g,f) for g in range(2,8) for f in {(v-g*t)%p for t,v in P});print(d,len(P),C[d])
    print({k:v for k,v in o.items() if k not in('calibration','logs')},len(o['logs']))
    V=collections.defaultdict(lambda:collections.defaultdict(set))
    for d,e,v in o['logs']:
        _,g,f=C[d]
        for t in range(1000,4001):
            if (g*t+f-v)%p==0: V[e][t].add(d)
    L=collections.Counter(e for _,e,_ in o['logs']);ev=[]
    for e in L:
        q=sorted(((len(s),t) for t,s in V[e].items()),reverse=True)[:2];print(e,L[e],q)
        if q: ev.append((q[0][1],e,q[0][0]))
    print(sorted(ev))
    json.dump(sorted(ev),open('ev26.json','w'))

    for k in range(1,7):
        a=','.join(e for t,e,n in sorted(ev) if n>=k)
        if hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']: open('st/26/1/ans','w').write(a);break

def stage_27():
    o=json.load(open('st/27/0/observations.json'));P=o['probes'];n=len(P);W=o['width'];print({k:v for k,v in o.items() if k!='probes'},n)
    X=[sum((x>>i&1)<<k for k,(x,y) in enumerate(P)) for i in range(W)];Y=[sum((y>>i&1)<<k for k,(x,y) in enumerate(P)) for i in range(W)];one=(1<<n)-1;mod=[]
    for i in range(W):
        bs=[] # (vec,combo)
        def red(v,c=0):
            for b,cb in bs:
                if v^b<v: v^=b;c^=cb
            return v,c
        for j in range(i): v,c=red(X[j],1<<j);bs.append((v,c)) if v else 0;bs.sort(reverse=True)
        v,c=red(one,1<<W);bs.append((v,c));bs.sort(reverse=True)
        t,tc=red(Y[i]^X[i]);S=[]
        if i<2: assert t==0;S=[(None,tc)]
        else:
            for a,b in itertools.combinations(range(i),2):
                v,c=red(X[a]&X[b])
                if v==t: S.append(((a,b),c^tc))
        assert len(S)==1,(i,len(S));mod.append(S[0])
    def inv(y):
        x=0
        for i,(pr,c) in enumerate(mod):
            b=(y>>i&1)^((c&x).bit_count()&1)^(c>>W&1)
            if pr: b^=(x>>pr[0])&(x>>pr[1])&1
            x|=b<<i
        return x
    assert all(inv(y)==x for x,y in P)
    for en in('little','big'):
        s=b''.join(inv(y).to_bytes(W//8,en) for y in o['target']);s=s.rstrip(b'\0');ok=hashlib.sha256(s).hexdigest()==o['answer_sha256'];print(en,s,ok)
        if ok: open('st/27/0/ans','wb').write(s)
    c=json.load(open('st/27/1/network.json'));print({k:(len(v) if isinstance(v,list) else v) for k,v in c.items()});L=c['label_calibration'];m=len(c['nodes'])
    pm=[max(range(m),key=lambda i:sum(a[i]==b[j] for a,b in L)) for j in range(m)];print(pm,sorted(pm)==list(range(m)),sum([a[i] for i in pm]!=b for a,b in L))
    pr=next(v for k,v in c.items() if k not in('nodes','label_calibration') and isinstance(v,list));print(str(pr[0])[:400]);pr=[list(q.values()) if isinstance(q,dict) else q for q in pr]
    pr=[q[-2:] for q in pr]
    A=np.array([q[0] for q in pr],float);B=np.array([q[1] for q in pr],float);print(A.shape)
    N=len(A);G=np.zeros((m,m),int)
    for j in range(m):
        bg=(abs(A).sum(1)+abs(B[:,j])).max()+1;I=np.eye(N)*bg
        ub=np.r_[np.ones(m),np.ones(N)];ub[pm[j]]=0
        r=milp(np.r_[np.zeros(m),np.ones(N)],constraints=[LinearConstraint(np.hstack([A,-I]),-np.inf,B[:,j]),LinearConstraint(np.hstack([A,I]),B[:,j],np.inf)],integrality=np.ones(m+N),bounds=Bounds(0,ub),options={'time_limit':60})
        G[pm[j]]=np.round(r.x[:m]);print(j,int((abs(A@G[pm[j]]-B[:,j])>.5).sum()),r.status,end='; ')
    print();print((G==G.T).all(),G.sum()//2)
    a=','.join(f'V{i:02}>V{k:02}' for i in range(m) for k in range(i+1,m) if G[i,k])+'|'+','.join(map(str,pm));print(a)
    if (G==G.T).all(): open('st/27/1/ans','w').write(a)

def stage_28():
    o=json.load(open('st/28/0/observations.json'));p=o['p'];L=dict(o['lane_calibration']);S=collections.defaultdict(list)
    for s,l,v in o['packets']: S[s].append((L[l],v))
    r=b''
    for s in sorted(S):
        P=S[s];c=gauss([[pow(x,j,p) for j in range(6)]+[v] for x,v in P],p);assert c,s;r+=bytes(c)
    print(r,hashlib.sha256(r).hexdigest()==o['answer_sha256']);open('st/28/0/ans','wb').write(r)
    c=json.load(open('st/28/1/parse.json'));t=c['terminals'];n=len(t);T={}
    for i in range(n):
        for a in c['symbols']: T[i,i+1,a]=(c['leaf_costs'][a][t[i]],f'{a}({t[i]})')
    for l in range(2,n+1):
        for i in range(n-l+1):
            for a,b,d,w in c['rules']:
                for k in range(i+1,i+l):
                    x=T.get((i,k,b));y=T.get((k,i+l,d))
                    if x and y:
                        z=(x[0]+y[0]+w,f'{a}({x[1]},{y[1]})');q=T.get((i,i+l,a))
                        if q is None or z<q: T[i,i+l,a]=z
    z=T[0,n,c['root']];a=f'{z[0]}|{z[1]}';print(a);open('st/28/1/ans','w').write(a)

def stage_29():
    c=json.load(open('st/29/0/echo-ranges.json'));V=collections.defaultdict(list)
    for a,b,h in c['replicates']: V[tuple(sorted((a,b)))].append(h)
    print({k:v for k,v in c.items() if k not in('leaves','replicates')},len(V),collections.Counter(max(collections.Counter(v).values()) for v in V.values()))
    D={k:collections.Counter(v).most_common(1)[0][0] for k,v in V.items()}
    cl={l:frozenset([l]) for l in c['leaves']};M=[];bad=0
    for h,ps in sorted((h,[k for k in D if D[k]==h]) for h in set(D.values())):
        s={cl[x] for k in ps for x in k};u=frozenset().union(*s);A=list(s)
        if len(s)!=2 or len(ps)!=len(A[0])*len(A[1]): bad+=1;print('odd',h,len(s),len(ps))
        for x in u: cl[x]=u
        M.append((h,u))
    print(len(M),bad);a=';'.join(f'{h}:'+','.join(sorted(u)) for h,u in M);open('st/29/0/ans','w').write(a)
    D='st/29/1/';A,H,O=[json.load(open(D+f+'.json')) for f in('amber','headers','obsidian')]
    for j in(A,H,O): print({k:(len(v) if isinstance(v,list) else v) for k,v in j.items()},str([v for k,v in j.items() if k not in('fragments','headers')])[:200])
    def off(j):
        s=next(v for k,v in j.items() if k not in('fragments','headers') and isinstance(v,list));q=collections.Counter()
        for x in s:
            x=list(x.values()) if isinstance(x,dict) else x;q[x]=0
        return s
    json.dump(1,open('/dev/null','w'))

def stage_29b():
    D='st/29/1/';A,H,O=[json.load(open(D+f+'.json')) for f in('amber','headers','obsidian')]
    q=collections.defaultdict(collections.Counter)
    for x in H['clock_calibration']: q[x['medium']][x['raw']-x['trusted']]+=1
    print(q);of={k:v.most_common(1)[0][0] for k,v in q.items()}
    def idx(j,o):
        d=collections.defaultdict(list)
        for f in j['fragments']: d[f['raw_time']-o].append(f['fragment'])
        return d
    a=idx(A,of['amber']);b=idx(O,of['obsidian']);V={}
    for h in H['headers']:
        pre=f"{h['id']}|{h['sequence']}|{h['time']}|".encode();s1=hashlib.sha256(pre);t=h['time']
        for x in {f for k in range(t-2,t+3) for f in a[k]}:
            for y in {f for k in range(t-2,t+3) for f in b[k]}:
                z=s1.copy();z.update((x+y+'|'+h['parent']).encode())
                if z.hexdigest()==h['digest']: V[h['digest']]=(h,x+y)
    print(len(V));g=H['terminal'];ch=[]
    while g!=H['genesis']: h,p=V[g];ch.append((h,p));g=h['parent']
    ch.reverse();print([h['sequence'] for h,_ in ch]);r=','.join(h['id'] for h,_ in ch)+'|'+hashlib.sha256(''.join(p for _,p in ch).encode()).hexdigest();print(r);open(D+'ans','w').write(r)

def stage_30():
    o=json.load(open('st/30/0/observations.json'));P=o['probes'];print({k:str(v)[:300] for k,v in o.items() if k!='probes'},len(P));n=7
    B=[(x[k:k+n],y[k:k+n]) for x,y in P for k in range(0,len(x),n)];pm=[];S=collections.defaultdict(collections.Counter)
    for j in range(n):
        r=[]
        for i in range(n):
            q=collections.defaultdict(collections.Counter)
            for x,y in B: q[x[i]][y[j]]+=1
            r.append((sum(v.most_common(1)[0][1] for v in q.values()),i,q))
        r.sort(key=lambda z:-z[0]);print(r[0][:2],r[1][:2],len(B));pm.append(r[0][1])
        for a,v in r[0][2].items(): S[a].update(v)
    I={v.most_common(1)[0][0]:a for a,v in S.items()};assert len(I)==len(S);t=o['target'];t=''.join(t) if isinstance(t,list) else t;s=''
    for k in range(0,len(t),n):
        d=[None]*n
        for j in range(n): d[pm[j]]=I[t[k+j]]
        s+=''.join(d)
    for L in (s,s.rstrip('A')):
        print(L,hashlib.sha256(L.encode()).hexdigest()==o['answer_sha256'])
    for k in range(0,7):
        if hashlib.sha256(s[:len(s)-k].encode()).hexdigest()==o['answer_sha256']: open('st/30/0/ans','w').write(s[:len(s)-k]);print('ok',k)
    c=json.load(open('st/30/1/clouds.json'));G=[tuple(g) for g in c['global']];out=[]
    for sc in sorted(c['scans'],key=lambda s:s['id']):
        b=[]
        for ax in itertools.permutations(range(3)):
            for sg in itertools.product((1,-1),repeat=3):
                L=[tuple(sg[i]*p[ax[i]] for i in range(3)) for p in sc['points']]
                q=collections.Counter(tuple(g[i]-l[i] for i in range(3)) for g in G for l in L).most_common(1)[0];b.append((q[1],ax,sg,q[0]))
        b.sort(reverse=True);print(sc['id'],len(sc['points']),b[0],b[1][0]);out.append(sc['id']+':'+','.join(map(str,b[0][1]+b[0][2]+b[0][3])))
    open('st/30/1/ans','w').write(';'.join(out))

def stage_31():
    o=json.load(open('st/31/0/observations.json'));f=[]
    for y,px,m in sorted(o['rows']):
        r=[p^m^17 for p in px];f+=r[::-1] if y%2 else r
    a=''.join(o['alphabet'][f[i]] for i in o['indices']);print(a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']);open('st/31/0/ans','w').write(a)
    c=json.load(open('st/31/1/automaton.json'));T,E,O=c['transition_cost'],c['emission_cost'],c['observations'];n=len(T);S=c['states']
    g=[0 if s==c['terminal'] else 10**9 for s in range(n)];G=[g]
    for x in reversed(O[1:]): g=[min(T[i][j]+E[j][x]+g[j] for j in range(n)) for i in range(n)];G.append(g)
    G.reverse();s=c['start'];tot=None;p=''
    for t,x in enumerate(O):
        v,j=min((T[s][j]+E[j][x]+G[t][j],j) for j in range(n));tot=v if tot is None else tot;p+=S[j];s=j
    a=f'{tot}|{p}';print(a,s==c['terminal']);open('st/31/1/ans','w').write(a)

def stage_32():
    o=json.load(open('st/32/0/observations.json'));p=o['p'];X={}
    for x in range(1,101): X[(x*x+17*x+9)%p,(x**3+3*x)%p]=x
    R=[(X[a,b],y) for a,b,y in o['shares']];f=bw([r[0] for r in R],[r[1] for r in R],11,9,p);a=','.join(map(str,f));print(a,sum(ev(f,x,p)!=y for x,y in R),hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']);open('st/32/0/ans','w').write(a)
    j=json.load(open('st/32/1/parallel-corpus.json'));print({k:len(v) for k,v in j.items()},[v for k,v in j.items() if k!='examples'][0][:5])
    print(collections.Counter(tuple('Q' if w[:2]=='qu' else 'Z' if w[:2]=='za' else 'v:'+w[-2:] for w in e['utterance'].split())+(e['gloss'][5],) for e in j['examples']))
    N=collections.defaultdict(collections.Counter);V=collections.defaultdict(collections.Counter);TS=collections.defaultdict(collections.Counter)
    for e in j['examples']:
        g=e['gloss']
        for w in e['utterance'].split():
            if w[:2]=='qu': N[w[2:]][g[0],g[1]]+=1
            elif w[:2]=='za': N[w[2:]][g[3],g[4]]+=1
            else: V[w[:-2]][g[2]]+=1;TS[w[-2:]][g[5]]+=1
    for k,v in sorted(N.items(),key=lambda z:str(z[1])): print(k,dict(v))
    print({k:dict(v) for k,v in V.items()},TS)
    mc=lambda c:next(x for x,_ in c.most_common() if (x if isinstance(x,str) else x[0])!='?')
    r=[]
    for q in j['queries']:
        q=q if isinstance(q,str) else q['utterance']
        for w in q.split():
            if w[:2]=='qu': s=mc(N[w[2:]])
            elif w[:2]=='za': b=mc(N[w[2:]])
            else: v=mc(V[w[:-2]]);t=mc(TS[w[-2:]])
        r.append('-'.join([s[0],s[1],v,b[0],b[1],t]))
    a='|'.join(r).lower();print(a);open('st/32/1/ans','w').write(a)

def stage_33():
    sh=lambda a:hashlib.sha256(a.encode()).hexdigest()
    o=json.load(open('st/33/0/observations.json'));W=o['weights'];n=len(W);h=n//2
    def subs(r):
        s=[(0,0,0)]
        for i in r: s+=[(a+W[i],b+(i+1)**3,c+1) for a,b,c in s]
        return s
    L=subs(range(h));R=subs(range(h,n));d={v:i for i,v in enumerate(L)};T=(o['sum'],o['check'],15)
    for i,v in enumerate(R):
        q=d.get(tuple(x-y for x,y in zip(T,v)))
        if q is not None:
            m=q|i<<h;a=','.join(str(k) for k in range(n) if m>>k&1);print(a,sh(a)==o['answer_sha256'])
            if sh(a)==o['answer_sha256']: open('st/33/0/ans','w').write(a)
    o=json.load(open('st/33/1/observations.json'));F={};G={}
    for x,y in o['probes']:
        l,r,l2,r2=x>>4,x&15,y>>4,y&15;assert F.setdefault(r,l^l2)==l^l2 and G.setdefault(l2,r^r2)==r^r2
    s=''
    for y in o['target']: l2,r2=y>>4,y&15;r=r2^G[l2];s+=chr((l2^F[r])<<4|r)
    print(s,sh(s)==o['answer_sha256']);open('st/33/1/ans','w').write(s)

def stage_34():
    D='st/34/0/';c=json.load(open(D+'archive-card.json'));k=json.load(open(D+'codec-calibration.json'));print([x for x in k])
    tab=[None]*95
    for w in k['witnesses']: tab[w['index']]=collections.Counter(w['observations']).most_common(1)[0][0]
    assert sorted(tab)==k['possible_characters'];B={}
    for f in glob.glob(D+'weaves_*'):
        b=open(f,'rb').read();crc,n,par=struct.unpack('>IHB',b[:7]);r=b[7:]
        if len(r)%2: continue
        ix=[];ok=1
        for i in range(0,len(r),2):
            if r[i]==0 or r[i+1]>=95: ok=0;break
            ix+=[r[i+1]]*r[i]
        if not ok or len(ix)!=n: continue
        t=tab[:];o=[]
        for i in ix: x=t.pop(i);o.append(x);t.insert(0,x)
        T=sorted(range(n),key=lambda i:(o[i],i))
        for s in range(n):
            q=s;m=bytearray()
            for _ in range(n): q=T[q];m.append(o[q])
            if zlib.crc32(m)==crc: B[bytes(m),par]=crc
    print(len(B));G=collections.defaultdict(list)
    for (m,par),crc in B.items():
        if m[2:3]==b'|' and m[:2].isdigit(): G[int(m[:2])].append((m,par,crc))
    print({i:len(v) for i,v in sorted(G.items())})
    def go(i,tag,ch):
        if i==c['parts']:
            if ch[-1][2]==c['terminal_crc32']: yield ch
            return
        for z in G[i]:
            if z[1]==tag: yield from go(i+1,z[2]&255,ch+[z])
    for ch in go(0,0,[]):
        a=b''.join(z[0][3:] for z in ch);w=b''.join(z[0] for z in ch);ok=[hashlib.sha256(z).hexdigest()==c['archive_sha256'] for z in (a,w)];print(ok)
        if any(ok): print(a.decode());open(D+'ans','wb').write(a)
    o=json.load(open('st/34/1/observations.json'));p=2**89-1;C=[(x,y,Fr(u),Fr(v)) for x,y,u,v in o['control']];md=lambda f:f.numerator*pow(f.denominator,-1,p)%p
    random.seed(0)
    def rat(z):
        a,b,s,t=p,z,0,1
        while b*b*2>p: q=a//b;a,b,s,t=b,a-q*b,t,s-q*t
        return Fr(b,t)
    while 1:
        M=[]
        for x,y,u,v in random.sample(C,4): M+=[[x,y,1,0,0,0,-md(u)*x%p,-md(u)*y%p,101*md(u)%p],[0,0,0,x,y,1,-md(v)*x%p,-md(v)*y%p,101*md(v)%p]]
        h=gauss(M,p)
        if not h: continue
        h=[rat(z) for z in h]
        def im(x,y):
            d=h[6]*x+h[7]*y+101
            return ((h[0]*x+h[1]*y+h[2])/d,(h[3]*x+h[4]*y+h[5])/d) if d else None
        if sum(im(x,y)==(u,v) for x,y,u,v in C)>=20: break
    print(h);t=tuple(map(Fr,o['photograph']))
    for x in range(-15,16):
        for y in range(-15,16):
            if im(x,y)==t: a=f'{x},{y}';print(a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']);open('st/34/1/ans','w').write(a)

def stage_35():
    m=json.load(open('st/35/0/paired-shares.json'));p=m['modulus'];d=m['degree_each'];e=m['bad_pairs'];R=[(q['x'],*q['unordered_pair']) for q in m['rows'] if q['unordered_pair']];X=[q[0] for q in R];print(len(R))
    s=bw(X,[q[1]+q[2] for q in R],d,e,p);u=bw(X,[q[1]*q[2]%p for q in R],2*d,e,p)
    bad=sorted(x for x,a,c in R if (a+c-ev(s,x,p))%p);print(bad,bad==sorted(x for x,a,c in R if (a*c-ev(u,x,p))%p))
    Q=[0]*(2*d+1)
    for i in range(d+1):
        for j in range(d+1): Q[i+j]+=s[i]*s[j]
    Q=[(x-4*y)%p for x,y in zip(Q,u)];h=[0]*(d+1);h[d]=sqrt_mod(Q[2*d],p);iv=pow(2*h[d],-1,p)
    for k in range(d-1,-1,-1): h[k]=(Q[d+k]-sum(h[i]*h[d+k-i] for i in range(k+1,d)))*iv%p
    i2=pow(2,-1,p);f=[(a+c)*i2%p for a,c in zip(s,h)];g=[(a-c)*i2%p for a,c in zip(s,h)]
    print(all(({ev(f,x,p),ev(g,x,p)}=={a,c})!=(x in bad) for x,a,c in R));f,g=sorted([f,g]);J=lambda v:','.join(map(str,v));open('st/35/0/ans','w').write(f'{J(f)}|{J(g)}|{J(bad)}')
    c=json.load(open('st/35/1/spectrum-graph.json'));C=c['costs'];n=len(C);A=[[] for _ in range(n)]
    for a,b in c['edges']: A[max(a,b)].append(min(a,b))
    lb=[0]*(n+1)
    for i in range(n-1,-1,-1): lb[i]=lb[i+1]+min(C[i])
    best=[10**9,None];v=[0]*n
    def go(i,co):
        if co+lb[i]>=best[0]: return
        if i==n: best[:]=[co,v[:]];return
        for k in range(4):
            if all(v[j]!=k for j in A[i]): v[i]=k;go(i+1,co+C[i][k])
    go(0,0);a=f'{best[0]}|'+''.join(map(str,best[1]));print(a);open('st/35/1/ans','w').write(a)

def stage_36():
    D='st/36/0/';c=json.load(open(D+'calibration.json'));pr=json.load(open(D+'program.json'));print([(k,len(v)) for k,v in pr.items()])
    T=[(bytes.fromhex(t['before']),t['instructions'],bytes.fromhex(t['exported_after'])) for t in c['compound_traces']];n=20
    ex=[max(range(n),key=lambda i:sum(b[i]==e[j] for b,_,e in T)) for j in range(n)];print(ex,sorted(ex)==list(range(n)),len(T))
    N=['XOR','ADD','ROL','SWAP','MIX','MUL','XORMIX'];ops=sorted({i[0] for _,p,_ in T for i in p})
    rol=lambda x,k:((x<<k)|(x>>(8-k)))&255
    def step(r,o,a,b):
        if o=='XOR': r[a]^=b&255
        elif o=='ADD': r[a]=(r[a]+b)&255
        elif o=='ROL': r[a]=rol(r[a],b%8)
        elif o=='SWAP': r[a],r[b]=r[b],r[a]
        elif o=='MIX': r[a]=(r[a]+r[b])&255
        elif o=='MUL': r[a]=r[a]*(b|1)&255
        else: r[a]^=r[b]
    mx={o:max(i[2] for _,p,_ in T for i in p if i[0]==o) for o in ops}
    res=[]
    for p in itertools.permutations(N):
        m=dict(zip(ops,p));s=0;bad=0
        if any(m[o] in('SWAP','MIX','XORMIX') and mx[o]>=n for o in ops): continue
        for b,q,e in T:
            r=list(b)
            for o,x,y in q: step(r,m[o],x,y)
            if [r[i] for i in ex]==list(e): s+=1
        res.append((s,p))
    res.sort(reverse=True);print(len(T),res[:2]);m=dict(zip(ops,res[0][1]))
    t=bytes.fromhex(next(v for k,v in pr.items() if k!='instructions'));r=[0]*n
    for j,i in enumerate(ex): r[i]=t[j]
    F=r[:]
    for o,a,b in reversed(pr['instructions']):
        o=m[o]
        if o in('XOR','SWAP','XORMIX'): step(r,o,a,b)
        elif o=='ADD': r[a]=(r[a]-b)&255
        elif o=='ROL': r[a]=rol(r[a],-b%8)
        elif o=='MIX': r[a]=(r[a]-r[b])&255
        else: r[a]=r[a]*pow(b|1,-1,256)&255
    q=r[:]
    for o,a,b in pr['instructions']: step(q,m[o],a,b)
    assert q==F;a=bytes(r).hex()+'|'+','.join(map(str,ex))+'|'+','.join(f'{o}:{m[o]}' for o in ops);print(a);open(D+'ans','w').write(a)
    D='st/36/1/';c=json.load(open(D+'capture.json'));k=json.load(open(D+'known-experiments.json'));print({x:str(y)[:100] for x,y in c.items()})
    S=[[],[],[]]
    for t in k['training']:
        h=0
        for i,b in enumerate(t['input']):
            x=h<<1|int(b);h=x&15
            for j in range(3): S[j].append((x,int(t['output'][3*i+j])))
    mk=[min((sum(((x&M).bit_count()&1)^p!=o for x,o in s),M,p) for M in range(1,32) for p in(0,1)) for s in S];print(mk,len(S[0]))
    en=c['encoded'];L=len(en)//3;INF=10**9;co=[0]+[INF]*15;bk=[]
    for i in range(L):
        nc=[INF]*16;b=[None]*16
        for h in range(16):
            if co[h]>=INF: continue
            for u in(0,1):
                x=h<<1|u;d=co[h]+sum((((x&M).bit_count()&1)^p)!=int(en[3*i+j]) for j,(_,M,p) in enumerate(mk))
                if d<nc[x&15]: nc[x&15]=d;b[x&15]=(h,u)
        co=nc;bk.append(b)
    h=0;o=[]
    for b in reversed(bk): h,u=b[h];o.append(u)
    o=''.join(map(str,o[::-1]))[:-4];B=bytes(int(o[i:i+8],2) for i in range(0,len(o),8));print(co[0],B,zlib.crc32(B[:-4])==int.from_bytes(B[-4:],'big'))
    a=B[:-4].decode()+'|'+','.join(str(M) for _,M,_ in mk)+'|'+''.join(str(p) for *_,p in mk);print(a);open(D+'ans','w').write(a)

def stage_37():
    o=json.load(open('st/37/0/observations.json'));print([k for k in o]);random.seed(1);x=[0]*5;M=1
    for t in o['tables']:
        p=t['p'];R=t['rows'];best=(0,)
        for _ in range(3000):
            z=gauss([r for r in random.sample(R,5)],p)
            if z is None: continue
            k=sum(sum(a*b for a,b in zip(z,r))%p==r[5] for r in R)
            if k>best[0]: best=(k,z)
            if k==len(R)-3: break
        assert best[0]==len(R)-3,(p,best);z=best[1];iv=pow(M,-1,p);x=[a+M*((b-a)*iv%p) for a,b in zip(x,z)];M*=p
    a=','.join(map(str,x));print(a,hashlib.sha256(a.encode()).hexdigest()==o.get('answer_sha256'));open('st/37/0/ans','w').write(a)
    s=json.load(open('st/37/1/short-reads.json'));b=json.load(open('st/37/1/paired-reads.json'))['bridges'];k=s['k'];L=s['length'];tr=str.maketrans('ACGT','TGCA');rc=lambda z:z.translate(tr)[::-1];cn=lambda z:min(z,rc(z))
    C=collections.Counter(cn(r) for r in s['reads']);mu={a:round(c/s['nominal_depth']) for a,c in C.items()};mu={a:c for a,c in mu.items() if c};print(sum(mu.values()),L,collections.Counter(mu.values()))
    exp={}
    for q in b:
        for l,r in((q['left'],q['right']),(rc(q['right']),rc(q['left']))): exp[l]=(r,q['start_distance'])
    print([mu.get(cn(l)) for l in exp])
    A=s['anchor'];S=[]
    def run():
        left=dict(mu);left[cn(A)]-=1;path=[A];ch=[];
        def opts():
            t=path[-1][1:];return [t+c for c in 'ACGT' if left.get(cn(t+c),0)>0]
        def okk():
            i=len(path)-1
            if i>=55 and path[i-55] in exp and mu[cn(path[i-55])]==1 and exp[path[i-55]][0]!=path[i]: return False
            return True
        st=[opts()];n=0
        while st:
            n+=1
            if len(path)==L and path[-1][1:]==A[:-1]:
                sq=''.join(z[0] for z in path);w=sq+sq
                if all(any(w.startswith(l,i) and w.startswith(r,i+55) for i in range(L)) for l,r in [(q['left'],q['right']) for q in b] ) or all(any((w+w).startswith(l,i) and (w+w).startswith(r,i+d) for i in range(L) for l,r in((q['left'],q['right']),(rc(q['right']),rc(q['left'])))) for q in b for d in (q['start_distance'],)): S.append(sq)
            if st[-1] and len(path)<L:
                z=st[-1].pop();path.append(z);left[cn(z)]-=1
                if okk(): st.append(opts())
                else: path.pop();left[cn(z)]+=1
            else:
                st.pop()
                if len(path)>1: left[cn(path.pop())]+=1
            if n>5*10**7: print('limit');break
        print('steps',n)
    run();print(len(S),len(set(S)))
    open('st/37/1/ans','w').write(S[0]);print(S[0][:80])

def stage_38():
    o=json.load(open('st/38/0/observations.json'));B=o['bases'];n=len(B)
    def dig(x):
        r=[]
        for b in B: r.append(x%b);x//=b
        return r
    P=[(dig(x),y) for x,y in o['probes']];r=[[j for j in range(n) if all(a[i]==y[j] for a,y in P)] for i in range(n)];print(r,{k:v for k,v in o.items() if k not in('probes','bases')})
    t=o['target'];x=0
    for i in reversed(range(n)): x=x*B[i]+t[r[i][0]]
    print(x,hashlib.sha256(str(x).encode()).hexdigest()==o['answer_sha256']);open('st/38/0/ans','w').write(str(x))
    o=json.load(open('st/38/1/observations.json'));im=base64.b64decode(o['image']);print({k:v for k,v in o.items() if k!='image'},len(im));V={};i=0
    while (i:=im.find(bytes.fromhex('9d5352'),i))>=0:
        b=im[i+3:];i+=1
        if len(b)<43: continue
        s=struct.unpack('>H',b[:2])[0];L=b[22];e=23+L
        if len(b)<e+20: continue
        ok=zlib.crc32(b[:e+16])==int.from_bytes(b[e+16:e+20],'big'),hashlib.sha256(b[:e]).digest()[:16]==b[e:e+16]
        if all(ok): V[b[e:e+16]]=(s,b[6:22],b[23:e])
    print(len(V));g=bytes.fromhex(next(v for k,v in o.items() if 'term' in k));c=[]
    while any(g): s,p,d=V[g];c.append((s,d));g=p
    c.reverse();print([s for s,_ in c]);a=b''.join(d for _,d in c).decode();print(a,hashlib.sha256(a.encode()).hexdigest()==o.get('answer_sha256'));open('st/38/1/ans','w').write(a)

def stage_39():
    o=json.load(open('st/39/0/observations.json'));print({k:v for k,v in o.items() if k!='pages'});F=collections.defaultdict(lambda:collections.defaultdict(set))
    for p in o['pages']:
        b=bytes.fromhex(p);fid,ix,ct=struct.unpack('<IBB',b[:6])
        if zlib.crc32(b[:-4])!=struct.unpack('<I',b[-4:])[0]: continue
        F[fid,ct][ix].add(b[6:-4])
    V={}
    for (fid,ct),d in F.items():
        if len(d)<ct: print('miss',fid,sorted(d),ct);continue
        for c in itertools.product(*[d[i] for i in sorted(d)]):
            f=b''.join(c)
            if len(f)!=38: continue
            if hashlib.blake2s(f[:22],digest_size=12).digest()==f[22:34] and zlib.crc32(f[:34])==struct.unpack('<I',f[34:])[0]: V[f[22:34]]=(struct.unpack('<H',f[:2])[0],f[2:14],f[14:22])
    print(len(F),len(V));g=bytes.fromhex(next(v for k,v in o.items() if 'term' in k));c=[]
    while any(g): s,p,d=V[g];c.append((s,d));g=p
    c.reverse();print([s for s,_ in c]);a=b''.join(d for _,d in c).decode();print(a,hashlib.sha256(a.encode()).hexdigest()==o.get('answer_sha256'));open('st/39/0/ans','w').write(a)
    o=json.load(open('st/39/1/parity-card.json'));print({k:v for k,v in o.items() if k not in('known','parities')});K={int(k):v for k,v in o['known'].items()};N=169;pv={}
    for q in o['parities']:
        m=0
        for c in q['cells']: m^=1<<c
        r=q['parity']
        for c,v in K.items():
            if m>>c&1: m^=1<<c;r^=v
        for b,(mm,rr) in pv.items():
            if m>>b&1: m^=mm;r^=rr
        if m:
            b=m.bit_length()-1
            for z in list(pv):
                if pv[z][0]>>b&1: pv[z]=(pv[z][0]^m,pv[z][1]^r)
            pv[b]=(m,r)
        else: assert r==0
    print(len(pv),N-len(K),all(m.bit_count()==1 for m,_ in pv.values()));s=''.join(str(K[i] if i in K else pv[i][1]) for i in range(N));print(s,zlib.crc32(s.encode())==o['checksum']);open('st/39/1/ans','w').write(s)

def stage_40():
    D='st/40/0/';a=json.load(open(D+'capture.json'));b=json.load(open(D+'codebook-calibration.json'))
    def enc(n):
        d=[n>>3&1,n>>2&1,n>>1&1,n&1];return [d[0]^d[1]^d[3],d[0]^d[2]^d[3],d[0],d[1]^d[2]^d[3],d[1],d[2],d[3]]
    T=[(enc(n),o) for n,o in b['training']];pm=[];pol=[]
    for j in range(7):
        r=sorted(((sum(e[i]^p==o[j] for e,o in T),i,p) for i in range(7) for p in(0,1)),reverse=True);print(r[:2],len(T));pm.append(r[0][1]);pol.append(r[0][2])
    assert sorted(pm)==list(range(7));tg={x['tag']:x['actual_plane'] for x in b['plane_tags']};w=a['word_count'];W=[[0]*7 for _ in range(w)]
    for k,t in enumerate(a['planes']):
        j=tg[t]
        for i in range(w): W[i][pm[j]]=int(a['bits'][k*w+i])^pol[j]
    N=[]
    for x in W:
        s=0
        for i in range(7):
            if x[i]: s^=i+1
        if s: x[s-1]^=1
        N.append(x[2]*8+x[4]*4+x[5]*2+x[6])
    B=bytes(N[i]*16+N[i+1] for i in range(0,w,2));print(B,zlib.crc32(B[:-4])==int.from_bytes(B[-4:],'big'))
    open(D+'ans','w').write(B[:-4].decode()+'|'+','.join(map(str,pm))+'|'+''.join(map(str,pol)))

def stage_40b():
    c=json.load(open('st/40/1/telegraph.json'));T=c['transmitted_bits'];n=len(T);L=c['lanes'];order=[i for l in range(L) for i in range(l,n,L)]
    miss=sorted(k for k,v in c['partial_lengths'].items() if v is None);B=[]
    for a,b in c['burst_windows']: B.append([(s,l) for l in c['burst_lengths'] for s in range(a,b-l+1)])
    base=[0]*n
    for j,i in enumerate(order): base[i]=int(T[j])
    found=[]
    for p in sorted(set(itertools.permutations(c['erased_length_multiset']))):
        ln=dict(c['partial_lengths']);ln.update(zip(miss,p));code=0;pl=0;D={};ok=1
        for ch in sorted(ln,key=lambda x:(ln[x],x)):
            code<<=ln[ch]-pl;pl=ln[ch]
            if code>>pl: ok=0;break
            D[pl,code]=ch;code+=1
        if not ok: print('bad',p);continue
        for b1 in B[0]:
            for b2 in B[1]:
                r=base[:]
                for s,l in(b1,b2):
                    for j in range(s,s+l): r[order[j]]^=1
                v=l=0;o=[]
                for x in r:
                    v=v<<1|x;l+=1
                    q=D.get((l,v))
                    if q: o.append(q);v=l=0
                    elif l>8: break
                if l==0 and len(o)==c['plaintext_length'] and zlib.crc32(''.join(o).encode())==c['crc32']: found.append((''.join(o),b1,b2,p))
    print(found);(m,b1,b2,p),=found
    a=f'{m}|{b1[0]}:{b1[1]},{b2[0]}:{b2[1]}|'+','.join(f'{k}:{v}' for k,v in zip(miss,p));print(a);open('st/40/1/ans','w').write(a)

def stage_41():
    o=json.load(open('st/41/0/observations.json'));p=o['p'];lg={};x=1
    for e in range(65536): lg[x]=e;x=x*3%p
    E=[lg[y] for b,y in o['calibration']];print(E);s=''.join(chr(pow(t,pow(E[j%8],-1,65536),p)) for j,t in enumerate(o['target']));print(s,hashlib.sha256(s.encode()).hexdigest()==o['answer_sha256']);open('st/41/0/ans','w').write(s)
    c=json.load(open('st/41/1/logic-samples.json'));print({k:v for k,v in c.items() if k!='examples'},len(c['examples']));mo=[()]+[(i,) for i in range(8)]+list(itertools.combinations(range(8),2))
    f=lambda x:sum(all(x>>i&1 for i in m)<<k for k,m in enumerate(mo));random.seed(0);S=c['examples'];X=[f(x) for x,_ in S];co=[]
    for b in range(8):
        Y=[y>>b&1 for _,y in S];best=(-1,)
        for _ in range(600):
            idx=random.sample(range(len(S)),len(S));pv={}
            for i in idx:
                v,r=X[i],Y[i]
                while v:
                    h=v.bit_length()-1
                    if h not in pv: pv[h]=(v,r);break
                    v^=pv[h][0];r^=pv[h][1]
                if len(pv)==37: break
            z=0
            for h in sorted(pv):
                v,r=pv[h];z|=(((v&z&~(1<<h)).bit_count()&1)^r)<<h
            k=sum(((v&z).bit_count()&1)==y for v,y in zip(X,Y))
            if k>best[0]: best=(k,z)
        print(b,best[0],end=' ');co.append(best[1])
    P=[sum(((f(x)&z).bit_count()&1)<<b for b,z in enumerate(co)) for x in range(256)];print(sorted(P)==list(range(256)),sum((P[x]^y).bit_count()>1 for x,y in S),sum(P[x]!=y for x,y in S))
    m=next(v for k,v in c.items() if k not in('width','algebraic_degree_bound','examples'));m=bytes.fromhex(m) if isinstance(m,str) else m;a=''.join(chr(P.index(y)) for y in m)+'|'+bytes(P).hex();print(a);open('st/41/1/ans','w').write(a)

def stage_42():
    c=json.load(open('st/42/0/itinerary.json'));C=c['costs'];n=len(C);pre=[0]*n
    for a,b in c['precedence']: pre[b]|=1<<a
    F=(1<<n)-1;import functools,sys;sys.setrecursionlimit(9999)
    G={(F,n-1):0}
    for m in range(F-1,0,-1):
        if not m&1 or m>>(n-1)&1: continue
        for u in range(n):
            if not m>>u&1: continue
            b=None
            for v in range(n):
                if m>>v&1 or C[u][v] is None or pre[v]&~m: continue
                g=G.get((m|1<<v,v))
                if g is not None and (b is None or g+C[u][v]<b): b=g+C[u][v]
            if b is not None: G[m,u]=b
    m,u=1,0;p=[0]
    while m!=F:
        for v in range(n):
            if m>>v&1 or C[u][v] is None or pre[v]&~m: continue
            if G.get((m|1<<v,v))is not None and G[m|1<<v,v]+C[u][v]==G[m,u]: m|=1<<v;u=v;p.append(v);break
    a=f'{G[1,0]}|'+','.join(map(str,p));print(a);open('st/42/0/ans','w').write(a)
    o=json.load(open('st/42/1/observations.json'));K=o['constraints'];S=sorted({x for a,b,_ in K for x in(a,b)});print({k:v for k,v in o.items() if k!='constraints'},len(K),len(S));random.seed(0);best=(0,)
    for _ in range(3000):
        E=K[:];random.shuffle(E);A=collections.defaultdict(list);uf={s:s for s in S}
        def fd(x):
            while uf[x]!=x: x=uf[x]
            return x
        for a,b,d in E:
            if fd(a)!=fd(b): uf[fd(a)]=fd(b);A[a].append((b,d));A[b].append((a,-d))
        P={S[0]:0};q=[S[0]]
        for x in q:
            for y,d in A[x]:
                if y not in P: P[y]=P[x]+d;q.append(y)
        k=sum(P[b]-P[a]==d for a,b,d in K)
        if k>best[0]: best=(k,P)
    k,P=best;print(k,len(K),len(P)==len(S))
    for r in(0,1):
        a=','.join(sorted(S,key=P.get,reverse=bool(r)));print(a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256'])
        if hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']: open('st/42/1/ans','w').write(a)

def stage_43():
    o=json.load(open('st/43/1/observations.json'));L=o['locations'];al=[v for k,v in o.items() if k not in('locations','answer_sha256')][0];r=[]
    for a in al:
        s=a[1] if isinstance(a[1],list) else a
        c=[n for n,b in L if sum(x!=y for x,y in zip(b,s))==11];r.append(c)
    print([len(x) for x in r]);
    used=set();
    while any(len(x)>1 for x in r):
        one={x[0] for x in r if len(x)==1};q=[x if len(x)==1 else [y for y in x if y not in one] for x in r]
        if q==r: break
        r=q
    a=','.join(x[0] for x in r);print(a,hashlib.sha256(a.encode()).hexdigest()==o['answer_sha256']);open('st/43/1/ans','w').write(a)
    A=json.load(open('st/43/0/left-register.json'))['records'];b=json.load(open('st/43/0/right-register.json'));B=b['records']
    K=next(v for k,v in b.items() if k!='records' and isinstance(v,list));K=[list(q.values())[-2:] if isinstance(q,dict) else q for q in K];T=[]
    for j in range(5):
        m=max((collections.Counter(y[j]-s*x[i] for x,y in K).most_common(1)[0][::-1],i,s) for i in range(5) for s in(1,-1)) if 0 else max(((lambda c:(c[1],c[0],i,s))(collections.Counter(y[j]-s*x[i] for x,y in K).most_common(1)[0]) for i in range(5) for s in(1,-1)));T.append(m)
    print(T,len(K));M=[]
    for x in A:
        z=[s*x['signature'][i]+f for _,f,i,s in T];q=sorted(((sum(u==v for u,v in zip(z,y['signature'])),y['id']) for y in B),reverse=True);M.append((x['id'],q[0][1],q[0][0],q[1][0]))
    print({m[2:] for m in M},len({m[1] for m in M}));open('st/43/0/ans','w').write(','.join(f'{a}:{b}' for a,b,*_ in sorted(M)))

def stage_44():
    j=json.load(open('st/44/0/job-shop.json'))['jobs']
    open('j.c','w').write('#include <stdio.h>\nint M[5][3]={%s},D[5][3]={%s};'%(','.join('{'+','.join(str(o[0]) for o in x)+'}' for x in j),','.join('{'+','.join(str(o[1]) for o in x)+'}' for x in j))+'''
    int best=999,s[15],b[15],nx[5],jr[5],mr[3],rem[5],mrem[3];
    void go(int d){int lb=0;for(int i=0;i<5;i++)if(jr[i]+rem[i]>lb)lb=jr[i]+rem[i];for(int m=0;m<3;m++)if(mr[m]+mrem[m]>lb)lb=mr[m]+mrem[m];if(lb>=best)return;
    if(d==15){best=lb;for(int i=0;i<15;i++)b[i]=s[i];return;}
    for(int i=0;i<5;i++)if(nx[i]<3){int k=nx[i],m=M[i][k],t=D[i][k],a=jr[i],c=mr[m],e=(a>c?a:c)+t;jr[i]=mr[m]=e;nx[i]++;rem[i]-=t;mrem[m]-=t;s[d]=i;go(d+1);jr[i]=a;mr[m]=c;nx[i]--;rem[i]+=t;mrem[m]+=t;}}
    int main(){for(int i=0;i<5;i++)for(int k=0;k<3;k++){rem[i]+=D[i][k];mrem[M[i][k]]+=D[i][k];}go(0);printf("%d|",best);for(int i=0;i<15;i++)printf(i?",%d":"%d",b[i]);}''')
    subprocess.run('gcc -O3 j.c -o j',shell=True,check=True);a=subprocess.check_output('./j',text=True);print(a);open('st/44/0/ans','w').write(a)
    c=json.load(open('st/44/1/damaged-clues.json'));n=c['size'];print({k:v for k,v in c.items() if k not in('rows','columns')})
    def pats(l):
        r=l['runs'];z=[i for i,x in enumerate(r) if x is None];s=l['total']-sum(x for x in r if x);out=[]
        def comp(k,s):
            if k==0:
                if s==0: yield ()
                return
            for a in range(1,s-k+2):
                for t in comp(k-1,s-a): yield (a,)+t
        for f in comp(len(z),s):
            q=r[:]
            for i,v in zip(z,f): q[i]=v
            sl=n-sum(q)-len(q)+1
            for g in itertools.combinations(range(sl+len(q)),len(q)):
                row=np.zeros(n,np.int8);p=0;pv=-1
                for w,x in zip(q,g): p+=x-pv-1;pv=x;row[p:p+w]=1;p+=w+1
                out.append(row)
        return np.array(out)
    R=[pats(l) for l in c['rows']];C=[pats(l) for l in c['columns']];print([len(x) for x in R],[len(x) for x in C])
    Qd=next(v for k,v in c.items() if 'quad' in k);Dg=next(v for k,v in c.items() if 'diag' in k);Dg=list(Dg.values()) if isinstance(Dg,dict) else Dg;Qd=list(Qd.values()) if isinstance(Qd,dict) else Qd
    i=np.arange(n);mk=[]
    for a in(0,12):
        for b in(0,12): m=np.zeros((n,n),bool);m[a:a+12,b:b+12]=1;mk.append(m)
    m=np.zeros((n,n),bool);m[i,i]=1;mk.append(m);m=np.zeros((n,n),bool);m[i,n-1-i]=1;mk.append(m);tg=Qd+Dg
    S=[]
    def prop(G,R,C):
        R=R[:];C=C[:];ch=True
        while ch:
            ch=False
            for t in(0,1):
                P=(R,C)[t]
                for k in range(n):
                    line=G[k] if t==0 else G[:,k];kn=line>=0;q=P[k]
                    if kn.any(): q=q[(q[:,kn]==line[kn]).all(1)]
                    if not len(q): return None
                    P[k]=q;s=q.sum(0);nw=np.where(s==len(q),1,np.where(s==0,0,-1))
                    if ((nw>=0)&(line<0)).any(): ch=True;line[:]=np.where(line<0,nw,line)
            for m,v in zip(mk,tg):
                z=G[m];on=(z==1).sum();un=(z<0).sum()
                if on>v or on+un<v: return None
                if un and on==v: G[m&(G<0)]=0;ch=True
                elif un and on+un==v: G[m&(G<0)]=1;ch=True
        return G,R,C
    nd=0
    def go(G,R,C):
        nonlocal nd;nd+=1
        r=prop(G,R,C)
        if r is None: return
        G,R,C=r
        if (G>=0).all(): S.append(G.copy());print('sol',nd);return
        b=[(len(R[k]),0,k) for k in range(n) if len(R[k])>1]+[(len(C[k]),1,k) for k in range(n) if len(C[k])>1];_,t,k=min(b);l=G[k] if t==0 else G[:,k];x=int(np.flatnonzero(l<0)[0])
        for v in(0,1):
            H=G.copy()
            if t==0: H[k,x]=v
            else: H[x,k]=v
            go(H,R,C)
    go(-np.ones((n,n),int),R,C);print(len(S),nd);a=''.join(map(str,S[0].ravel()));open('st/44/1/ans','w').write(a)

def stage_45():
    c=json.load(open('st/45/0/clock-register.json'));print({k:(len(v) if isinstance(v,list) and len(v)>5 else v) for k,v in c.items()})
    K=collections.defaultdict(list)
    for x in c['calibration']: K[x['device']].append((x['reference'],x['raw']))
    PR={}
    for d in sorted(K):
        T=np.array(K[d]);t,r=T[:,0],T[:,1];res=[]
        for P in range(2,400):
            f=t//P
            for g in range(1,16):
                b=r-g*t-f;v,n=np.unique(b,return_counts=True);k=n.argmax();res.append((int(n[k]),g,int(v[k]),P))
        res.sort(reverse=True);print(d,len(T),res[:3]);PR[d]=res[0][1:]
    ev=next(v for k,v in c.items() if k!='calibration' and isinstance(v,list) and len(v)>7);o=[]
    for e in ev:
        g,b,P=PR[e['device']];s=[t for t in range(0,200000) if g*t+b+t//P==e['raw']] if 0 else None
        lo,hi=-10**6,10**6
        while lo<hi:
            m=(lo+hi)//2
            if g*m+b+m//P<e['raw']: lo=m+1
            else: hi=m
        assert g*lo+b+lo//P==e['raw'],e;o.append((lo,e.get('id') or e.get('event')))
    o.sort();assert len({t for t,_ in o})==len(o);a=','.join(i for _,i in o)+'|'+';'.join(f'{d}:{g},{b},{P}' for d,(g,b,P) in sorted(PR.items()));print(a);open('st/45/0/ans','w').write(a)
    s=json.load(open('st/45/1/beacon-ranges.json'));c=json.load(open('st/45/1/relative-control.json'));print({k:v for k,v in s.items() if k!='stations'},{k:v for k,v in c.items() if k!='ties'})
    Tr={'F0':((0,1,2),(1,1,1),1,(0,0,0))};ap=lambda f,x:tuple(Tr[f][2]*Tr[f][1][i]*x[Tr[f][0][i]]+Tr[f][3][i] for i in range(3))
    G=collections.defaultdict(list)
    for t in c['ties']: G[t['a'],t['b']].append(t)
    print({k:len(v) for k,v in G.items()})
    while len(Tr)<5:
        for (a,b),v in G.items():
            if (a in Tr)==(b in Tr): continue
            kn,un=('a','b') if a in Tr else('b','a');q=collections.Counter()
            for t in v:
                g=ap(t[kn],t[kn+'_local']);l=t[un+'_local']
                for p in itertools.permutations(range(3)):
                    for sg in itertools.product((1,-1),repeat=3):
                        for z in c['scales']: q[p,sg,z,tuple(g[i]-z*sg[i]*l[p[i]] for i in range(3))]+=1
            m=q.most_common(2);print(a,b,m);Tr[v[0][un]]=m[0][0]
    bt=sorted(t['id'] for t in c['ties'] if ap(t['a'],t['a_local'])!=ap(t['b'],t['b_local']));print(len(bt),len(c['ties']))
    S=[(x['id'],np.array(ap(x['frame'],x['local'])),x['squared_range']) for x in s['stations']];X=np.array([x[1] for x in S]);R=np.array([x[2] for x in S]);random.seed(0);F=collections.Counter()
    for _ in range(30000):
        i=random.sample(range(len(S)),4);A=2*(X[i[1:]]-X[i[0]]).astype(float);y=(R[i[0]]-R[i[1:]]+(X[i[1:]]**2).sum(1)-(X[i[0]]**2).sum()).astype(float)
        if abs(np.linalg.det(A))<1: continue
        z=np.round(np.linalg.solve(A,y)).astype(np.int64)
        if abs(z).max()>10**5: continue
        k=int((((X-z)**2).sum(1)==R).sum())
        if k>=5: F[tuple(map(int,z))]=k
    print(F);z=next(k for k,v in F.items() if v==17)
    a=','.join(map(str,z))+'|'+','.join(bt)+'|'+','.join(sorted(x[0] for x in S if ((x[1]-np.array(z))**2).sum()!=x[2]));print(a);open('st/45/1/ans','w').write(a)

def stage_46():
    c=json.load(open('st/46/0/compound-lexicon.json'));L=json.load(open('st/46/0/long-inscription.json'));print({k:(v if not isinstance(v,list) or len(v)<40 else len(v)) for k,v in c.items()});D={}
    E=[(e['gloss'],e['encoded']) for e in c['examples']];ch=True
    while ch:
        ch=False
        for g,s in E:
            ok=[(s[:a],s[a:a+b],s[a+b:]) for a in(2,3,4) for b in(2,3,4) if 2<=len(s)-a-b<=4]
            ok=[z for z in ok if all(x not in D or y in D[x] for x,y in zip(g,z)) and all(z[i]==z[j] for i in range(3) for j in range(i) if g[i]==g[j])]
            assert ok
            for i,x in enumerate(g):
                n={z[i] for z in ok}
                if x not in D or not D[x]<=n: D[x]=n if x not in D else D[x]&n;ch=True
    print({k:len(v) for k,v in D.items() if len(v)>1},len(D))
    syms=c.get('symbols') or c.get('alphabet');sym=list(syms) if syms else sorted(D);W={k:next(iter(v)) for k,v in D.items()};I={v:k for k,v in W.items()};s=L['encoded'];o='';i=0
    while i<len(s):
        k=next(l for l in(2,3,4) if s[i:i+l] in I);o+=I[s[i:i+k]];i+=k
    print(o,len(o)==L['symbol_count'],zlib.crc32(o.encode())==L['crc32'],''.join(sym));open('st/46/0/ans','w').write(o+'|'+','.join(W[x] for x in sym))
    t=json.load(open('st/46/1/tracks.json'));print({k:v for k,v in t.items() if k!='frames'},[f['tick'] for f in t['frames']]);F=[(f['tick'],[tuple(p) for p in f['points']]) for f in t['frames']];Z=[(k,set(p)) for k,p in F];B=set()
    vb=[v for k,v in t.items() if 'vel' in k];ab=[v for k,v in t.items() if 'acc' in k];vb=vb[0];ab=ab[0]
    t1,P1=F[1];t2,P2=F[2]
    for p0 in Z[0][1]:
        for p in P1:
            for q in P2:
                r=[]
                for x in(0,1):
                    d1,d2=p[x]-p0[x],q[x]-p0[x];T1,T2=t1*(t1-1)//2,t2*(t2-1)//2;dt=t1*T2-t2*T1;vn=d1*T2-d2*T1;an=t1*d2-t2*d1
                    if vn%dt or an%dt: break
                    v,a=vn//dt,an//dt
                    if not(vb[0]<=v<=vb[1] and ab[0]<=a<=ab[1]): break
                    r.append((v,a))
                if len(r)<2: continue
                pos=[tuple(p0[x]+r[x][0]*k+r[x][1]*k*(k-1)//2 for x in(0,1)) for k,_ in Z];h=sum(a in z[1] for a,z in zip(pos,Z))
                if h>=len(Z)-2: B.add((h,p0,tuple(r),tuple(pos)))
    B=sorted((b for b in B if list(b[1])==t['anchored_position']),reverse=True);print(len(Z),[b[:3] for b in B[:4]]);h,p0,r,pos=B[0]
    a=f'{p0[0]},{p0[1]},{r[0][0]},{r[1][0]},{r[0][1]},{r[1][1]}|'+';'.join(f'{x},{y}' for x,y in pos);print(a);open('st/46/1/ans','w').write(a)

def stage_47():
    D='st/47/0/';c=json.load(open(D+'plate-card.json'))
    def bmp(f):
        b=open(f,'rb').read();o,=struct.unpack('<I',b[10:14]);w,h=struct.unpack('<ii',b[18:26]);a=np.frombuffer(b,np.uint8,offset=o)[:abs(h)*w*3].reshape(abs(h),w,3).astype(int);return a if h<0 else a[::-1]
    fr={}
    for p in range(4):
        E,R=bmp(D+f'plate-{p}-exposed.bmp'),bmp(D+f'plate-{p}-reference.bmp');H,W,_=R.shape
        P=[[(int(x),int(y)) for y,x in np.argwhere((R==np.array(f)).all(2))] for f in c['fiducial_bgr']];print(p,R.shape,[len(q) for q in P]);S=set()
        for o in P[0]:
            for a in P[1]:
                u=(a[0]-o[0],a[1]-o[1])
                for b in P[2]:
                    v=(b[0]-o[0],b[1]-o[1])
                    if u[0]*v[0]+u[1]*v[1] or u[0]**2+u[1]**2!=v[0]**2+v[1]**2: continue
                    cs=[(o[0]+x*u[0]+y*v[0],o[1]+x*u[1]+y*v[1]) for y in range(1,16) for x in range(1,16)]
                    if not all(0<=X<W and 0<=Y<H for X,Y in cs): continue
                    for k in range(3):
                        i=0;bits=[]
                        for y in range(1,16):
                            for x in range(1,16): X,Y=cs[i];i+=1;q=(x+2*y+k)%3;bits.append((E[Y,X,q]^R[Y,X,q])&1)
                        m=bytes(int(''.join(map(str,bits[j:j+8])),2) for j in range(0,208,8))
                        if zlib.crc32(m[:22])==int.from_bytes(m[22:],'big'): S.add(m[:22])
        print(p,S)
        for m in S: fr.setdefault(m[0],set()).add(m[2:])
    for t in itertools.product(fr[0],fr[1],fr[2]):
        m=b''.join(t)
        if zlib.crc32(m)==c['combined_crc32']: print(m);open(D+'ans','wb').write(m)
    o=json.load(open('st/47/1/observations.json'));p=257;Q=o['probes'];hm=lambda x:(x,1) if x<p else (1,0);random.seed(1)
    best=(0,)
    def ns(M):
        M=[r[:] for r in M];pv=[];r=0
        for k in range(4):
            q=next((i for i in range(r,3) if M[i][k]%p),None)
            if q is None: continue
            M[r],M[q]=M[q],M[r];iv=pow(M[r][k],-1,p);M[r]=[x*iv%p for x in M[r]]
            for i in range(3):
                if i!=r: f=M[i][k];M[i]=[(x-f*y)%p for x,y in zip(M[i],M[r])]
            pv.append(k);r+=1
            if r==3: break
        if r<3: return
        fr=[k for k in range(4) if k not in pv][0];z=[0]*4;z[fr]=1
        for i,k in enumerate(pv): z[k]=-M[i][fr]%p
        return z
    def ap(z,x):
        s,t=hm(x);n,d=(z[0]*s+z[1]*t)%p,(z[2]*s+z[3]*t)%p
        return n*pow(d,-1,p)%p if d else 257
    for _ in range(5000):
        M=[]
        for x,y in random.sample(Q,3): s,t=hm(x);a,b=hm(y);M.append([b*s%p,b*t%p,-a*s%p,-a*t%p])
        z=ns(M)
        if not z or (z[0]*z[3]-z[1]*z[2])%p==0: continue
        k=sum(ap(z,x)==y for x,y in Q)
        if k>best[0]: best=(k,z)
        if k==len(Q)-9: break
    print(best[0],len(Q));I={ap(best[1],x):x for x in range(258)};s=''.join(chr(I[y]) for y in o['target']);print(s,hashlib.sha256(s.encode()).hexdigest()==o['answer_sha256']);open('st/47/1/ans','w').write(s)

def stage_48a():
    c=json.load(open('st/48/0/preferences.json'));L,R,C=c['left_preferences'],c['right_preferences'],c['costs'];n=9
    rl=[[p.index(j) for j in range(n)] for p in L];rr=[[p.index(j) for j in range(n)] for p in R];best=None;cnt=0
    for m in itertools.permutations(range(n)):
        ok=True
        for i in range(n):
            for j in L[i]:
                if j==m[i]: break
                if rr[j][i]<rr[j][m.index(j)]: ok=False;break
            if not ok: break
        if ok:
            cnt+=1;k=(sum(C[i][m[i]] for i in range(n)),m)
            if best is None or k<best: best=k
    print(cnt,best);open('st/48/0/ans','w').write(f'{best[0]}|'+','.join(map(str,best[1])))

def stage_48b():
    n=json.load(open('st/48/1/network.json'));print({k:v for k,v in n.items() if k not in('edges','nodes')})
    ed=[tuple(e[:8])+(tuple(e[8:11]),) for e in n['edges']]
    b=route(n['nodes'],ed,{e[8]:e[8] for e in ed},*n['checkpoints'],n['energy'] if 'energy' in n else n['energy_budget'],n['risk'] if 'risk' in n else n['risk_budget'],n['deadline'],n['permit_color'],n['permit_discount'],n.get('change_fee',n.get('transfer_fee')),max(e[7] for e in ed)+1)
    a='>'.join(b[4])+f'|{b[5]}|{b[0]}|{b[1]}';print(a);open('st/48/1/ans','w').write(a)

def stage_49a():
    o=json.load(open('st/49/0/observations.json'));G=collections.defaultdict(list)
    for s,k,p,b,crc in o['rows']: G[s,k,p,crc].append(b)
    out=b''
    for (s,k,p,crc),R in sorted(G.items()):
        r=set()
        for b in itertools.product(*[sorted({x[j] for x in R}) for j in range(8)]):
            if any(sum(x!=y for x,y in zip(b,z))>2 for z in R): continue
            q=p;m=bytearray()
            for x in b: q=x^k^q;m.append(q)
            if zlib.crc32(m)==crc: r.add(bytes(m))
        print(s,r);(z,)=r;out+=z
    print(out,hashlib.sha256(out).hexdigest()==o.get('answer_sha256'));open('st/49/0/ans','w').write(out.decode())

def stage_49b():
    D='st/49/1/';card=json.load(open(D+'mural-card.json'));n=card['size'];thr=card['threshold'];I={}
    for f in glob.glob(D+'tiles_*'):
        q=open(f,'rb').read().split(b'\n',3);W,H=map(int,q[1].split());I[f.split('tiles_')[1][:-4]]=np.frombuffer(q[3],np.uint8).reshape(H,W,3).astype(int)
    E={}
    for t,im in I.items():
        for k in range(4):
            m=np.rot90(im,-k);e=[m[0,1:-1],m[1:-1,-1],m[-1,1:-1][::-1],m[1:-1,0][::-1]]
            E[t,k]=(e,[bool(x.max()<=6) for x in e])
    K=list(E);mt={}
    def fit(a,sa,b,sb):
        if E[a][1][sa] or E[b][1][sb]: return False
        return abs(E[a][0][sa]-E[b][0][sb][::-1]).sum()<=thr
    R={a:{b for b in K if b[0]!=a[0] and fit(a,1,b,3)} for a in K};Dn={a:{b for b in K if b[0]!=a[0] and fit(a,2,b,0)} for a in K};print(sum(map(len,R.values()))/len(K))
    S=[]
    def go(i,G,used):
        if i==n*n: S.append(G[:]);return
        r,q=divmod(i,n);C=None
        if q: C=R[G[-1]]
        if r: C=Dn[G[i-n]] if C is None else C&Dn[G[i-n]]
        if C is None: C=[k for k in K if k[0]==card['anchor']]
        for k in C:
            if k[0] in used: continue
            d=E[k][1]
            if d==[r==0,q==n-1,r==n-1,q==0]: go(i+1,G+[k],used|{k[0]})
    go(0,[],frozenset());print(len(S));a=','.join(f'{t}:{k}' for t,k in S[0]);print(a);open(D+'ans','w').write(a)

def stage_50a():
    D='st/50/0/';r=json.load(open(D+'receiver.json'));pi=np.fromfile(D+'pilot.i16','<i2').astype(float);x=np.fromfile(D+'capture.i16','<i2').astype(float)
    g=np.flatnonzero(np.diff(np.sign(pi)))+1;L=np.diff(np.concatenate([[0],g,[len(pi)]]));print(L[:60]);b=int(np.bincount(L).argmax());e=np.flatnonzero(L==b+1);P=int(e[0]+1);print(b,P,np.diff(e)[:5])
    nb=16+r['payload_bytes']*2*7;nc=nb*31;ln=np.full(nc,b);ln[P-1::P]+=1;of=np.concatenate([[0],np.cumsum(ln)]);print(of[-1],len(x))
    cs=np.concatenate([[0],np.cumsum(x)]);sy=np.array([2*int(v)-1 for v in r['sync']]);C=np.array(r['chip_candidates']);res=[]
    for st in range(r['start_interval'][0],r['start_interval'][1]+1):
        if st+of[-1]>len(x): break
        ch=np.diff(cs[st+of]).reshape(nb,31);d=ch@C.T
        for k in range(len(C)):
            q=d[:16,k]@sy;res.append((abs(q),q,st,k,d[:,k]))
    res.sort(key=lambda z:-z[0]);print([z[1:4] for z in res[:6]])
    for _,q,st,k,d in res[:12]:
        bits=(np.sign(q)*d>0).astype(int);cw=bits[16:].reshape(7,-1).T;o=[];fx=0
        for w in cw:
            w=list(w);sdr=0
            for i in range(7):
                if w[i]: sdr^=i+1
            if sdr: w[sdr-1]^=1;fx+=1
            o.append(w[2]*8+w[4]*4+w[5]*2+w[6])
        B=bytes(o[i]*16+o[i+1] for i in range(0,len(o),2));ok=zlib.crc32(B[:32])==int.from_bytes(B[32:],'big');print(st,k,''.join(map(str,bits[:16]))==r['sync'],fx,B,ok)
        if ok: open(D+'ans','wb').write(B[:32]);break

def stage_50b():
    o=json.load(open('st/50/1/observations.json'));p=o['p'];lg={};x=1
    for e in range(65536): lg[x]=e;x=x*3%p
    E=[lg[y] for b,y in o['calibration']];print(E);s=''.join(chr(pow(t,pow(E[j%8],-1,65536),p)) for j,t in enumerate(o['target']));print(s,hashlib.sha256(s.encode()).hexdigest()==o['answer_sha256']);open('st/50/1/ans','w').write(s)

def stage_51a():
    D='st/51/0/';c=json.load(open(D+'archive-card.json'));k=json.load(open(D+'codec-calibration.json'));print([x for x in k])
    tab=[None]*95
    for w in k['witnesses']: tab[w['index']]=collections.Counter(w['observations']).most_common(1)[0][0]
    assert sorted(tab)==k['possible_characters'];B={}
    for f in glob.glob(D+'weaves_*'):
        b=open(f,'rb').read();crc,n,par=struct.unpack('>IHB',b[:7]);r=b[7:]
        if len(r)%2: continue
        ix=[];ok=1
        for i in range(0,len(r),2):
            if r[i]==0 or r[i+1]>=95: ok=0;break
            ix+=[r[i+1]]*r[i]
        if not ok or len(ix)!=n: continue
        t=tab[:];o=[]
        for i in ix: x=t.pop(i);o.append(x);t.insert(0,x)
        T=sorted(range(n),key=lambda i:(o[i],i))
        for s in range(n):
            q=s;m=bytearray()
            for _ in range(n): q=T[q];m.append(o[q])
            if zlib.crc32(m)==crc: B[bytes(m),par]=crc
    print(len(B));G=collections.defaultdict(list)
    for (m,par),crc in B.items():
        if m[2:3]==b'|' and m[:2].isdigit(): G[int(m[:2])].append((m,par,crc))
    print({i:len(v) for i,v in sorted(G.items())})
    def go(i,tag,ch):
        if i==c['parts']:
            if ch[-1][2]==c['terminal_crc32']: yield ch
            return
        for z in G[i]:
            if z[1]==tag: yield from go(i+1,z[2]&255,ch+[z])
    for ch in go(0,0,[]):
        a=b''.join(z[0][3:] for z in ch);w=b''.join(z[0] for z in ch);ok=[hashlib.sha256(z).hexdigest()==c['archive_sha256'] for z in (a,w)];print(ok)
        if any(ok): print(a.decode());open(D+'ans','wb').write(a)

def stage_51b():
    o=json.load(open('st/51/1/observations.json'));im=base64.b64decode(o['image']);print({k:v for k,v in o.items() if k!='image'},len(im));V={};i=0
    while (i:=im.find(bytes.fromhex('9d5352'),i))>=0:
        b=im[i+3:];i+=1
        if len(b)<43: continue
        s=struct.unpack('>H',b[:2])[0];L=b[22];e=23+L
        if len(b)<e+20: continue
        ok=zlib.crc32(b[:e+16])==int.from_bytes(b[e+16:e+20],'big'),hashlib.sha256(b[:e]).digest()[:16]==b[e:e+16]
        if all(ok): V[b[e:e+16]]=(s,b[6:22],b[23:e])
    print(len(V));g=bytes.fromhex(next(v for k,v in o.items() if 'term' in k));c=[]
    while any(g): s,p,d=V[g];c.append((s,d));g=p
    c.reverse();print([s for s,_ in c]);a=b''.join(d for _,d in c).decode();print(a,hashlib.sha256(a.encode()).hexdigest()==o.get('answer_sha256'));open('st/51/1/ans','w').write(a)

def stage_52a():
    j=json.load(open('st/52/0/observations.json'))
    for J in (sorted(j['journal']),):
        d={k:bytes.fromhex(v) for k,v in j['initial'].items()};C={}
        for _,op,*a in J:
            if op=='checkpoint': C[a[0]]=dict(d)
            elif op=='rollback': d=dict(C[a[0]])
            elif op=='rename': d[a[1]]=d.pop(a[0])
            else:
                b=bytearray(d[a[0]])
                for i,x in enumerate(bytes.fromhex(a[2])): b[a[1]+i]^=x
                d[a[0]]=bytes(b)
        h=d[j['target']];print(h.hex(),hashlib.sha256(h).hexdigest()==j['answer_sha256'],hashlib.sha256(h.hex().encode()).hexdigest()==j['answer_sha256'])
    open('st/52/0/ans','w').write(h.hex())

def stage_52b():
    c=json.load(open('st/52/1/clouds.json'));G=[tuple(g) for g in c['global']];out=[]
    for sc in sorted(c['scans'],key=lambda s:s['id']):
        b=[]
        for ax in itertools.permutations(range(3)):
            for sg in itertools.product((1,-1),repeat=3):
                L=[tuple(sg[i]*p[ax[i]] for i in range(3)) for p in sc['points']]
                q=collections.Counter(tuple(g[i]-l[i] for i in range(3)) for g in G for l in L).most_common(1)[0];b.append((q[1],ax,sg,q[0]))
        b.sort(reverse=True);print(sc['id'],len(sc['points']),b[0],b[1][0]);out.append(sc['id']+':'+','.join(map(str,b[0][1]+b[0][2]+b[0][3])))
    open('st/52/1/ans','w').write(';'.join(out))

def stage_53a():
    D='st/53/0/'; c=json.load(open(D+'directory-card.json'))
    B=collections.defaultdict(set)
    for f in glob.glob(D+'fragments_*'):
        b=open(f,'rb').read()
        for rev in 'AB':
            if rev=='A': pt,o,l,crc=struct.unpack('<BBHI',b[:8])
            else: crc,o,pt,l=struct.unpack('>IBBH',b[:8])
            p=b[8:]
            if len(p)!=l or l%2: continue
            w=(pt^(o*29))&255; p=bytes(x^w for x in p); out=bytearray();ok=1
            for i in range(0,l,2):
                n,v=(p[i],p[i+1]) if rev=='A' else (p[i+1],p[i])
                if n==0: ok=0;break
                out+=bytes([v])*n
            if not ok: continue
            q=0;r=bytearray()
            for v in out: q^=v; r.append(q)
            if zlib.crc32(r)==crc: B[(o,pt)].add((crc,bytes(r)))
    print({k:len(v) for k,v in B.items()})
    N=c['blocks'];sol=[]
    good=[None]*(N+1); allb=[(o,pt,crc,r) for (o,pt),v in B.items() for crc,r in v]
    def back(i): pass
    ok=[set() for _ in range(N)]
    ok[N-1]={(pt,crc,r) for o,pt,crc,r in allb if o==(N-1)%8 and crc==c['terminal_crc32']}
    for i in range(N-2,-1,-1):
        need={x[0] for x in ok[i+1]}; ok[i]={(pt,crc,r) for o,pt,crc,r in allb if o==i%8 and crc&255 in need}
    cnt=0
    def go(i,tag,h,ch):
        nonlocal cnt
        if i==N:
            cnt+=1
            if h.hexdigest()==c['archive_sha256']: sol.append(b''.join(ch)); return True
            return False
        for pt,crc,r in ok[i]:
            if pt==tag:
                h2=h.copy();h2.update(r)
                if go(i+1,crc&255,h2,ch+[r]): return True
    print([len(x) for x in ok])
    print(go(0,0,hashlib.sha256(),[]),cnt); print(sol)
    if sol: open(D+'ans','wb').write(sol[0])

def stage_53b():
    o=json.load(open('st/53/1/observations.json')); R=[]
    for p,s,t,a,b,q,cu in o['rows']:
        R.append([v for v in range(p) if (v*v-s*v+t)%p==0 and (a*v*v+b*v-q)%p==0 and (v**3+3*v+5-cu)%p==0])
    print(R)
    for r in itertools.product(*R):
        v=int(crt([x[0] for x in o['rows']],r)[0])
        if v<2**105: 
            print(v,hashlib.sha256(str(v).encode()).hexdigest()==o['answer_sha256'])
            if hashlib.sha256(str(v).encode()).hexdigest()==o['answer_sha256']: open('st/53/1/ans','w').write(str(v))

def stage_54a():
    c=json.load(open('st/54/0/projection.json'));M=c['measurements'];n=36;m=len(M);print({k:v for k,v in c.items() if k!='measurements'},m)
    bad=next(v for k,v in c.items() if k not in('width','height','max_cell','row_totals','column_totals','measurements'))
    A=np.array([x['mask'] for x in M]);b=np.array([x['reading'] for x in M]);RC=np.array([[int(i//6==r) for i in range(36)] for r in range(6)]+[[int(i%6==q) for i in range(36)] for q in range(6)]);t=c['row_totals']+c['column_totals']
    B=200;Z=np.zeros((12,m));I=np.eye(m)
    def sv(extra=None):
        co=[LinearConstraint(np.hstack([RC,Z]),t,t),LinearConstraint(np.hstack([A,-B*I]),-np.inf,b),LinearConstraint(np.hstack([A,B*I]),b,np.inf)]
        return milp(np.r_[np.zeros(n),np.ones(m)],constraints=co,integrality=np.ones(n+m),bounds=Bounds(0,np.r_[np.full(n,3),np.ones(m)]),options={'time_limit':500})
    r=sv();x=np.round(r.x[:n]).astype(int);d=[M[i]['id'] for i in range(m) if A[i]@x!=b[i]];print(r.status,r.fun,d,bad)
    a=''.join(map(str,x))+'|'+','.join(sorted(d));print(a);open('st/54/0/ans','w').write(a)

def stage_54b():
    c=json.load(open('st/54/1/gate-experiments.json'));n=json.load(open('st/54/1/network.json'));S={}
    for g in c['gates']:
        r=min((sum((((t-a)%p)<s)!=bool(v) for t,v in g['observations']),p,a,s) for p in range(3,10) for a in range(p) for s in range(1,p));S[g['gate']]=r[1:]
    E=collections.defaultdict(list);N=n['nodes'];ix={x:i for i,x in enumerate(N)}
    dag=all(ix[e[1]]<ix[e[2]] for e in n['edges']);print('dag',dag)
    for e in n['edges']: E[e[1]].append(e)
    c1,c2=n['checkpoints'];lab=collections.defaultdict(list);tot=0
    lab[N[0]]=[(0,0,0,0,(N[0],),'',(-1,0,0,False))]
    assert dag
    for u in N:
        G=collections.defaultdict(list)
        for l in sorted(lab[u]): 
            k=l[6];ok=True
            for m in G[k]:
                if m[0]<=l[0] and m[1]<=l[1] and m[2]<=l[2] and m[3]<=l[3] and (m[0]<l[0] or (m[4],m[5])<=(l[4],l[5])): ok=False;break
            if ok: G[k].append(l)
        L=[l for v in G.values() for l in v];tot+=len(L);lab[u]=L
        if u==N[-1]: break
        for co,t,en,ri,pa,vid,(col,mask,v,s2) in L:
            for id,_,w,toll,du,e,r,cl,g in E[u]:
                p,a,s=S[g];d=t
                while (d-a)%p>=s: d+=1
                if d+du>n['deadline'] or en+e>n['energy'] or ri+r>n['risk']: continue
                fee=n['change_fee'] if col not in(-1,cl) else 0
                for use in ((0,1) if v==1 and cl==n['permit_color'] else (0,)):
                    q=max(0,toll-n['permit_discount']) if use else toll
                    nv=2 if use else v
                    if w==c1 and nv==0: nv=1
                    lab[w].append((co+q+fee,d+du,en+e,ri+r,pa+(w,),id if use else vid,(cl,mask|1<<cl,nv,s2 or w==c2)))
    F=sorted(l for l in lab[N[-1]] if l[6][1]==15 and l[6][2]==2 and l[6][3])
    F.sort(key=lambda l:(l[0],l[1],l[4],l[5]));print(tot,F[:3]);b=F[0]
    a=';'.join(f'{g}:{p},{q},{s}' for g,(p,q,s) in sorted(S.items()))+'|'+'>'.join(b[4])+f'|{b[5]}|{b[0]}|{b[1]}';print(a);open('st/54/1/ans','w').write(a)

STAGES={
    1:(stage_01a,stage_01b,),
    2:(stage_02,),
    3:(stage_03,),
    4:(stage_04,),
    5:(stage_05,),
    6:(stage_06,),
    7:(stage_07,),
    8:(stage_08,),
    9:(stage_09,),
    10:(stage_10,stage_10b,),
    11:(stage_11,),
    12:(stage_12,),
    13:(stage_13,stage_13b,),
    14:(stage_14,),
    15:(stage_15a,stage_15b,),
    16:(stage_16,),
    17:(stage_17,),
    18:(stage_18,stage_18b,),
    19:(stage_19,stage_19b,),
    20:(stage_20,),
    21:(stage_21,),
    22:(stage_22,),
    23:(stage_23,),
    24:(stage_24,),
    25:(stage_25,),
    26:(stage_26,),
    27:(stage_27,),
    28:(stage_28,),
    29:(stage_29,stage_29b,),
    30:(stage_30,),
    31:(stage_31,),
    32:(stage_32,),
    33:(stage_33,),
    34:(stage_34,),
    35:(stage_35,),
    36:(stage_36,),
    37:(stage_37,),
    38:(stage_38,),
    39:(stage_39,),
    40:(stage_40,stage_40b,),
    41:(stage_41,),
    42:(stage_42,),
    43:(stage_43,),
    44:(stage_44,),
    45:(stage_45,),
    46:(stage_46,),
    47:(stage_47,),
    48:(stage_48a,stage_48b,),
    49:(stage_49a,stage_49b,),
    50:(stage_50a,stage_50b,),
    51:(stage_51a,stage_51b,),
    52:(stage_52a,stage_52b,),
    53:(stage_53a,stage_53b,),
    54:(stage_54a,stage_54b,),
}

def main():
    global IMAGE
    with open(sys.argv[1],'rb') as f: IMAGE=f.read()
    quiet=contextlib.redirect_stdout(io.StringIO())
    with quiet: key=layer1()
    print('layer 1:',key,flush=True)
    P=packets();total=0
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        for q in range(1,56):
            r=decrypt(P,q,key)
            if r[:4]!=b'PLR4': break
            n=extract(q,r);total+=n
            with contextlib.redirect_stdout(io.StringIO()):
                for f in STAGES[q]: f()
            key='\n'.join(open(f'st/{q}/{k}/ans').read() for k in range(n))
            print(f'stage {q:02}: {n} records solved',flush=True)
        os.chdir('/')
    print('records:',total)
    print(r.decode())

if __name__=='__main__': main()
