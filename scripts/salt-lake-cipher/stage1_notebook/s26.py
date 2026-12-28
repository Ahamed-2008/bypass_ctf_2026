from sl import *
o=rec(26)['observations'];p=257;P,Q=o['P'],o['Q']
done(26,*[[s,ev(P,s,p),ev(P,2*s%p,p),ev(Q,1,p)] for s in range(p) if all(ev(Q,t,p)==ev(P,t+s,p) for t in range(10))])
