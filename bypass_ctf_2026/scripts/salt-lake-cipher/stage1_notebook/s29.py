from sl import *
o=rec(29)['observations'];P=257;A,B=o['A'],o['B'];n=len(A);C=[]
for c in itertools.product(*[[k for k in range(n) if A[k][k]==B[i][i]] for i in range(n)]):
    if len(set(c))<n:continue
    w=[A[c[0]][c[j]]*pow(B[0][j],-1,P)%P for j in range(n)]
    if all(B[i][j]*w[j]%P==w[i]*A[c[i]][c[j]]%P for i in range(n) for j in range(n)):C.append([list(c),w])
done(29,*C)
