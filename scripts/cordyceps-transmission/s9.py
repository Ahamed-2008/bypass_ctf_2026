import sys;sys.path.insert(0,'.')
from lib import *
q=load(9);d=J(q[0]);c=J(q[0],'capture.json');P=d['modulus']
pm=Counter(tuple(l['canonical'].index(e) if e in l['canonical'] else -1 for e in l['exported']) for l in d['channel_labels']).most_common(3);print(pm);pm=pm[0][0]
def can(e):
    r=[0]*6
    for j,p in enumerate(pm):r[p]=e[j]
    return r
S=[(s['id'],s['stimulus']+[1],can(s['exported'])) for s in d['samples']]
ap=lambda X,v:[sum(v[i]*X[i][k] for i in range(len(v)))%P for k in range(6)]
while 1:
    t=random.sample(S,7);X=msolve([a[1] for a in t],[a[2] for a in t],P)
    if X is None:continue
    bad=[i for i,a,b in S if ap(X,a)!=b]
    if len(bad)<=d['sample_faults']:break
print(bad);prev=c['initial_feedback'];m=''
Mt=[[X[i][k] for i in range(6)] for k in range(6)]
for b in c['blocks']:
    y=can(b);x=[v[0] for v in msolve(Mt,[[(y[k]-X[6][k])%P] for k in range(6)],P)]
    m+=''.join(c['alphabet'][(u-v)%P] for u,v in zip(x,prev));prev=y
print(m,zlib.crc32(m.encode())==c['crc32'])
if zlib.crc32(m.encode())!=c['crc32']:
    for k in range(1,12):
        if zlib.crc32(m[:-k].encode())==c['crc32']:m=m[:-k];print('trim',k)
d=J(q[1]);p=d['p'];R=[]
import numpy as np
x=np.arange(p,dtype=np.int64);v=np.zeros(p,dtype=np.int64)
for a in d['coefficients'][::-1]:v=(v*x+a)%p
R=','.join(map(str,np.nonzero(v==0)[0]));print(R,sha(R)==d['answer_sha256'])
save(9,m+'|'+','.join(sorted(bad)),R)
