from lib import *
x=load(28,1)["parse.json"];T=x["terminals"];n=len(T);D={}
for i in range(n):D[i,i+1]={s:(x["leaf_costs"][s][T[i]],f"{s}({T[i]})") for s in x["symbols"]}
for L in range(2,n+1):
    for i in range(n-L+1):
        d={}
        for k in range(i+1,i+L):
            l,r=D[i,k],D[k,i+L]
            for p,a,b,c in x["rules"]:
                if a in l and b in r:
                    v=(l[a][0]+r[b][0]+c,)
                    if p in d and v[0]>d[p][0]:continue
                    v=(v[0],f"{p}({l[a][1]},{r[b][1]})")
                    if p not in d or v<d[p]:d[p]=v
        D[i,i+L]=d
c,s=D[0,n][x["root"]];print(c,s);save(28,1,f"{c}|{s}")
x=load(28,2)["phase-mesh.json"];p=x["modulus"];A=defaultdict(dict)
for r in x["readings"]:A[r["a"]][r["b"]]=r["delta"];A[r["b"]][r["a"]]=-r["delta"]
r0,v0=x["anchor"];ph={r0:v0}
for u in x["nodes"]:
    if u!=r0:
        ph[u]=Counter([(v0+A[r0][w]+A[w][u])%p for w in x["nodes"] if w not in(u,r0)]+[(v0+A[r0][u])%p]).most_common(1)[0][0]
for _ in range(5):
    for u in x["nodes"]:
        if u!=r0:ph[u]=Counter((ph[w]+A[w][u])%p for w in A[u]).most_common(1)[0][0]
bad=sorted(r["id"] for r in x["readings"] if (ph[r["b"]]-ph[r["a"]]-r["delta"])%p);print(len(bad),x["faults"]);assert len(bad)==x["faults"]
save(28,2,",".join(str(ph[u]) for u in x["nodes"])+"|"+",".join(bad));nxt(29)
