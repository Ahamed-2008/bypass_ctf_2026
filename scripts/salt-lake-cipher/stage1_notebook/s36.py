from sl import *
S=rec(36)['observations']['states'];X=msolve(S[:-1],S[1:],257);M=[list(r) for r in zip(*X)]
done(36,[v for r in M for v in r])
