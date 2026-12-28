"""Meridian Ash: Broken Datum"""
from lib import *
r=raw();c=r["control-points.json"];v=r["surveys.json"];X={};bt=[]
for f in sorted({t["frame"] for t in c["ties"]}):
    L=[t for t in c["ties"] if t["frame"]==f];A=np.array([t["local"] for t in L]);G=np.array([t["global"] for t in L]);H=[]
    for s in c["scales"]:
        for ax in((0,1),(1,0)):
            for sg in itertools.product((1,-1),repeat=2):
                T=G-s*A[:,ax]*np.array(sg);q=Counter(map(tuple,T.tolist())).most_common(1)[0];H.append((q[1],s,ax,sg,q[0],[L[i]["id"] for i in range(len(L)) if tuple(T[i].tolist())!=q[0]]))
    H.sort(reverse=True);print(f,len(L),[h[:5] for h in H[:2]]);X[f]=H[0];bt+=H[0][5]
S=[]
for s in v["stations"]:
    _,k,ax,sg,t,_=X[s["frame"]];l=s["local"];S.append((s["id"],k*l[ax[0]]*sg[0]+t[0],k*l[ax[1]]*sg[1]+t[1],s["square_range"]))
C=set()
for a,b,d in itertools.combinations(S,3):
    e=[2*(b[1]-a[1]),2*(b[2]-a[2]),b[1]**2+b[2]**2-a[1]**2-a[2]**2-b[3]+a[3]];f=[2*(d[1]-a[1]),2*(d[2]-a[2]),d[1]**2+d[2]**2-a[1]**2-a[2]**2-d[3]+a[3]]
    D=e[0]*f[1]-e[1]*f[0]
    if D and (e[2]*f[1]-e[1]*f[2])%D==0 and (e[0]*f[2]-e[2]*f[0])%D==0:
        p=((e[2]*f[1]-e[1]*f[2])//D,(e[0]*f[2]-e[2]*f[0])//D)
        if max(map(abs,p))<=10**5:C.add(p)
R=sorted(((sum((p[0]-s[1])**2+(p[1]-s[2])**2==s[3] for s in S),p) for p in C),reverse=True);print(R[:4])
R=[q for q in R if q[0]==19 and max(map(abs,q[1]))<=v["limit"]];assert len(R)==1;p=R[0][1]
put(f"{p[0]},{p[1]}|"+",".join(sorted(bt))+"|"+",".join(sorted(s[0] for s in S if (p[0]-s[1])**2+(p[1]-s[2])**2!=s[3])))
