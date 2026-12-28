exec(open('rel.py').read().split("for k in range(11): rel")[0])
def dist(w,dr,E): return next(k for k in range(0,27) if (w+k*dr)%26 in E)
F={'P':P[:,0],'K':P[:,1],'T':T[:,0],'S':W.sum(1),'nE':En.sum(1),'nd':dn.sum(1),'mE':En@(1<<np.arange(10)),'md':dn@(1<<np.arange(10)),'Sd':(W*d).sum(1),'SE':(W*En).sum(1),'SnE':(W*(1-En)).sum(1),'max':W.max(1),'min':W.min(1),'amax':W.argmax(1),'amin':W.argmin(1),'med':np.sort(W,1)[:,4],'med2':np.sort(W,1)[:,5],
'xor':np.bitwise_xor.reduce(W,1)}
for i in range(10): F[f'w{i}']=W[:,i];F[f'v{i}']=v[i];F[f'c{i}']=cont[i]
sib=[(1,2),(3,4),(5,6),(7,8)]
prev=np.full(N,-1);pend=np.full(N,-1);psz=np.full(N,-1);pp=np.full(N,-1);pk=np.full(N,-1)
from srcf import step
for i in range(1,N):
    if D[i][0]==D[i-1][0] and D[i][1]==D[i-1][1]+1:
        vis=step(D[i-1][2],D[i-1][3],int(s[i-1]))[2];prev[i]=s[i-1];pend[i]=vis[-1];psz[i]=len(vis);pp[i]=P[i-1,0];pk[i]=P[i-1,1]
F.update(prev=prev,pend=pend,psz=psz,pp=pp,pk=pk)
off=(D[0][1])
res=[]
from math import sqrt
q=(np.bincount(s)/N);pe=(q**2).sum();iu=np.triu_indices(N,1);same=(s[:,None]==s[None])[iu]
def test(n,a):
    e=(a[:,None]==a[None])[iu];k=e.sum()
    if k>=8:res.append(((same[e].sum()-k*pe)/sqrt(k*pe*(1-pe)),int(same[e].sum()),int(k),n))
nm=list(F)
for a in nm:
    test(a,F[a])
    for m in (2,3,4,5,6,7,8,9,10,11,13): test((a,'%',m),F[a]%m)
for a in nm:
    for b in nm:
        if a<b:
            test((a,b),F[a]*1000003+F[b])
            for m in (10,26):
                test((a,'+',b,m),(F[a]+F[b])%m);test((a,'-',b,m),(F[a]-F[b])%m)
                for x in(2,3): test((a,'+',x,b,m),(F[a]+x*F[b])%m)
res.sort(key=lambda r:-r[0]);print(N,pe,len(res));print(*res[:30],sep='\n')