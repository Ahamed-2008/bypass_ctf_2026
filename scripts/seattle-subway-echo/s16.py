import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 16: Nonlinear Parity + Interaction Ghost
import json,random,zlib,itertools
from fractions import Fraction as F
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];E=J['examples']
mons=[()]+[(i,) for i in range(8)]+list(itertools.combinations(range(8),2))
feat=lambda x:sum(1<<k for k,m in enumerate(mons) if all(x>>i&1 for i in m))
par=lambda z:bin(z).count('1')&1
def gf2(rows,n):
    piv={}
    for r,v in rows:
        for c in sorted(piv,reverse=True):
            if r>>c&1: r^=piv[c][0];v^=piv[c][1]
        if r:
            c=r.bit_length()-1
            for c2 in piv:
                if piv[c2][0]>>c&1: piv[c2]=(piv[c2][0]^r,piv[c2][1]^v)
            piv[c]=(r,v)
    return None if len(piv)<n else sum(piv[c][1]<<c for c in piv)
n=len(mons);fs=[(feat(x),y) for x,y in E];co=[]
for j in range(8):
    best=None
    for _ in range(3000):
        s=gf2([(f,(y>>j)&1) for f,y in random.sample(fs,n+8)],n)
        if s is None: continue
        e=sum(par(s&f)!=(y>>j)&1 for f,y in fs)
        if best is None or e<best[0]: best=(e,s)
        if e<=len(fs)//12: break
    co.append(best[1])
P=[sum(par(co[j]&feat(x))<<j for j in range(8)) for x in range(256)];assert len(set(P))==256
inv={v:k for k,v in enumerate(P)};m=bytes(inv[c] for c in J['ciphertext']);assert zlib.crc32(m)==J['crc32']
a1=m.decode()+'|'+bytes(P).hex()
S=R[1]['observations'][0]['json'];rows=S['rows'];bd=S['bound'];res=[]
for a,b in itertools.combinations(range(6),2):
    X=[[1]+r['features']+[r['features'][a]*r['features'][b]] for r in rows];Y=[r['output'] for r in rows]
    for _ in range(1500):
        idx=random.sample(range(len(rows)),8)
        M=[[F(v) for v in X[i]]+[F(Y[i])] for i in idx];okr=True
        for c in range(8):
            pv=next((r for r in range(c,8) if M[r][c]),None)
            if pv is None: okr=False;break
            M[c],M[pv]=M[pv],M[c];M[c]=[v/M[c][c] for v in M[c]]
            for r in range(8):
                if r!=c and M[r][c]: f=M[r][c];M[r]=[u-f*w for u,w in zip(M[r],M[c])]
        if not okr: continue
        cf=[M[i][8] for i in range(8)]
        if any(v.denominator!=1 or abs(v)>bd for v in cf) or cf[7]==0: continue
        bad=[rows[i]['id'] for i in range(len(rows)) if sum(c*x for c,x in zip(cf,X[i]))!=Y[i]]
        if len(bad)==S['corrupt_rows']: res.append((a,b,[int(v) for v in cf],sorted(bad)));break
assert len(res)==1;a,b,cf,bad=res[0]
print(json.dumps([a1,f"{a},{b}|{','.join(map(str,cf))}|{','.join(bad)}"]))
