from sl import *
o=rec(14)['observations'];P=257;d=o['d'];C=[]
m=lambda a,b:((a[0]*b[0]+d*a[1]*b[1])%P,(a[0]*b[1]+a[1]*b[0])%P)
def rows(x):
    p=(1,0);A=[];B=[]
    for _ in range(7):A+=[p[0],d*p[1]%P];B+=[p[1],p[0]];p=m(p,x)
    return A,B
E_=[(rows(x),y) for x,y in o['rows']]
for t in itertools.combinations(E_,7):
    X=msolve([r for (a,b),_ in t for r in(a,b)],[[v] for _,y in t for v in y],P)
    if not X:continue
    c=[v[0] for v in X]
    if sum(all(sum(p*q for p,q in zip(r,c))%P==v for r,v in zip(ab,y)) for ab,y in E_)==14:C=[[c[i],c[i+1]] for i in range(0,14,2)];break
done(14,C)
