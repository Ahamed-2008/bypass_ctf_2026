exec(open('sol.py').read().split("def cons")[0])
import itertools,collections
M_=json.load(open('x/machine.json'));lp=M_['letter_path'];Wi=M_['wiring'];Iv=M_['wiring_inverse'];par=M_['linkage']['parent'];N=len(s);dn=(d<0)*1
def rank(A,p):
    A=A.astype(np.int64)%p;r=0
    for c in range(A.shape[1]):
        k=np.nonzero(A[r:,c])[0]
        if len(k)==0: continue
        k=k[0]+r;A[[r,k]]=A[[k,r]];A[r]=A[r]*pow(int(A[r,c]),-1,p)%p
        q=A[:,c].copy();q[r]=0;A=(A-np.outer(q,A[r]))%p;r+=1
        if r==len(A):break
    return r
Z=(s[:,None]==np.arange(9))*1
def rel(n,X):
    X=np.hstack([X,o]);h=[(p,rank(X,p)+9-rank(np.hstack([X,Z]),p)) for p in (2,3,5,7,11,13)]
    print(n,X.shape[1],h if any(b for a,b in h) else '-')
oh=lambda a,n=26:(np.asarray(a)[:,None]==np.arange(n))*1
v=[P[:,0].copy()];cont=[]
for w in lp:
    c=(v[-1]+W[:,w])%26;cont.append(c);v.append((np.array(Wi[w])[c]-W[:,w])%26)
assert (v[-1]==P[:,1]).all()
base=np.hstack([W,dn,En,T])
for k in range(11): rel(f'v{k}',np.hstack([base,oh(v[k])]))
for k in range(10): rel(f'c{k}',np.hstack([base,oh(cont[k])]))
Q=np.array([[a[i]*a[j] for i in range(10) for j in range(i+1)] for a in W]);rel('quad',np.hstack([base,Q]))
rel('WxE',np.hstack([base,np.array([np.outer(a,b).ravel() for a,b in zip(W,En)])]));rel('Wxd',np.hstack([base,np.array([np.outer(a,b).ravel() for a,b in zip(W,dn)])]))
rel('ExD',np.hstack([base,np.array([np.outer(a,b).ravel() for a,b in zip(En,dn)])]))
gt=np.array([[a[i]>a[j] for i in range(10) for j in range(10) if i!=j] for a in W])*1;rel('gt',np.hstack([base,gt]))
E1=np.array([[int((w[i]+q[i])%26 in Es[i]) for i in range(10)] for w,q in zip(W,d)]);rel('E1',np.hstack([base,E1,W*E1,W*En,W*dn,E1*dn]))
def dist(w,dr,E): return next(k for k in range(0,27) if (w+k*dr)%26 in E)
di=np.array([[dist(w[i],q[i],Es[i]) for i in range(10)]+[dist(w[i],1,Es[i]) for i in range(10)]+[dist(w[i],-1,Es[i]) for i in range(10)] for w,q in zip(W,d)]);rel('dist',np.hstack([base,di]))
wi=np.array([[Wi[i][w[i]] for i in range(10)]+[Iv[i][w[i]] for i in range(10)] for w in W]);rel('wir',np.hstack([base,wi]))
gap=np.array([[(w[i]-w[par[i]])%26 for i in range(1,10)]+[abs(w[i]-w[par[i]]) for i in range(1,10)] for w in W]);rel('gap',np.hstack([base,gap]))
cn=np.zeros((N,10),int);pe=np.zeros(N,int);pl=np.zeros(N,int)
for i in range(1,N):
    if D[i][0]==D[i-1][0]:
        mv=W[i]!=W[i-1];cn[i]=cn[i-1]+mv;pl[i]=mv.sum();pe[i]=s[i-1]
rel('cnt',np.hstack([base,cn,pl[:,None],oh(pe,10),oh(pl,11)]))
rel('T1h',np.hstack([base,oh(T[:,0],58)]))
# constant letters through the maze
for path,nm in ((lp,'lp'),(range(10),'id'),(lp[::-1],'rev')):
  for x0 in range(26):
    x=np.full(N,x0)
    for w in path:
        x=(np.array(Wi[w])[(x+W[:,w])%26]-W[:,w])%26
    tb=np.zeros((26,10),int);np.add.at(tb,(x,s),1)
    if tb.max(1).sum()>100: print('maze',nm,x0,tb.max(1).sum())
# t=0 view
for r in D:
    if r[1]==0: print(r[0],r[2],r[4],r[5],r[6],sum(r[2]))