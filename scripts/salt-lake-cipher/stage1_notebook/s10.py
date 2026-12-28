from sl import *
o=rec(10)['observations'];P=o['p'];a=o['a']
def add(p,q):
    if p is None:return q
    if q is None:return p
    if p[0]==q[0]:
        if (p[1]+q[1])%P==0:return None
        l=(3*p[0]**2+a)*pow(2*p[1],-1,P)
    else:l=(q[1]-p[1])*pow(q[0]-p[0],-1,P)
    x=(l*l-p[0]-q[0])%P;return (x,(l*(p[0]-x)-p[1])%P)
G=tuple(o['G']);T={};Q=None
for k in range(16000):T.setdefault(Q,k);Q=add(Q,G)
done(10,[T[tuple(x) if x else None] for x in o['points']])
