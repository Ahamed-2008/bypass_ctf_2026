from sl import *
o=rec(25)['observations'];P=257;R=o['rows'];E=[]
for k,K in((1,4),(2,7),(3,10)):E.append(ransac([(r[0],r[k]) for r in R],K,P,4)[0]+[0]*4)
e1,e2,e3=E;c0=[t for t in range(P) if (t**3-e1[0]*t*t+e2[0]*t-e3[0])%P==0];print(c0);out=[]
def m(a,b):return (pmul(a,b,P)+[0]*4)[:4]
for c in c0:
    f=[c,0,0,0];iv=pow(3*c*c-2*e1[0]*c+e2[0],-1,P)
    for k in(1,2,3):
        f2=m(f,f);f3=m(f2,f);a=m(e1[:4],f2);b=m(e2[:4],f)
        f[k]=-(f3[k]-a[k]+b[k]-e3[k])*iv%P
    out.append(f)
done(25,out)
