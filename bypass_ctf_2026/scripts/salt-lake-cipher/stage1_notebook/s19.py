from sl import *
o=rec(19)['observations'];P=257;M=o['M'];L=o['eigenvalues'];n=6;R=[[0]*n for _ in range(n)]
for l in L:
    r=min(x for x in range(P) if x*x%P==l);A=[[int(i==j)*r for j in range(n)] for i in range(n)]
    for m in L:
        if m!=l:
            iv=pow(l-m,-1,P);A=mmul(A,[[(M[i][j]-m*(i==j))*iv%P for j in range(n)] for i in range(n)],P)
    R=[[(a+b)%P for a,b in zip(x,y)] for x,y in zip(R,A)]
print(mmul(R,R,P)==M);done(19,[v for r in R for v in r],R)
