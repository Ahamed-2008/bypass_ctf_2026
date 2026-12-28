from sl import *
o=rec(30)['observations'];P=257;R=o['rows'];F_=ransac(R,4,P,0)[0];C=[]
for a in range(P):
    b=(o['first_relabel']-a*R[0][0])%P
    if all(ev(F_,(a*x+b)%P,P)==z for x,_,z in R):C.append([a,b,F_])
done(30,*C,*[c[:2]+c[2] for c in C])
