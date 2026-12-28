# Six-channel affine encoder over F31: undo the bus permutation, fit the affine map from 7-sample random subsets (RANSAC), invert the chained capture.
import sys;sys.path.insert(0,'.')
import json,random,zlib
from collections import Counter
from ledger_core import *
o=json.loads(dec(1,tok));cal,cap=[e['json'] for e in o['evidence']]
p=31
pm=Counter(tuple(c['canonical'].index(v) for v in c['exported']) for c in cal['channel_labels']).most_common();print(pm)
pm=pm[0][0]
def can(e):
    r=[0]*6
    for j,v in enumerate(e): r[pm[j]]=v
    return r
S=[(s['id'],s['stimulus']+[1],can(s['exported'])) for s in cal['samples']]
random.seed(1)
while 1:
    C=random.sample(S,7)
    W=[solve([c[1] for c in C],[c[2][k] for c in C],p) for k in range(6)]
    if None in W: continue
    bad=[i for i,x,y in S if any(sum(a*b for a,b in zip(w,x))%p!=v for w,v in zip(W,y))]
    if len(bad)<=9:break
prev=cap['initial_feedback'];t=''
for b in cap['blocks']:
    y=can(b);x=solve([w[:6] for w in W],[(v-w[6])%p for v,w in zip(y,W)],p)
    t+=''.join(cap['alphabet'][(a-q)%p] for a,q in zip(x,prev));prev=y
print(t,zlib.crc32(t.encode()),cap['crc32'])
a=t+'|'+','.join(bad);print('ANS',a)
r=dec(2,a);print('note 2 unlocked' if r else 'WRONG')
open('a.json','w').write(json.dumps([tok,a]));open('n2.json','wb').write(r)
