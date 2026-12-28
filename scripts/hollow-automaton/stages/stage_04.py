from lib import *
x=load(4,1);H=x["headers.json"];sh=lambda s:hashlib.sha256(s.encode()).hexdigest()
off={}
for m in("amber","obsidian"):off[m]=Counter(c["raw"]-c["trusted"] for c in H["clock_calibration"] if c["medium"]==m).most_common(1)[0];print(m,off[m])
fr={m:[(f["raw_time"]-off[m][0],f["fragment"]) for f in x[m+".json"]["fragments"]] for m in off}
V={}
for h in H["headers"]:
    a=[f for t,f in fr["amber"] if abs(t-h["time"])<=2];b=[f for t,f in fr["obsidian"] if abs(t-h["time"])<=2]
    for p in a:
        for q in b:
            if sh(f'{h["id"]}|{h["sequence"]}|{h["time"]}|{p+q}|{h["parent"]}')==h["digest"]:V[h["digest"]]=(h,p+q)
print(len(V));c=H["terminal"];L=[]
while c!=H["genesis"]:
    L.append(V[c]);c=V[c][0]["parent"]
L.reverse();print([l[0]["sequence"] for l in L]==list(range(42)))
a=",".join(l[0]["id"] for l in L)+"|"+sh("".join(l[1] for l in L));save(4,1,a)
x=load(4,2)["network.json"];n=25
perm=[Counter(c[0].index(c[1][j]) for c in x["label_calibration"] if c[1][j] in c[0]).most_common(2) for j in range(n)]
print(perm[:5]);perm=[q[0][0] for q in perm];assert sorted(perm)==list(range(n))
P=[t["probe"] for t in x["probe_tests"]];ad=[None]*n
for j in range(n):ad[perm[j]]=ransac(P,[t["measured"][j] for t in x["probe_tests"]],10007,69)
ad=np.array(ad);print((ad==ad.T).all(),set(ad.flatten()),ad.trace())
a=",".join(f"V{i:02}>V{j:02}" for i in range(n) for j in range(i+1,n) if ad[i,j])+"|"+",".join(map(str,perm));save(4,2,a);nxt(5)
