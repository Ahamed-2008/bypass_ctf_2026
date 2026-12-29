from sl import *
M=1;N=0;R=rec(22)['observations']['rows']
for p,q,g,y in R:M*=q
for p,q,g,y in R:N+=next(x for x in range(q) if pow(g,x,p)==y)*(M//q)*pow(M//q,-1,q)
done(22,N%M)
