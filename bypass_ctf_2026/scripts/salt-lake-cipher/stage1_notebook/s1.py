from sl import *
o=rec(1)['observations'];P=o['p']
def null(rows,n):
    M=[r[:] for r in rows];r=0;pv=[]
    for c in range(n):
        q=next((i for i in range(r,len(M)) if M[i][c]%P),None)
        if q is None:continue
        M[r],M[q]=M[q],M[r];iv=pow(M[r][c],-1,P);M[r]=[v*iv%P for v in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][c]:f=M[i][c];M[i]=[(a-f*b)%P for a,b in zip(M[i],M[r])]
        pv.append(c);r+=1
        if r==len(M):break
    fr=[c for c in range(n) if c not in pv];B=[]
    for f in fr:
        v=[0]*n;v[f]=1
        for i,c in enumerate(pv):v[c]=-M[i][f]%P
        B.append(v)
    return B
def eqs(A,B): # B S - S A=0
    R=[]
    for i in range(3):
        for j in range(3):
            r=[0]*9
            for k in range(3):r[k*3+j]=(r[k*3+j]+B[i][k])%P;r[i*3+k]=(r[i*3+k]-A[k][j])%P
            R.append(r)
    return R
C=[]
for t in itertools.combinations(o['pairs'],5):
    for v in null(sum((eqs(*x) for x in t),[]),9):
        if v[0]:iv=pow(v[0],-1,P);C.append([a*iv%P for a in v])
done(1,*C)
