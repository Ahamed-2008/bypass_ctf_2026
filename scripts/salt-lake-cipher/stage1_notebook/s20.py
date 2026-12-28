from sl import *
o=rec(20)['observations'];X=[o['minimum']];C=Counter(o['pair_sums'])
while len(X)<9:
    n=min(+C)-X[0]
    for x in X:C[x+n]-=1;assert C[x+n]>=0
    X.append(n)
print(X,sum(X)==o['total'],X[-1]==o['maximum']);done(20,X)
