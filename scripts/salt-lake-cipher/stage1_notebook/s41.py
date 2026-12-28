from sl import *
o=rec(41)['observations'];P=257;A=o['A'];D=mmul(A,[list(r) for r in zip(*A)],P);y=o['output']
v=[t[0] for t in msolve(D,[[t] for t in y],P)];q=sum(a*b for a,b in zip(v,y))%P
done(41,[v,q],v+[q])
