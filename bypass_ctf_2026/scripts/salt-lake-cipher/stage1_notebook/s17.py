from sl import *
o=rec(17)['observations'];P=257;R=o['rows'];n=len(R)
def eq(s,t):
    z=[0,0,0];return [s+z+[-t[0]*v for v in s] if t[2]==1 else None, z+s+[-t[1]*v for v in s]]
def good(H,s,t):
    y=[sum(a*b for a,b in zip(H[3*i:3*i+3],s))%P for i in range(3)]
    return any(y) and all((y[i]*t[j]-y[j]*t[i])%P==0 for i in range(3) for j in range(i))
def eq(s,t):
    z=[0]*3;c=lambda k:[t[k]*v for v in s];m=lambda k:[-t[k]*v for v in s]
    return [c(2)+z+m(0),z+c(2)+m(1),c(1)+m(0)+z]
while 1:
    N=nullsp([r for s,t in random.sample(R,4) for r in eq(s,t)],9,P)
    if len(N)==1 and N[0][8] and sum(good(N[0],s,t) for s,t in R)==n-7:break
iv=pow(N[0][8],-1,P);done(17,[v*iv%P for v in N[0]])
