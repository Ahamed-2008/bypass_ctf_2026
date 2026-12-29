from sl import *
R=rec(32)['observations']['rows'];c,b=ransac(R,8,257,6);done(32,[c,sorted(i for i,r in enumerate(R) if r[0] in b)])
