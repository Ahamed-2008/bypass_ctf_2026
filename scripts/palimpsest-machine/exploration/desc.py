exec(open('lin2.py').read().split('# per-prime')[0])
kids=[[1,2],[3,4],[5,6],[7,8],[9],[],[],[],[],[]]
par=[-1,0,0,1,1,2,2,3,3,4]
def dec(node,leaf):
    p=[leaf]
    while par[p[-1]]>=0:p.append(par[p[-1]])
    p=p[::-1]
    if node not in p: return None
    k=p.index(node); return 0 if k==len(p)-1 else 1+kids[node].index(p[k+1])
T=np.array([t for r in recs for t in range(len(r['plaintext']))])
for nd in range(5):
    print(nd,[(i,set(dec(nd,x) for x in s)) for i,s in enumerate(src)])
F={'w':W,'e':En,'w2':W%2}
for nd in range(4):
  D=[(i,{dec(nd,x) for x in s}) for i,s in enumerate(src)]
  D=[(i,s) for i,s in D if None not in s]
  idx=[i for i,_ in D]
  for p in (2,3,4,5):
    # up to 4 nonzero coefs over [w | e | t]
    X=np.hstack([W,En,T[:,None]])[idx]%p
    for k in (0,1,2,3):
      for c in itertools.combinations(range(21),k):
        for co in itertools.product(range(1,p),repeat=k):
          if k and co[0]!=1 and p in(2,3,5): continue
          v=X[:,c]@np.array(co,dtype=int)%p if k else np.zeros(len(idx),int)
          d={};ok=1
          for a,(i,s) in zip(v,D):
              d[a]=d.get(a,s)&s
              if not d[a]: ok=0;break
          if ok: print('node',nd,'p',p,c,co,d,len(D))