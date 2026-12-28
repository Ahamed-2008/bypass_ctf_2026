"""Ghost Instrument: Coupled Sensors"""
from lib import *
r=raw();c=r["calibration.json"];A=r["instrument-a.json"];Bi=r["instrument-b.json"]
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
            save("|".join([",".join(map(str,s)),",".join(map(str,pm)),f"{g},{b}",",".join(sorted(ra+rej))]))
