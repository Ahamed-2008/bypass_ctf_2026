import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 4: Differential Phase + Unwritten Parities
import json,zlib,cmath,math,collections,hashlib
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];N=J['block_samples'];k=J['bin']
def ph(x): return [cmath.phase(sum(x[b*N+i]*cmath.exp(-2j*math.pi*k*i/N) for i in range(N))) for b in range(len(x)//N)]
def inc(x):
    p=ph(x);return [round(((p[i+1]-p[i])/(math.pi/2)))%4 for i in range(len(p)-1)]
pi=inc(J['pilot']);mp=collections.Counter(zip(pi,J['pilot_text'][-len(pi):]))
m={a:b for (a,b),_ in mp.most_common()[::-1]}
bits=''.join(format(int(m[v]),'02b') for v in inc(J['target']))
a1=bytes(int(bits[i:i+8],2) for i in range(0,len(bits)//8*8,8))
assert hashlib.sha256(a1).hexdigest()==J['answer_sha256']
P=R[1]['observations'][0]['json'];n=P['width']**2;kn={int(a):b for a,b in P['known'].items()}
unk=[i for i in range(n) if i not in kn];ix={c:j for j,c in enumerate(unk)};rows=[]
for q in P['parities']:
    r=0;v=q['parity']
    for c in q['cells']:
        if c in kn: v^=kn[c]
        else: r|=1<<ix[c]
    rows.append([r,v])
piv={}
for r,v in rows:
    for c,(pr,pv) in piv.items():
        if r>>c&1: r^=pr;v^=pv
    if r:
        c=r.bit_length()-1
        for c2 in piv:
            if piv[c2][0]>>c&1: piv[c2]=[piv[c2][0]^r,piv[c2][1]^v]
        piv[c]=[r,v]
kn.update({unk[c]:v for c,(r,v) in piv.items()})
a2=''.join(str(kn[i]) for i in range(n));assert zlib.crc32(a2.encode())==P['checksum']
print(json.dumps([a1.decode(),a2]))
