"""Cold Constellation: Twin Plates"""
from lib import *
r=raw();S=r["catalog.json"]["stars"];x=r["plate.json"]
ids=[s[0] for s in S];Z=np.array([s[1]+1j*s[2] for s in S]);ix={s:i for i,s in enumerate(ids)};C=[ix[c] for c in x["possible_fiducial_ids"]]
F=np.array([a+1j*b for a,b in x["fiducials"]]);Dt=np.array([a+1j*b for a,b in x["detected_stars"]]);lo,hi=x["scale_bounds"];tol=x["matching_tolerance"];R=[]
# farthest fiducial pair
i,j=max(itertools.combinations(range(5),2),key=lambda p:abs(F[p[0]]-F[p[1]]))
for ref in(0,1):
    W=Z.conj() if ref else Z
    for a in C:
        for b in C:
            if a==b:continue
            m=(F[j]-F[i])/(W[b]-W[a])
            if not lo*.99<=abs(m)<=hi*1.01:continue
            t=F[i]-m*W[a];d=np.abs(F[:,None]-(m*W[C]+t)[None]);n=d.argmin(1)
            if d.min(1).max()>12 or len(set(n))<5:continue
            fid=[C[q] for q in n];X=list(fid);Y=list(F);M=[]
            for _ in range(8):
                A=np.vstack([np.array(W[X]),np.ones(len(X))]).T;m,t=np.linalg.lstsq(A,np.array(Y),rcond=None)[0]
                e=np.abs(Dt[:,None]-(m*W+t)[None]);q=e.argmin(1);M=[(k,int(q[k])) for k in range(len(Dt)) if e[k].min()<=tol]
                X=fid+[s for _,s in M];Y=list(F)+[Dt[k] for k,_ in M]
            fe=np.abs(F-(m*W[fid]+t)).max();R.append((len(M),-fe,ref,abs(m),fid,sorted({s for _,s in M})))
R.sort(key=lambda z:z[:2],reverse=True)
for q in R[:4]:print(q[:4],len(q[5]),set(q[4])&set(q[5]))
q=R[0];assert len(q[5])==42;put(",".join(sorted(ids[s] for s in q[5]))+"|"+",".join(sorted(ids[s] for s in q[4])))
