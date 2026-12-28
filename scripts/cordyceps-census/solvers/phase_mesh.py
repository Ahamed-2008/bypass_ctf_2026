"""Phase Mesh"""
from lib import *
x=load()["phase-mesh.json"];p=x["modulus"];A=defaultdict(dict)
for r in x["readings"]:A[r["a"]][r["b"]]=r["delta"];A[r["b"]][r["a"]]=-r["delta"]
r0,v0=x["anchor"];ph={r0:v0}
for u in x["nodes"]:
    if u!=r0:
        ph[u]=Counter([(v0+A[r0][w]+A[w][u])%p for w in x["nodes"] if w not in(u,r0)]+[(v0+A[r0][u])%p]).most_common(1)[0][0]
for _ in range(5):
    for u in x["nodes"]:
        if u!=r0:ph[u]=Counter((ph[w]+A[w][u])%p for w in A[u]).most_common(1)[0][0]
bad=sorted(r["id"] for r in x["readings"] if (ph[r["b"]]-ph[r["a"]]-r["delta"])%p);print(len(bad),x["faults"]);assert len(bad)==x["faults"]
save(",".join(str(ph[u]) for u in x["nodes"])+"|"+",".join(bad))
