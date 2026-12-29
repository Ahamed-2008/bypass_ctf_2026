from sl import *
o=rec(4)['observations'];P=o['p'];C=[]
for t in itertools.combinations(o['rows'],10):
    A=[];B=[]
    for x,y,d in t:
        A.append([pow(x,i,P) for i in range(12)]);B.append([y]);A.append([i*pow(x,i-1,P)%P if i else 0 for i in range(12)]);B.append([d])
    X=msolve(A,B,P)
    if X:C.append([v[0] for v in X])
print(len(C));done(4,*C)
