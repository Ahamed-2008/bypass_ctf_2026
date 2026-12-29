# Each output bit is a quadratic Boolean function: 37 coefficients, found by consensus over GF(2).
from lib import *
d=load()["logic-samples.json"];E=d["examples"];rng=random.Random(1)
M=[()]+[(i,) for i in range(8)]+list(itertools.combinations(range(8),2));n=len(M)
row=[sum(all(v>>i&1 for i in m)<<k for k,m in enumerate(M)) for v in range(256)]
F=[]
for b in range(8):
    best=(-1,0)
    for _ in range(3000):
        c,rank=gf2([row[u]|(v>>b&1)<<n for u,v in rng.sample(E,n+6)],n)
        if c is None or rank<n:continue
        best=max(best,(sum((row[u]&c).bit_count()%2==v>>b&1 for u,v in E),c))
    F.append(best);print(b,best[0],len(E))
P=[sum(((row[v]&c).bit_count()%2)<<b for b,(_,c) in enumerate(F)) for v in range(256)]
assert len(set(P))==256
m=bytes(P.index(c) for c in d["ciphertext"]);assert zlib.crc32(m)==d["crc32"]
save(m.decode()+"|"+bytes(P).hex())
