from sl import *
o=rec(42)['observations'];P=257;R=o['rows'];F_=ransac(R,7,P,0)[0];(x,u),(y,v)=o['anchors'];b=(v-u)*pow(y-x,-1,P)%P;a=(u-b*x)%P
print(all(ev(F_,(a+b*x)%P,P)==z for x,_,z in R));q=[ev(F_,(a+b*x)%P,P) for x in o['query']]
done(42,[a,b,q],[a,b]+q)
