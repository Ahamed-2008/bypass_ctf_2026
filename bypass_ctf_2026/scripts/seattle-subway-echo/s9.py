import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 9: Eight-Lane Stegogram + Circular Multiplication
import json,hashlib
from lib import solve_mod
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];P=J['probes']
m={}
for j in range(8):
    best=max(((sum(((a>>i)^(b>>j))&1 for a,b in P),i) for i in range(8)),key=lambda t:abs(t[0]-len(P)/2))
    m[j]=(best[1],1 if best[0]>len(P)/2 else 0)
mi={i:(j,b) for j,(i,b) in m.items()};f=lambda t:sum((((t>>mi[i][0])&1)^mi[i][1])<<i for i in range(8))
def ham(w):
    b=[0]+[(w>>(i-1))&1 for i in range(1,8)];s=0
    for i in range(1,8):
        if b[i]: s^=i
    if s: b[s]^=1
    return (b[3]<<3)|(b[5]<<2)|(b[6]<<1)|b[7]
nib=[ham(f(c)) for c in J['channel']];a1=bytes(nib[i]<<4|nib[i+1] for i in range(0,len(nib),2))
assert hashlib.sha256(a1).hexdigest()==J['answer_sha256']
J=R[1]['observations'][0]['json'];p=J['p'];n=17;pr=J['probes'];A=[];b=[]
for x,y in pr[:3]:
    for i in range(n): A.append([x[(i-j)%n] for j in range(n)]);b.append(y[i])
k=solve_mod(A,b,p);out=[]
for y in J['target']: out+=solve_mod([[k[(i-j)%n] for j in range(n)] for i in range(n)],y,p)
a2=bytes(out).rstrip(b'\0').decode();assert hashlib.sha256(a2.encode()).hexdigest()==J['answer_sha256']
print(json.dumps([a1.decode(),a2]))
