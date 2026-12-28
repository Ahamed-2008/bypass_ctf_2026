import sys;sys.path.insert(0,'.')
from lib import *
q=load(19);d=J(q[0]);P=d['p'];R=[]
for a,b,y in d['shares']:
    x=[x for x in range(1,101) if (x*x+17*x+9)%P==a and (x**3+3*x)%P==b];assert len(x)==1;R.append((x[0],y))
while 1:
    t=random.sample(R,12);X=msolve([[pow(x,i,P) for i in range(12)] for x,_ in t],[[y] for _,y in t],P);c=[v[0] for v in X]
    if sum(ev(c,x,P)!=y for x,y in R)<=9:break
A=','.join(map(str,c));print(A,sha(A)==d['answer_sha256'])
d=J(q[1]);bs=d['bases'];n=len(bs)
def dg(v):
    r=[]
    for b in bs:r.append(v%b);v//=b
    return r
D=[(dg(v),e) for v,e in d['probes']]
S=[max((sum(a[i]==e[j] for a,e in D),i) for i in range(n)) for j in range(n)];print(S)
r=[0]*n
for j,(_,i) in enumerate(S):r[i]=d['target'][j]
v=0
for b,x in zip(bs[::-1],r[::-1]):v=v*b+x
B=str(v);print(B,sha(B)==d['answer_sha256']);save(19,A,B)
