from sl import *
o=rec(43)['observations'];n=o['positions'];R=o['rows']
done(43,[v[0] for v in msolve([[int(k in(i,j)) for k in range(n)] for i,j,_ in R],[[s] for *_,s in R],o['p'])])
