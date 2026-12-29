exec(open('sol.py').read().split("for nm,X in")[0])
def oh(a,n=26): return (a[:,None]==np.arange(n))*1
N=len(s);WO=np.hstack([oh(W[:,i]) for i in range(10)]);dn=(d<0)*1
Q=np.array([[w[i]*w[j] for i in range(10) for j in range(i+1)] for w in W])
wd=W*dn;ps=np.concatenate([[0],s[:-1]]);
F={'additive W':WO,'add W+d+t':np.hstack([WO,dn,T]),'quad':np.hstack([Q,W]),'quad+d':np.hstack([Q,W,dn,wd,T]),'W+P1h':np.hstack([W,oh(P[:,0]),dn,En,T]),'W+K1h':np.hstack([W,oh(P[:,1]),dn,En,T]),
'W+En+dd':np.hstack([W,En,dn,np.array([[a[i]*a[j] for i in range(10) for j in range(i)] for a in dn])]),
'EE':np.hstack([W,En,dn,np.array([[a[i]*a[j] for i in range(10) for j in range(i)] for a in En])]),
'P1hK1h':np.hstack([W,oh(P[:,0]),oh(P[:,1]),dn,En,wd,W*En,T]),
'prev1h':np.hstack([W,oh(ps,10),dn,En,wd,W*En,T]),'S1h':np.hstack([oh(W.sum(1)%26),W,dn,En]),'T1h':np.hstack([W,oh(T[:,0],58),dn,En])}
print(N)
for n,X in F.items():
    X=np.hstack([X,o])
    print(n,X.shape[1],[cons(X,s,p)[:2] for p in (2,5)])
import collections
for nm,v in (('P',P[:,0]),('K',P[:,1]),('T',T[:,0]),('S26',W.sum(1)%26),('prev',ps)):
    tb=collections.defaultdict(collections.Counter)
    for a,b in zip(v,s): tb[int(a)][int(b)]+=1
    print(nm,sum(max(c.values()) for c in tb.values()))