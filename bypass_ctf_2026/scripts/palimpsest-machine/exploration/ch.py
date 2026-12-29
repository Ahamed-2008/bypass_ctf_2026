exec(open('an3.py').read().split("if __name__=='__main__'")[0])
aft=(W+dd)%26
# exact dir state by simulation where unambiguous: replay per message
dirs=[None]*len(R)
for i,r in enumerate(R):
    if r[1]==0: cur=[1]*10;ok=True
    dirs[i]=cur[:] 
    os=[tuple(order(i,w)[0]) for w in D[i]]
    # use consistency with observed sign on next moves
    o=os[0]
    for j in range(10):
        if dd[i,j] and dd[i,j]!=cur[j]: cur[j]=dd[i,j]
    for a,b in zip(o,o[1:]):
        if aft[i,a]>aft[i,b]: cur[b]=-cur[b]
X=[];Y=[];ND=[];IDX=[];VC=[];
vis=collections.defaultdict(int)
for i,w in enumerate(D):
    if R[i][1]==0: vis=collections.defaultdict(int)
    if len(w)!=1: continue
    o,e=order(i,w[0]);ch=dict(w[0][1]);cur=W[i].copy();cd=list(dirs[i])
    for k,n in enumerate(o):
        cur[n]=aft[i,n]
        if k and cur[o[k-1]]>cur[n]: cd[n]=-dirs[i][n]
        if n in ch:
            X.append(cur.copy());Y.append(kids[n].index(ch[n]));ND.append(n);IDX.append(i);VC.append((cd[n],cd[kids[n][0]],cd[kids[n][1]],k,-1 if k==0 else o[k-1],w[0][0]))
X=np.array(X);Y=np.array(Y);ND=np.array(ND);VC=np.array(VC);print(len(Y),Y.mean())
l=np.array([kids[n][0] for n in ND]);rr=np.array([kids[n][1] for n in ND]);I=np.arange(len(Y))
f={'wn':X[I,ND],'wl':X[I,l],'wr':X[I,rr],'S':X.sum(1),'dn':VC[:,0],'dl':VC[:,1],'dr':VC[:,2],'k':VC[:,3],'n':ND,'t':np.array([R[i][1] for i in IDX]),'src':VC[:,5],
 'El':np.array([int(x[a] in Es[a]) for x,a in zip(X,l)]),'Er':np.array([int(x[a] in Es[a]) for x,a in zip(X,rr)]),'P':np.array([P[i] for i in IDX]),'one':0*I}
o=[];nm=list(f)
from itertools import combinations
for r in (1,2,3):
  for c in combinations(nm,r):
    for co in itertools.product((1,-1,2),repeat=r):
      v=sum(a*f[x] for a,x in zip(co,c))
      for m in (2,3,4):
        for k in range(m):
          s=((v%m==k)==Y).mean();o.append((max(s,1-s),c,co,m,k))
      s=((v>0)==Y).mean();o.append((max(s,1-s),c,co,'>0'));s=((v>=0)==Y).mean();o.append((max(s,1-s),c,co,'>=0'))
      s=((v%26<13)==Y).mean();o.append((max(s,1-s),c,co,'h'))
o.sort(key=lambda q:-q[0]);print(*o[:15],sep='\n')