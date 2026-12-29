from sl import *
o=rec(7)['observations'];p,g=o['p'],o['g'];m=31700;T={};v=1
for i in range(m):T.setdefault(v,i);v=v*g%p
f=pow(v,-1,p);R=[]
for y in o['witnesses']:
    for k in range(m+1):
        if y in T:R.append(k*m+T[y]);break
        y=y*f%p
print(R);done(7,R)
