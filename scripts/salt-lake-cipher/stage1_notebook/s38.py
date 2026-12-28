from sl import *
o=rec(38)['observations'];p=257;P,Q=o['P'],o['Q']
done(38,*[[s,[ev(P,s*i%p,p) for i in range(1,8)]] for s in range(p) if all(a*pow(s,i,p)%p==b for i,(a,b) in enumerate(zip(P,Q)))])
