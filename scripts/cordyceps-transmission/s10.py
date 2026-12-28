import sys;sys.path.insert(0,'.')
from lib import *
q=load(10);d=J(q[0]);P=d['p'];A=b''
L=dict(map(tuple,d['lane_calibration']));S=defaultdict(list)
for s,l,y in d['packets']:S[s].append((L[l],y))
for s in sorted(S):
    X=msolve([[pow(x,i,P) for i in range(6)] for x,y in S[s]],[[y] for x,y in S[s]],P)
    print(s,X and bytes(v[0] for v in X));A+=bytes(v[0] for v in X)
print(A,sha(A)==d['answer_sha256'])
d=J(q[1]);p=d['modulus'];D={}
for r in d['readings']:D[r['a'],r['b']]=r['delta'];D[r['b'],r['a']]=-r['delta']%p
n=d['nodes'];r0,v0=d['anchor'];ph={r0:v0}
for b in n:
    if b!=r0:ph[b]=(v0+Counter([(D[r0,k]+D[k,b])%p for k in n if k not in(r0,b)]+[D[r0,b]]).most_common(1)[0][0])%p
for _ in range(5):
    for b in n:
        if b!=r0:ph[b]=Counter((ph[k]+D[k,b])%p for k in n if k!=b).most_common(1)[0][0]
bad=sorted(r['id'] for r in d['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p)
print(len(bad),d['faults'])
save(10,A,','.join(str(ph[k]) for k in n)+'|'+','.join(bad))
