from sl import *
o=rec(16)['observations'];P=257;E=[]
pw=lambda x,i:pow(x,i,P) if i>=0 else 0
for x,y,d in o['rows']:
    E.append(([pw(x,i) for i in range(5)]+[-y*pw(x,i)%P for i in range(1,4)],y));E.append(([i*pw(x,i-1)%P for i in range(5)]+[-(d*pw(x,i)+y*i*pw(x,i-1))%P for i in range(1,4)],d))
C=[]
for t in itertools.combinations(range(20),4):
    X=msolve([E[2*i+k][0] for i in t for k in(0,1)],[[E[2*i+k][1]] for i in t for k in(0,1)],P)
    if X:
        c=[v[0] for v in X];n=sum(all(sum(a*b for a,b in zip(E[2*i+k][0],c))%P==E[2*i+k][1] for k in(0,1)) for i in range(20))
        if n>=16:C=[c[:5],[1]+c[5:]];print(n);break
done(16,C)
