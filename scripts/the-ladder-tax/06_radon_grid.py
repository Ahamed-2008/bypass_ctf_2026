# Repair the views, identify slopes, read the filter-byte anchors, solve the 43x43 grid.
import itertools
exec(open('04_walsh_shards.py').read().split('R=[(x')[0])
from collections import defaultdict
bc=base[128:392,64:136]
g=defaultdict(list)
for k,x in F[9:]:
    m=((x.astype(int)-bc)[3::6,3::6,0]>0).astype(int);w=m@(1<<np.arange(11,-1,-1))
    a,b=w[0]>>6,w[0]&63;v=np.zeros(43,int);v[(a*np.arange(43)+b)%43]=w[1:];g[k].append(v)
p=43;V={};amb={}
for k in sorted(g):
    v=[];am=[]
    for i in range(43):
        c=Counter(int(z[i]) for z in g[k]).most_common()
        if c[0][1]>=2:v.append(c[0][0])
        else:v.append(None);am.append((i,[z for z,_ in c]))
    V[k]=v;amb[k]=am
print({k:len(a) for k,a in amb.items()})
tot=sum(V[1]);print('totals',[sum(V[k]) for k in(1,2,3,4,5,6,7,44)])
mom=lambda v,m:sum(pow(i,m,p)*int(z) for i,z in enumerate(v))%p
def solve(A,b,q):
    A=[list(r)+[y] for r,y in zip(A,b)];n=len(A)
    for i in range(n):
        j=next(j for j in range(i,n) if A[j][i]%q);A[i],A[j]=A[j],A[i];t=pow(A[i][i],-1,q);A[i]=[z*t%q for z in A[i]]
        for j in range(n):
            if j!=i:A[j]=[(z-A[j][i]*w)%q for z,w in zip(A[j],A[i])]
    return [r[-1] for r in A]
co={}
for m in range(1,8):
    lead=mom(V[44],m);n=m  # unknown coeffs 0..m-1
    pts=range(n);co[m]=solve([[pow(s,e,p) for e in range(n)] for s in pts],[(mom(V[s+1],m)-lead*pow(s,m,p))%p for s in pts],p)+[lead]
    assert all(sum(c*pow(s,e,p) for e,c in enumerate(co[m]))%p==mom(V[s+1],m) for s in range(7)),m
print(co)
views={s:V[s+1] for s in range(7)};cand={}
for k in V:
    if k in(1,2,3,4,5,6,7,44):continue
    r=[]
    for ch_ in itertools.product(*[a[1] for a in amb[k]]):
        v=list(V[k])
        for (i,_),z in zip(amb[k],ch_):v[i]=z
        if sum(v)!=tot:continue
        for s in range(7,43):
            if all(sum(c*pow(s,e,p) for e,c in enumerate(co[m]))%p==mom(v,m) for m in co):r.append((s,v))
    cand[k]=r
print({k:[s for s,_ in r] for k,r in cand.items()})
for r in cand.values():
    assert len(r)==1; views[r[0][0]]=r[0][1]
print('missing',set(range(43))-set(views),len(views))
dg=b''.join(zlib.decompress(z)[::f[1]*3+1] for f,z in [fr[0]]+sorted(fr[1:9],key=lambda q:q[0][5]))
b5=lambda x:int(''.join(map(str,x)),5)
n=b5(dg[:4]);print('anchors',n,len(dg));an={}
for i in range(n):
    q=b5(dg[4+8*i:12+8*i]);an[q>>6]=q&63
print(len(an),max(an))
Q=2147483629
Q=1000003
rows=[]
for s,v in views.items():
    for t in range(43):
        r=np.zeros(1850,np.int64);
        for y in range(43):r[y*43+(t-s*y)%43]=1
        r[-1]=v[t];rows.append(r)
for y in range(43):
    r=np.zeros(1850,np.int64);r[y*43:y*43+43]=1;r[-1]=V[44][y];rows.append(r)
for q,z in an.items():
    r=np.zeros(1850,np.int64);r[q]=1;r[-1]=z;rows.append(r)
A=np.array(rows);rk=0;piv=[]
for c in range(1850):
    j=np.nonzero(A[rk:,c])[0]
    if not len(j):continue
    j=j[0]+rk;A[[rk,j]]=A[[j,rk]];A[rk]=A[rk]*pow(int(A[rk,c]),-1,Q)%Q
    nz=np.nonzero(A[:,c])[0];nz=nz[nz!=rk];A[nz]=(A[nz]-A[nz,c][:,None]*A[rk])%Q
    piv.append(c);rk+=1
    if rk==len(A):break
print('rank',rk,'inconsistent',1849 in piv)
M=A[:1849,-1].reshape(43,43);print(M.min(),M.max(),M.sum()==tot)
for s,v in views.items():
    assert all(sum(M[y,(t-s*y)%43] for y in range(43))==v[t] for t in range(43))
np.savetxt(S+'M.txt',M,fmt='%d')
