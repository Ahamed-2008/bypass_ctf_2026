from sl import *
o=rec(13)['observations'];P=257;A=[];B=[]
for M,d in o['probes']:
    e=mdet(M,P);I=minv(M,P);A.append([e*I[j][i]%P for i in range(4) for j in range(4)]);B.append([(d-e)%P])
X=[v[0] for v in msolve(A,B,P)];done(13,X)
