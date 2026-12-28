from lib import *
x=load(32,1)["observations.json"];p=251;best=(0,)
for a in range(p):
    for per in range(5,11):
        C=[Counter() for _ in range(per)];c0=Counter()
        for m,c in x["probes"]:
            c0[(c[0]-m[0])%p]+=1
            for i in range(1,len(m)):C[i%per][(c[i]-m[i]-a*c[i-1])%p]+=1
        t=[q.most_common(1)[0] for q in C];s=sum(q[1] for q in t)
        if s>best[0]:best=(s,a,per,[q[0] for q in t],c0.most_common(1)[0][0])
print(best);_,a,per,k,c0=best;T=x["target"]
o="".join(chr((T[i]-(c0 if i==0 else k[i%per]+a*T[i-1]))%p) for i in range(len(T)));print(o)
if chk(o,x["answer_sha256"]):save(32,1,o)
r=raw(32,2);c=r["calibration.json"];A=r["instrument-a.json"];Bi=r["instrument-b.json"]
pm=[]
for j in range(8):
    q=Counter(i for f in c["feature_pairs"] for i in range(8) if f["canonical"][i]==f["sensor_b"][j]).most_common(2);print(q,end=" ");pm.append(q[0][0])
Q=c["quantum"];gc=[(sum((g*t["level"]+b)//Q*Q!=t["reading"] for t in c["gain_calibration"]),g,b) for g in c["gain_options"] for b in range(-65,66)];gc.sort();print(gc[:4])
P=65537;F=np.array([[1]+t["features"] for t in A["rows"]]);y=np.array([t["reading"] for t in A["rows"]]);rg=np.random.default_rng(3);M=set()
for t in range(60000):
    ix=rg.choice(len(F),9,replace=False)
    s=solve_mod(F[ix],y[ix],P)
    if s is None:continue
    s=np.where(s>P//2,s-P,s)
    if np.abs(s).max()>27:continue
    n=int((F@s==y).sum())
    if n>=15:M.add((n,tuple(map(int,s))))
    if len(M)>=2:break
print(M)
for n,s in M:
    for e,g,b in gc:
        if e!=c["gain_faults"]:continue
        rej=[]
        for t in Bi["rows"]:
            v=[0]*8
            for j in range(8):v[pm[j]]=t["features"][j]
            w=s[0]+sum(a*b for a,b in zip(s[1:],v))
            if (g*w+b)//Q*Q!=t["reading"]:rej.append(t["id"])
        ra=[t["id"] for t in A["rows"] if s[0]+sum(a*b for a,b in zip(s[1:],t["features"]))!=t["reading"]]
        print(n,g,b,len(ra),len(rej))
        if len(ra)==A["bad_count"] and len(rej)==Bi["bad_count"]:
            save(32,2,"|".join([",".join(map(str,s)),",".join(map(str,pm)),f"{g},{b}",",".join(sorted(ra+rej))]));nxt(33)
