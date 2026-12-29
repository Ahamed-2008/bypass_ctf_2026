from sl import *
o=rec(8)['observations'];P=o['p'];A,B,C=o['A'],o['B'],o['C'];M=[];R=[]
for i in range(4):
    for j in range(4):
        r=[0]*16
        for k in range(4):r[k*4+j]+=A[i][k];r[i*4+k]-=B[k][j]
        M.append([v%P for v in r]);R.append([C[i][j]])
X=[v[0] for v in msolve(M,R,P)]
done(8,X,[X[i:i+4] for i in range(0,16,4)])
