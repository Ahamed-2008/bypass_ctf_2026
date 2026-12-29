exec(open('rel.py').read().split("for k in range(11): rel")[0])
def relz(n,X,y):
    Z=(y[:,None]==np.arange(9))*1;X=np.hstack([X,o]);h=[(p,rank(X,p)+9-rank(np.hstack([X,Z]),p)) for p in (2,3,5,7,11,13)]
    if any(b for a,b in h): print('REL',n,h)
def dist(w,dr,E): return next(k for k in range(0,27) if (w+k*dr)%26 in E)
di=np.array([[dist(w[i],q[i],Es[i]) for i in range(10)] for w,q in zip(W,d)])
big=np.hstack([base,W*En,W*dn])
for nm,K in (('w',W),('dist',di),('E',En*100+W),('d',dn*100+W),('dE',dn*100+En),('Eonly',En),('donly',dn),('wd',W*d),('aft',(W+d)%26),('par',W%2),('m10',W%10),('m5',W%5),('m3',W%3)):
    for rv in (1,-1):
      for tie in (1,-1):
        rk=np.array([np.argsort(np.argsort(k*rv*100+tie*np.arange(10)))[ss] for k,ss in zip(K,s)])
        relz((nm,rv,tie),big,rk)
print('ranks done')
# t=0 structured search with exact index
t0=T[:,0]==0;W0=W[t0];s0=s[t0];E0=En[t0];P0=P[t0];n0=len(s0);print(n0)
G={'w':W0,'w+1':W0+1,'w2':W0**2,'wE':W0*E0,'w(1-E)':W0*(1-E0),'E':E0,'wir':np.array([[Wi[i][w[i]] for i in range(10)] for w in W0]),'inv':np.array([[Iv[i][w[i]] for i in range(10)] for w in W0]),
 'w3':W0**3}
fam={('lin',a,b):[a*i+b for i in range(10)] for a in range(0,27) for b in range(0,27)}
for b in range(2,300): fam['pow',b]=[b**i for i in range(10)];fam['rpow',b]=[b**(9-i) for i in range(10)]
pr=[2,3,5,7,11,13,17,19,23,29,31];fam['pr']=pr[:10];fam['pr1']=pr[1:];fam['sq']=[i*i for i in range(10)];fam['sq1']=[(i+1)**2 for i in range(10)]
ords={'id':list(range(10)),'lp':lp};best=[]
Ms=list(range(10,1001))+[1009,65521,65537,10007,99991,1000003,1000000007,2**31-1,2**61-1]
Mo=np.array(Ms,dtype=object);Mi=np.array(Ms[:-1])
for gn,g in G.items():
  for on,od in ords.items():
    gg=g[:,od].astype(object)
    for f,c in fam.items():
      v=gg@np.array(c,dtype=object)
      if max(v)<2**62:
        v=v.astype(np.int64);R_=(v[:,None]%Mi[None])
      else: R_=np.array([[int(x)%int(m) for m in Mi] for x in v]) if f[0]!='rpow' or f[1]<60 else None
      if R_ is None: continue
      for ln,lab in (('id',s0),('lp',np.argsort(lp)[s0])):
        # constant offset allowed after mod
        df=(R_-lab[:,None])%10
        for k in range(10):
            sc=(df==k).sum(0);j=sc.argmax();best.append((sc[j],gn,on,f,Ms[j],ln,k))
best.sort(key=lambda z:-z[0]);print(*best[:8],sep='\n')