# Solve the truncated modular samples with LLL + Babai and decrypt the flag.
import json,hashlib,hmac,random,time
from fractions import Fraction as Fr
S='work/'
J=json.load(open(S+'plain'));q=J['observed'];path=json.load(open(S+'path.json'));M=[list(map(int,l.split())) for l in open(S+'M.txt')]
p=2**61-1
js=lambda o:json.dumps(o,separators=(',',':')).encode()
forms={'rcl':lambda c:c,'rc':lambda c:c[:2],'val':lambda c:M[c[0]][c[1]],'idx':lambda c:c[0]*43+c[1]}
def solve(A,b):
    A=[list(r)+[y] for r,y in zip(A,b)];n=len(A)
    for i in range(n):
        j=next(j for j in range(i,n) if A[j][i]%p);A[i],A[j]=A[j],A[i];t=pow(A[i][i],-1,p);A[i]=[z*t%p for z in A[i]]
        for j in range(n):
            if j!=i:
                f=A[j][i];A[j]=[(z-f*w)%p for z,w in zip(A[j],A[i])]
    return A
def lll(B,delta=0.99):  # integral LLL (de Weger)
    n=len(B);dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    d=[1]+[0]*n;L=[[0]*n for _ in range(n)]
    for i in range(n):
        for j in range(i+1):
            u=dot(B[i],B[j])
            for k in range(j):u=(d[k+1]*u-L[i][k]*L[j][k])//d[k]
            if j<i:L[i][j]=u
            else:d[i+1]=u
    def red(k,l):
        if 2*abs(L[k][l])>d[l+1]:
            r=(2*L[k][l]+d[l+1])//(2*d[l+1])
            B[k]=[x-r*y for x,y in zip(B[k],B[l])]
            for i in range(l):L[k][i]-=r*L[l][i]
            L[k][l]-=r*d[l+1]
    k=1
    while k<n:
        red(k,k-1)
        if 100*(d[k+1]*d[k-1]+L[k][k-1]**2)<99*d[k]**2:
            B[k],B[k-1]=B[k-1],B[k]
            for j in range(k-1):L[k][j],L[k-1][j]=L[k-1][j],L[k][j]
            lam=L[k][k-1];b=(d[k-1]*d[k+1]+lam*lam)//d[k]
            for i in range(k+1,n):
                t=L[i][k];L[i][k]=(d[k+1]*L[i][k-1]-lam*t)//d[k];L[i][k-1]=(b*t+lam*L[i][k])//d[k+1]
            d[k]=b;k=max(1,k-1)
        else:
            for l in range(k-2,-1,-1):red(k,l)
            k+=1
    return B
def babai(B,t):
    n=len(B);G=[]
    for b in B:
        v=[Fr(x) for x in b]
        for g,nn in G:
            m=sum(x*y for x,y in zip(b,g))/nn;v=[x-m*y for x,y in zip(v,g)]
        v=[Fr(round(x*2**40),2**40) for x in v];G.append((v,sum(x*x for x in v)))
    w=[Fr(x) for x in t]
    for b,(g,nn) in zip(B[::-1],G[::-1]):
        c=round(sum(x*y for x,y in zip(w,g))/nn);w=[x-c*y for x,y in zip(w,b)]
    return [int(a-b) for a,b in zip(t,w)]
random.seed(1);t0=time.time()
for it in range(60):
    I=random.sample(range(36),20)
    for name,f in forms.items():
        T=[[1+int.from_bytes(hashlib.sha256(js([i,f(path[i]),j])).digest()[:8],'big')%(p-1) for j in range(6)] for i in range(1,37)]
        H=solve([[T[i][j] for i in I] for j in range(6)],[0]*6)
        B=[r[:20] for r in H]+[[p*(a==b) for b in range(20)] for a in range(6,20)]
        B=lll(B[6:]+B[:6])
        v=babai(B,[q[i]*2**37+2**36 for i in I])
        z=[r[-1] for r in solve([T[i] for i in I[:6]],[x%p for x in v[:6]])]
        good=sum((sum(a*b for a,b in zip(T[i],z))%p)>>37==q[i] for i in range(36))
        print(it,name,good,round(time.time()-t0,1),flush=True)
        if good>=30:
            k=hashlib.sha256(js(z)).digest();c=bytes.fromhex(J['sealed']['ciphertext'])
            st=b''.join(hmac.new(k,i.to_bytes(4,'big'),hashlib.sha256).digest() for i in range(len(c)//32+1))
            o=bytes(a^b for a,b in zip(c,st));print(z,o,hashlib.sha256(o).hexdigest()==J['sealed']['sha256']);raise SystemExit
