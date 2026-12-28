import json,hashlib,itertools,collections,random
from fractions import Fraction as F
d=json.load(open('rec12_0/observations.json'));T=collections.defaultdict(list)
for c,u,l in d['tie_points']:T[c].append((u,l))
Q={}
for c,P in T.items():
    b=(0,)
    for (x,p),(y,q),(z,r) in itertools.combinations(P,3):
        if len({x,y,z})<3:continue
        a=(F(r-p,z-x)-F(q-p,y-x))/(z-y)
        if a.denominator!=1 or a<=0:continue
        B=F(q-p,y-x)-a*(x+y)
        if B.denominator!=1:continue
        C=p-a*x*x-B*x;s=sum(a*u*u+B*u+C==l for u,l in P);b=max(b,(s,int(a),int(B),int(C)))
    Q[c]=b[1:];print(c,b,len(P))
o=[]
for c,l in d['targets']:
    a,b,e=Q[c];h=[t for t in range(100000) if a*t*t+b*t+e==l];o.append(h);
print(o);A1=','.join(str(h[0]) for h in o);print(hashlib.sha256(A1.encode()).hexdigest()==d['answer_sha256'])
k=json.load(open('rec12_1/channel-calibration.json'));q=json.load(open('rec12_1/captures.json'));cap={r['channel']:r['captured'] for r in q['records']};R=[]
for c in k['channels']:
    p=c['modulus'];V=c['test_vectors'];b=(0,)
    for (x,y),(u,v) in itertools.combinations(V,2):
        if (x-u)%p:
            g=(y-v)*pow(x-u,-1,p)%p;h=(y-g*x)%p;b=max(b,(sum((g*s+h)%p==t for s,t in V),g,h))
    assert b[0]==len(V)-2;R.append((c['channel'],p,(cap[c['channel']]-b[2])*pow(b[1],-1,p)%p))
while 1:
    x=0;M=1
    for _,p,r in random.sample(R,16):x+=M*((r-x)*pow(M,-1,p)%p);M*=p
    if x<1<<150:
        bad=[c for c,p,r in R if x%p!=r]
        if len(bad)==5:break
print(x,bad,hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==q['sha256'])
json.dump([A1,f'{x}|'+','.join(sorted(bad))],open('ans12.json','w'))