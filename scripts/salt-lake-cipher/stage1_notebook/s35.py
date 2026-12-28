from sl import *
o=rec(35)['observations'];P=o['p'];m=o['moments'];n=7
c=[v[0] for v in msolve([[m[i+j] for j in range(n)] for i in range(n)],[[-m[i+n]%P] for i in range(n)],P)]+[1]
x=[t for t in range(P) if ev(c,t,P)==0];w=[v[0] for v in msolve([[pow(t,k,P) for t in x] for k in range(n)],[[m[k]] for k in range(n)],P)]
done(35,[list(t) for t in zip(x,w)])
