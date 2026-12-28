import random
def solve(A,p):
    n=len(A[0])-1;A=[[v%p for v in r] for r in A]
    for i in range(n):
        k=next((r for r in range(i,len(A)) if A[r][i]),None)
        if k is None:return None
        A[i],A[k]=A[k],A[i];q=pow(A[i][i],-1,p);A[i]=[v*q%p for v in A[i]]
        for r in range(len(A)):
            if r!=i and A[r][i]:f=A[r][i];A[r]=[(a-f*b)%p for a,b in zip(A[r],A[i])]
    if any(r[n] for r in A[n:]):return None
    return [A[i][n] for i in range(n)]
def ransac(X,Y,p,need,it=200000):
    n=len(X[0]);b=(0,None)
    for _ in range(it):
        s=random.sample(range(len(X)),n);h=solve([list(X[i])+[Y[i]] for i in s],p)
        if h is None:continue
        g=sum(sum(a*c for a,c in zip(h,x))%p==y%p for x,y in zip(X,Y))
        if g>b[0]:b=(g,h)
        if g>=need:break
    return b