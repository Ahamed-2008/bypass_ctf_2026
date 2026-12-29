# 20-bit affine map over GF(2) with sparse bit errors: Walsh-Hadamard transform per output bit finds each parity mask, then invert the capture.
from lib import *
import numpy as np
o,e=note(3);d=e['binary-calibration.json'];T=d['traces'];R=[]
for b in range(20):
    f=np.zeros(1<<20,np.int32)
    for x,y in T: f[x]+=1-2*(y>>b&1)
    h=1
    for k in range(20):
        g=f.reshape(-1,2,1<<k);f=np.stack([g[:,0]+g[:,1],g[:,0]-g[:,1]],1).reshape(-1)
    a=np.abs(f);i=int(a.argmax());srt=np.partition(a,-2)[-2:];R.append((i,int(f[i]<0)));print(b,srt,(len(T)-srt)//2)
A_=[[m>>j&1 for j in range(20)] for m,_ in R]
out=[]
for y in d['capture']:
    x=solve(A_,[(y>>b&1)^R[b][1] for b in range(20)],2);out.append('%05x'%sum(v<<j for j,v in enumerate(x)))
commit(3,','.join(out))
