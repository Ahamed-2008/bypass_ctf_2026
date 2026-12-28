# Recon: cell sizes, frame correlations, and the readable instruction plane (work/out/W.png).
exec(open('02_residuals.py').read().split("print('----')")[0].replace('print(','(lambda *a:None)('))
import builtins
B={k:[(r[...,0]>0).astype(int) for r in g[k]] for k in ks}
C={k:[b[3::6,3::6] for b in B[k]] for k in ks}
print('6x6 constant:',all((np.kron(c,np.ones((6,6),int))==b).all() for k in ks for b,c in zip(B[k],C[k])))
al=np.array([c for k in ks for c in C[k]]);print('mean per col',al.mean((0,1)).round(2));print('mean per row',al.mean((0,2)).round(2))
for k in ks[:2]:
  print('delay',k)
  for r in range(44):print(r,*[''.join(map(str,c[r])) for c in C[k]],''.join(map(str,C[k][0][r]^C[k][1][r]^C[k][2][r])))
print('--big')
R=[a[...,0] for a in A];
print('G',[np.unique(a[...,1]).tolist() for a in A][:2],'R+B',[np.abs(a[...,0]+a[...,2]).max() for a in A])
for i in range(3):print(R[i][:8,:16])
print('2x2 const',[(np.kron(r[::2,::2],np.ones((2,2)))==r).all() for r in R])
print(np.corrcoef([r.ravel() for r in R]).round(2))
print('=====')
q=[r[::2,::2]//2 for r in R]
W=sum(q[:5])-sum(q[5:])
print(np.unique(W,return_counts=True), np.unique(sum(q),return_counts=True))
Image.fromarray(np.kron(np.vstack([n(W),n(sum(q)),n(np.abs(W)),n(W%2),n(W%3)]),np.ones((3,3))).astype('uint8')).save(S+'out/W.png')
# distinct 12-bit words
from collections import Counter
c=Counter(''.join(map(str,r)) for k in ks for m in C[k] for r in m)
print(len(c),sum(c.values()));print(sorted(c.items())[:80])
cp=[Counter(''.join(map(str,r)) for m in C[k] for r in m) for k in ks]
print([len(x) for x in cp]); print(Counter(cp[0].values()))
