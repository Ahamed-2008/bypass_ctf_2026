import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 3: Resonance Kernel + Fractional Press
import json,random,zlib
from fractions import Fraction as F
R=json.load(open(sys.argv[1]))
o={x['name']:x['json'] for x in R[0]['observations']};C=o['impulse-calibration.json'];K=o['shuffled-ring.json']
def solveQ(A,b):
    n=len(A[0]);M=[[F(v) for v in r]+[F(y)] for r,y in zip(A,b)]
    for c in range(n):
        r=next((r for r in range(c,n) if M[r][c]),None)
        if r is None: return None
        M[c],M[r]=M[r],M[c];M[c]=[x/M[c][c] for x in M[c]]
        for r2 in range(n):
            if r2!=c and M[r2][c]: f=M[r2][c];M[r2]=[x-f*y for x,y in zip(M[r2],M[c])]
    return [M[i][n] for i in range(n)]
T=C['trials']
while True:
    S=random.sample(T,10);s=solveQ([x+[1] for x,_ in S],[y for _,y in S])
    if not s or any(v.denominator!=1 for v in s): continue
    s=[int(v) for v in s]
    if s[0]!=1: continue
    if sum(sum(a*b for a,b in zip(s,x+[1]))!=y for x,y in T)==C['faults']: break
c,bias=s[:9],s[9];Y=K['samples'];n=len(Y)
for r in range(n):
    y=Y[r:]+Y[:r];m=list(K['history_oldest_first']);ok=True
    for t in range(n):
        v=y[t]-bias-sum(c[i]*m[-i] for i in range(1,9))
        if not 32<=v<127: ok=False;break
        m.append(v)
    if ok and zlib.crc32(bytes(m[8:]))==K['message_crc32']: a1=bytes(m[8:]).decode()+'|'+','.join(map(str,s))
P=R[1]['observations'][0]['json'];w=P['weights'];W=sum(w);al=P['alphabet']
x=F(int(P['tag_hex'],16),2**P['denominator_power']);lo,hi=F(0),F(1);out=''
for _ in range(P['length']):
    span=hi-lo;acc=lo
    for ch,wi in zip(al,w):
        nhi=acc+span*wi/W
        if acc<=x<nhi: lo,hi=acc,nhi;out+=ch;break
        acc=nhi
assert zlib.crc32(out.encode())==P['crc32']
print(json.dumps([a1,out]))
