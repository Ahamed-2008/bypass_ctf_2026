from sl import *
o=rec(34)['observations'];h,y=o['h'],o['y'];n=len(h)
done(34,[v[0] for v in msolve([[h[(i-j)%n] for j in range(n)] for i in range(n)],[[v] for v in y],o['p'])])
