# Bit permutation plus a common parity bit: recover the permutation by correlation, solve the parity, invert.
from lib import *
import hashlib
from collections import Counter
o,e=note(23);d=e['observations.json'];P=d['probes'];n=len(P)
X=[sum((x>>b&1)<<k for k,(x,_) in enumerate(P)) for b in range(32)]
Y=[sum((y>>b&1)<<k for k,(_,y) in enumerate(P)) for b in range(32)]
pi=[None]*32;rel=[0]*32;S=[]
for j in range(1,32):
    b=[]
    for u,v in itertools.combinations(range(32),2):
        w=bin(X[u]^X[v]^Y[0]^Y[j]).count('1');b.append((min(w,n-w),u,v,int(w>n/2)))
    b=min(b);S.append(b)
print(n,[s[0] for s in S]);pi[0]=(set(S[0][1:3])&set(S[1][1:3])).pop()
for j,(w,u,v,c) in enumerate(S,1): pi[j]=u+v-pi[0];rel[j]=c
print(sorted(pi)==list(range(32)))
rows=[]
for k,(x,y) in enumerate(P):
    v=Counter((y>>i&1)^(x>>pi[i]&1)^rel[i] for i in range(32)).most_common(1)[0][0]
    rows.append(([x>>b&1 for b in range(32)]+[1],v))
c=solve([r for r,_ in rows],[v for _,v in rows],2);print(c)
A_=[[(c[b]^(b==pi[i])) for b in range(32)] for i in range(32)]
out=b''
for t in d['target']:
    x=solve(A_,[(t>>i&1)^rel[i]^c[32] for i in range(32)],2);out+=sum(v<<b for b,v in enumerate(x)).to_bytes(4,'little')
a=out.rstrip(b'\0').decode();print(out,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);commit(23,a)
