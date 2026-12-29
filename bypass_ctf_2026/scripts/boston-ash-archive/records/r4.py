import json,random,hashlib,zlib
from fractions import Fraction as F
d=json.load(open('rec04_0/observations.json'));P=[(x,y,F(u),F(v)) for x,y,u,v in d['control']]
def sol(A):
    n=len(A[0])-1;A=[r[:] for r in A]
    for i in range(n):
        p=next((r for r in range(i,len(A)) if A[r][i]),None)
        if p is None:return
        A[i],A[p]=A[p],A[i];q=A[i][i];A[i]=[v/q for v in A[i]]
        for r in range(len(A)):
            if r!=i and A[r][i]:f=A[r][i];A[r]=[a-f*b for a,b in zip(A[r],A[i])]
    return [A[i][n] for i in range(n)]
best=(0,)
while best[0]<20:
    A=[]
    for x,y,u,v in random.sample(P,4):
        A+=[[F(x),F(y),F(1),F(0),F(0),F(0),-u*x,-u*y,101*u],[F(0),F(0),F(0),F(x),F(y),F(1),-v*x,-v*y,101*v]]
    h=sol(A)
    if not h:continue
    def ap(x,y):
        w=h[6]*x+h[7]*y+101
        return ((h[0]*x+h[1]*y+h[2])/w,(h[3]*x+h[4]*y+h[5])/w) if w else None
    s=sum(ap(x,y)==(u,v) for x,y,u,v in P)
    if s>best[0]:best=(s,h)
t=tuple(map(F,d['photograph']));A1=[f'{x},{y}' for x in range(-20,21) for y in range(-20,21) if ap(x,y)==t];print(best[0],A1,[hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256'] for a in A1])
e=json.load(open('rec04_1/compound-lexicon.json'));print({k:(v if len(str(v))<400 else len(v)) for k,v in e.items()})