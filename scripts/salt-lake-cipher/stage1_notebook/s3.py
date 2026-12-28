from sl import *
o=rec(3)['observations'];P=o['p'];F_,bad=ransac(o['samples'],16,P,7);print(len(bad),F_)
i=lambda a:pow(a,-1,P);L=F_[15];f=[c*i(L)%P for c in F_]
a=f[14]*i(5)%P;b=(f[13]-10*a*a)*i(5)%P;h=[0,b,a,1]
R=F_[:];g=[]
def divmod_(R):
    R=R[:];q=[0]*max(1,len(R)-3)
    for k in range(len(R)-4,-1,-1):
        q[k]=R[k+3]
        for j in range(4):R[k+j]=(R[k+j]-q[k]*h[j])%P
    return q,R[:3]
for _ in range(6):
    if len(R)<4:R,r=[0],R+[0]*(3-len(R))
    else:R,r=divmod_(R)
    print(r);g.append(r[0])
done(3,[h,g])
