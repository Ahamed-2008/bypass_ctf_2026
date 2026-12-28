from lib import *
r=raw(49,1);c=r["calibration.json"];A=r["instrument-a.json"];Bi=r["instrument-b.json"]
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
            save(49,1,"|".join([",".join(map(str,s)),",".join(map(str,pm)),f"{g},{b}",",".join(sorted(ra+rej))]))
r=raw(49,2);G=defaultdict(list);p=257
for k,b in r.items():
    if k.endswith(".bin"):G[b[:10]].append((k[7:-4],b[10],[int.from_bytes(b[i:i+2],"big") for i in range(11,51,2)]))
out={};bad=[]
for g,L in G.items():
    n=len(L);V=np.array([[pow(s[1],i,p) for i in range(8)] for s in L]);Y=np.array([s[2] for s in L]);hit=0
    for B in itertools.combinations(range(n),2):
        k=[i for i in range(n) if i not in B];ks=k[:8]
        co=[];ok=1
        for c in range(20):
            s=solve_mod(V[ks],Y[ks,c],p)
            if s is None or not (V[k]@s%p==Y[k,c]).all():ok=0;break
            co.append(s)
        if ok:
            m=np.array(co).T.reshape(-1);hit+=1;m=bytes(int(z) for z in m);l=m[1];assert int.from_bytes(m[2+l:6+l],"big")==zlib.crc32(m[:2+l]);out[m[0]]=m[2:2+l].decode();bad+=[L[i][0] for i in B]
    print(g,n,hit)
print(sorted(out));save(49,2,"".join(out[i] for i in sorted(out))+"|"+",".join(sorted(bad)));nxt(50)
