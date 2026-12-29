exec(open('sol.py').read().split("def cons")[0])
import collections,itertools
N=len(s)
for wd in (0,1):
    G=collections.defaultdict(set)
    k=lambda i,j:(j,W[i][j])+((d[i][j],) if wd else ())
    for i in range(N):
        for j in range(10):
            if j!=s[i]: G[k(i,s[i])].add(k(i,j))
    G={a:set(b) for a,b in G.items()};n0=len(G);H={a:b&set(G) for a,b in G.items()}
    while True:
        z=[a for a in H if not H[a]]
        if not z: break
        for a in z: del H[a]
        for a in H: H[a]-=set(z)
    print('dir',wd,n0,'cyclic core',len(H))
# rank features of the source wheel
par=[-1,0,0,1,1,2,2,3,3,4]
def dist(j,w,dr,E):
    for k in range(1,27):
        if (w+k*dr)%26 in E: return k
keys={}
keys['w']=W;keys['E']=En;keys['d']=d
keys['dist']=np.array([[dist(j,W[i][j],d[i][j],Es[j]) for j in range(10)] for i in range(N)])
keys['dist+']=np.array([[dist(j,W[i][j],1,Es[j]) for j in range(10)] for i in range(N)])
keys['dist-']=np.array([[dist(j,W[i][j],-1,Es[j]) for j in range(10)] for i in range(N)])
keys['wpar']=np.array([[(W[i][j]-W[i][par[j]])%26 if j else 0 for j in range(10)] for i in range(N)])
since=np.zeros((N,10),int);cnt=np.zeros((N,10),int)
for i in range(1,N):
    if D[i][0]==D[i-1][0]:
        mv=W[i]!=W[i-1];since[i]=np.where(mv,0,since[i-1]+1);cnt[i]=cnt[i-1]+mv
keys['since']=since;keys['cnt']=cnt
for n,K_ in keys.items():
    r=(K_<K_[np.arange(N),s][:,None]).sum(1);eq=(K_==K_[np.arange(N),s][:,None]).sum(1)
    print(n,'rank hist',np.bincount(r,minlength=10),'mean val src %.2f all %.2f'%(K_[np.arange(N),s].mean(),K_.mean()))