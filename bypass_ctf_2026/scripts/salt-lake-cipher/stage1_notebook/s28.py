from sl import *
o=rec(28)['observations'];P=257;A,B,C,D=(o[k] for k in 'ABCD');X=mmul(minv(C,P),D,P)
print('bad',sum(a!=b for r,s in zip(mmul(mmul(A,X,P),A,P),B) for a,b in zip(r,s)))
done(28,[v for r in X for v in r],X)
