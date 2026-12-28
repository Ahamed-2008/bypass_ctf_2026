from sl import *
o=rec(9)['observations'];P=257
def null1(M):
    r=0;pv=[];M=[m[:] for m in M]
    for c in range(4):
        q=next((i for i in range(r,3) if M[i][c]%P),None)
        if q is None:continue
        M[r],M[q]=M[q],M[r];iv=pow(M[r][c],-1,P);M[r]=[v*iv%P for v in M[r]]
        for i in range(3):
            if i!=r:M[i]=[(a-M[i][c]*b)%P for a,b in zip(M[i],M[r])]
        pv.append(c);r+=1
        if r==3:break
    if r<3:return
    f=[c for c in range(4) if c not in pv][0];s=[0]*4;s[f]=1
    for i,c in enumerate(pv):s[c]=-M[i][f]%P
    return s
def row(x,y):
    X=(1,0) if x==257 else (x,1);Y=(1,0) if y==257 else (y,1)
    return [X[0]*Y[1]%P,X[1]*Y[1]%P,-X[0]*Y[0]%P,-X[1]*Y[0]%P]
def ap(s,x):
    X=(1,0) if x==257 else (x,1);n=(s[0]*X[0]+s[1]*X[1])%P;d=(s[2]*X[0]+s[3]*X[1])%P
    return n*pow(d,-1,P)%P if d else 257
mul=lambda a,b:[(a[0]*b[0]+a[1]*b[2])%P,(a[0]*b[1]+a[1]*b[3])%P,(a[2]*b[0]+a[3]*b[2])%P,(a[2]*b[1]+a[3]*b[3])%P]
C=[]
for t in itertools.combinations(o['probes'],3):
    s=null1([row(*x) for x in t])
    if s and (s[0]*s[3]-s[1]*s[2])%P and sum(ap(s,x)==y for x,y in o['probes'])==10:
        r=[1,0,0,1];n=o['steps'];b=s
        while n:
            if n&1:r=mul(r,b)
            b=mul(b,b);n>>=1
        v=[ap(r,x) for x in o['target']]
        if v not in C:C.append(v)
done(9,*C)
