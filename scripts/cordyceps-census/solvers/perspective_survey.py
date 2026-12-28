"""Perspective Survey"""
from lib import *
from fractions import Fraction as Fr
x=raw()["observations.json"]
# exact homography mod a large prime (h22=101) by RANSAC
from fractions import Fraction as Fr
p=2147483629
f=lambda s:(lambda q:q.numerator*pow(q.denominator,-1,p)%p)(Fr(s))
def det(M,b):
    n=len(M);A=[[v%p for v in r]+[c%p] for r,c in zip(M,b)]
    for i in range(n):
        k=next((k for k in range(i,n) if A[k][i]),None)
        if k is None:return None
        A[i],A[k]=A[k],A[i];v=pow(A[i][i],-1,p);A[i]=[z*v%p for z in A[i]]
        for k in range(n):
            if k!=i and A[k][i]:A[k]=[(a-A[k][i]*b_)%p for a,b_ in zip(A[k],A[i])]
    return [r[n] for r in A]
C=[(a,b,f(u),f(v)) for a,b,u,v in x["control"]];rg=random.Random(1);d=lambda h,a,b:(h[6]*a+h[7]*b+101)%p
fit=lambda h,a,b,u,v:(h[0]*a+h[1]*b+h[2]-u*d(h,a,b))%p==0 and (h[3]*a+h[4]*b+h[5]-v*d(h,a,b))%p==0
for t in range(5000):
    M=[];y=[]
    for a,b,u,v in rg.sample(C,4):M+=[[a,b,1,0,0,0,-u*a,-u*b],[0,0,0,a,b,1,-v*a,-v*b]];y+=[101*u,101*v]
    h=det(M,y)
    if h and sum(fit(h,*c) for c in C)>=len(C)-5:break
print(t,[z if z<p//2 else z-p for z in h]);u,v=map(f,x["photograph"])
for a in range(1,12):
    for b in range(1,12):
        if fit(h,a,b,u,v):put(f"{a},{b}",x["answer_sha256"])
