exec(open('sol.py').read().split("for nm,X in")[0])
import collections
lp=[9,4,7,1,3,6,8,0,2,5];ip=np.argsort(lp);N=len(s);dn=(d<0)*1
aug={'W':W,'W+d':np.hstack([W,dn]),'W+E':np.hstack([W,En]),'E+d':np.hstack([En,dn]),'all':np.hstack([W,En,dn,T,P,W*En,W*dn])}
ordr={'id':np.arange(10),'lp':ip,'dfs':np.argsort([0,1,3,7,8,4,9,2,5,6]),'post':np.argsort([7,8,3,9,4,1,5,6,2,0]),'in':np.argsort([7,3,8,1,9,4,0,5,2,6])}
for on,perm in ordr.items():
  for n,X in aug.items():
    print(on,n,[cons(np.hstack([X,o]),perm[s],p)[0] for p in (2,5)])
# relabel-free: any mod-2 linear function that is a function of the source (all splits of the ten wheels)
import itertools
for n,X in aug.items():
    X=np.hstack([X,o]);hits=[]
    # find lin combos of X equal to combination of source indicators, per prime
    for p in (2,3,5,7,11,13):
        Z=(s[:,None]==np.arange(10))*1
        M=np.hstack([X[:,:-1],Z])%p
        # nullspace dimension beyond trivial dependence
        def rank(A):
            A=A.copy()%p;r=0
            for c in range(A.shape[1]):
                k=np.nonzero(A[r:,c])[0]
                if len(k)==0: continue
                k=k[0]+r;A[[r,k]]=A[[k,r]];A[r]=A[r]*pow(int(A[r,c]),-1,p)%p
                q=A[:,c].copy();q[r]=0;A=(A-np.outer(q,A[r]))%p;r+=1
                if r==len(A):break
            return r
        hits.append((p,rank(X[:,:-1])+10-rank(M)))
    print('relation dims',n,hits)
tr=collections.defaultdict(collections.Counter)
for i in range(N-1):
    if D[i][0]==D[i+1][0] and D[i+1][1]==D[i][1]+1:
        df=[(j,(W[i+1][j]-W[i][j]+13)%26-13) for j in range(10) if W[i][j]!=W[i+1][j]]
        if len(df)==1: tr[df[0]][(int(s[i]),int(s[i+1]))]+=1
for k in sorted(tr):print(k,dict(tr[k]))