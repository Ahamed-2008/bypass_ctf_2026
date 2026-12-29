from sl import *
o=rec(40)['observations'];P=o['p'];A,B,C=o['A'],o['B'],o['C'];n=5;M=[];R=[]
for i in range(n):
    for j in range(n):
        r=[0]*n*n
        for k in range(n):r[k*n+j]+=A[i][k];r[i*n+k]+=B[k][j]
        M.append([v%P for v in r]);R.append([C[i][j]])
X=[v[0] for v in msolve(M,R,P)];done(40,[X[i:i+n] for i in range(0,n*n,n)],X)
