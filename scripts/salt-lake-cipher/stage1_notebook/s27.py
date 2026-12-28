from sl import *
o=rec(27)['observations'];P=257;F_=o['F'];D=o['Q'][:]
for i,v in enumerate(o['R']):D[i]=(D[i]-v)%P
r=[x for x in range(P) if ev(F_,x,P)==0 and ev(D,x,P)==0];print(r);C=[]
for t in itertools.combinations(r,4):
    g=[1]
    for x in t:g=pmul(g,[-x%P,1],P)
    C.append(g)
done(27,*C)
