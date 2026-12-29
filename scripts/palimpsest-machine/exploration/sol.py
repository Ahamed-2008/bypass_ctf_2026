import json,numpy as np
Es=[set(e) for e in json.load(open('x/machine.json'))['engage']]
D=[r for r in json.load(open('D.json')) if len(r[4])==1 and r[7]>.99]
W=np.array([r[2] for r in D]);d=np.array([r[3] for r in D]);T=np.array([[r[1]] for r in D]);s=np.array([r[4][0] for r in D])
En=np.array([[int(w[i] in Es[i]) for i in range(10)] for w in W]);o=np.ones_like(T);P=np.array([[ord(r[5])-65,ord(r[6])-65] for r in D])
def cons(X,y,p):
    M=np.hstack([X,y[:,None]])%p;r=0;n=X.shape[1];piv=[]
    for c in range(n):
        k=[i for i in range(r,len(M)) if M[i,c]]
        if not k: continue
        M[[r,k[0]]]=M[[k[0],r]];M[r]=M[r]*pow(int(M[r,c]),-1,p)%p
        for i in range(len(M)):
            if i!=r: M[i]=(M[i]-M[i,c]*M[r])%p
        piv.append(c);r+=1
    return (not M[r:,-1].any()),r,{c:int(M[i,-1]) for i,c in enumerate(piv)}
for nm,X in {'W':W,'W+d':np.hstack([W,d<0]),'W+E':np.hstack([W,En]),'W+E+d+t+P':np.hstack([W,En,d<0,T,P]),'all':np.hstack([W,En,d<0,T,P,W*En,W*(d<0)])}.items():
    X=np.hstack([X.astype(int),o])
    for p in (2,5):
        c=cons(X,s,p);print(nm,p,c[0],c[1],c[2] if c[0] else '')
S=W.sum(1)
for k in range(30): print(D[k][0],D[k][1],S[k],s[k],W[k],d[k])