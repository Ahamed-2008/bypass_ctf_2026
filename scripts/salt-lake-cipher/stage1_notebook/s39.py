from sl import *
o=rec(39)['observations'];P=257;c=ransac(list(enumerate(o['values'])),8,P,0)[0];t=o['t']
done(39,[ev(c,t,P),ev([i*v%P for i,v in enumerate(c)][1:],t,P),sum(a*b for a,b in zip(o['weights'],c))%P])
