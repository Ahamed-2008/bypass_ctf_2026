# Recon: residuals against the baseline frame (red/blue sign carries the bits).
import pickle,numpy as np
from PIL import Image
from collections import defaultdict
S='work/'
F=pickle.load(open(S+'F.pkl','rb'));base=F[0][1].astype(int)
bc=base[128:392,64:136];crop=base[300:476,64:640]
g=defaultdict(list)
for k,x in F[9:]:g[k].append(x.astype(int)-bc)
ks=sorted(g)
print(np.unique(g[1][0],return_counts=True)); print(g[1][0][100,:6])
T=[sum(g[k]) for k in ks];P=[np.sign(g[k][0]*g[k][1]*g[k][2]) for k in ks]
print('sum',np.unique(T[0],return_counts=True),'prod',np.unique(P[0],return_counts=True))
def n(a):
    a=a.astype(float);return ((a-a.min())/(np.ptp(a) or 1)*255).astype('uint8')
def sheet(L):return np.vstack([np.hstack(L[:20]),np.hstack(L[20:])])
for nm,L in(('sum',T),('prod',P)):Image.fromarray(n(sheet(L).mean(2))).save(S+f'out/{nm}.png')
A=[x.astype(int)-crop for _,x in sorted(F[1:9],key=lambda q:q[0])]
for i,a in enumerate(A):print(i,np.unique(a,return_counts=True))
Image.fromarray(n(np.vstack([a.mean(2) for a in A[:4]]))).save(S+'out/Ad.png')
Image.fromarray(n(np.vstack([a.mean(2) for a in A[4:]]))).save(S+'out/Ad2.png')
s=sum(A);print('sumA',np.unique(s,return_counts=True));Image.fromarray(n(s.mean(2))).save(S+'out/Asum.png')
print('----')
B=[[ (r[...,0]>0).astype(int) for r in g[k]] for k in ks]
Z=lambda L:sheet([np.pad(x*255,2,constant_values=128) for x in L]).astype('uint8')
Image.fromarray(Z([b[0]^b[1]^b[2] for b in B])).save(S+'out/rx.png')
Image.fromarray(Z([(b[0]+b[1]+b[2])>1 for b in B]) ).save(S+'out/rm.png')
Image.fromarray(np.vstack([n(a[...,c]) for a in A[:3] for c in (0,)]+[n(s[...,c]) for c in range(3)])).save(S+'out/Ar.png')
