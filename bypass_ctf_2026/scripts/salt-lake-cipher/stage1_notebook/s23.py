from sl import *
o=rec(23)['observations'];P=31;f=o['polynomial'];R=[]
for a in range(P):
    for b in range(P):
        if all((x*x+b*x+a)%P for x in range(P)) and not pdivmod(f,[a,b,1],P)[1]:R.append([a,b,1])
print(len(R));done(23,R)
