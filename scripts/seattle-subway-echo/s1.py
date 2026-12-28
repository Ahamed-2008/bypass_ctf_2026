import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 1: Rational Refraction + Rotated Bit Bus
import json,random,hashlib
from lib import solve_mod
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];p=J['prime'];rows=J['rows'];dn,dd=J['numerator_degree'],J['denominator_degree']
ev=lambda c,x:sum(a*pow(x,i,p) for i,a in enumerate(c))%p
k=dn+1+dd
while True:
    S=random.sample(rows,k)
    A=[[pow(x,i,p) for i in range(dn+1)]+[(-y*pow(x,i,p))%p for i in range(dd)] for x,y in S]
    s=solve_mod(A,[y*pow(x,dd,p)%p for x,y in S],p)
    if not s: continue
    N=s[:dn+1];Dd=s[dn+1:]+[1]
    bad=[x for x,y in rows if ev(Dd,x)==0 or ev(N,x)*pow(ev(Dd,x),-1,p)%p!=y]
    if len(bad)==J['faults']: break
a1=','.join(map(str,N))+'|'+','.join(map(str,Dd))+'|'+','.join(map(str,sorted(bad)))
J=R[1]['observations'][0]['json'];P=J['probes']
def perm(P):
    m={}
    for j in range(32):
        best=max(((sum(((a>>i)^(b>>j))&1 for a,b in P),i) for i in range(32)),key=lambda t:abs(t[0]-len(P)/2))
        m[j]=(best[1],1 if best[0]>len(P)/2 else 0)
    return m
m=perm(P);mi={i:(j,b) for j,(i,b) in m.items()}
f=lambda t:sum((((t>>mi[i][0])&1)^mi[i][1])<<i for i in range(32))
a2=b''.join(f(t).to_bytes(4,'little') for t in J['target']).rstrip(b'\0').decode()
assert hashlib.sha256(a2.encode()).hexdigest()==J['answer_sha256']
print(json.dumps([a1,a2]))
