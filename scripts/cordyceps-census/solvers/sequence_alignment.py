"""Sequence Alignment"""
from lib import *
x=load()["alignment.json"];a,b,S,D,I=(x[k] for k in("first","second","substitution","deletion","insertion"));n,m=len(a),len(b)
C=[[0]*(m+1) for _ in range(n+1)]
def opt(i,j):
    if i<n:yield D[a[i]]+C[i+1][j],"D",i+1,j
    if j<m:yield I[b[j]]+C[i][j+1],"I",i,j+1
    if i<n and j<m:yield S[a[i]][b[j]]+C[i+1][j+1],"M",i+1,j+1
for i in range(n,-1,-1):
    for j in range(m,-1,-1):
        if (i,j)!=(n,m):C[i][j]=min(opt(i,j))[0]
i=j=0;s=""
while (i,j)!=(n,m):_,c,i,j=min(opt(i,j));s+=c
print(C[0][0],s);save(f"{C[0][0]}|{s}")
