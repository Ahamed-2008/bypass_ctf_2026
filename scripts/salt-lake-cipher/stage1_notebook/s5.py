from sl import *
o=rec(5)['observations'];P=o['p'];p=o['traces'];e=[1]
for k in range(1,13):e.append(sum((-1)**(i-1)*e[k-i]*p[i-1] for i in range(1,k+1))*pow(k,-1,P)%P)
c=[(-1)**k*e[k]%P for k in range(13)][::-1]
R=[x for x in range(P) if ev(c,x,P)==0];print(R);done(5,R)
