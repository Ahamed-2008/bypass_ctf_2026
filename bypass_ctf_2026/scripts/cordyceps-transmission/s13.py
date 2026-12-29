import sys;sys.path.insert(0,'.')
from lib import *
q=load(13);c=J(q[0],'captures.json');d=J(q[0],'channel-calibration.json');cap={r['channel']:r['captured'] for r in c['records']};R=[]
for h in d['channels']:
    p=h['modulus'];b=(0,)
    for (x,y),(u,v) in itertools.combinations(h['test_vectors'],2):
        if (x-u)%p:
            g=(y-v)*pow(x-u,-1,p)%p;k=(y-g*x)%p;b=max(b,(sum((g*s+k-t)%p==0 for s,t in h['test_vectors']),g,k))
    R.append((h['channel'],p,(cap[h['channel']]-b[2])*pow(b[1],-1,p)%p))
M=1;T=[]
for _,p,_r in R:M*=p
for _,p,r in R:T.append(r*(M//p)*pow(M//p,-1,p)%M)
S=sum(T)%M
for bad in itertools.combinations(range(len(R)),c['faults']):
    m=M
    for i in bad:m//=R[i][1]
    x=S%m
    if x>>c['bit_limit']==0:break
print(x,sha(x.to_bytes(19,'big'))==c['sha256']);b=[r[0] for r in R if (x-r[2])%r[1]];print(b)
A=f"{x}|{','.join(sorted(b))}"
d=J(q[1]);P=d['p'];K=Counter()
for x,y in d['probes']:
    n=len(x);X=msolve([[x[(i-j)%n] for j in range(n)] for i in range(n)],[[v] for v in y],P)
    if X:K[tuple(v[0] for v in X)]+=1
print([v for k,v in K.most_common(3)])
if K.most_common(1)[0][1]>1:k=K.most_common(1)[0][0]
else:
    rows=[([x[(i-j)%n] for j in range(n)],y[i]) for x,y in d['probes'] for i in range(n)]
    while 1:
        t=random.sample(rows,n);X=msolve([r[0] for r in t],[[r[1]] for r in t],P)
        if X and sum((sum(a*b[0] for a,b in zip(r,X))-v)%P==0 for r,v in rows)>len(rows)*.6:k=[v[0] for v in X];break
B=b''.join(bytes(v[0] for v in msolve([[k[(i-j)%n] for j in range(n)] for i in range(n)],[[v] for v in y],P)) for y in d['target']).rstrip(b'\0')
print(B,sha(B)==d['answer_sha256']);save(13,A,B)
