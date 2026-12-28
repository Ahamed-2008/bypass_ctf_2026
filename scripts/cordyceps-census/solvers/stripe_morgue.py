"""Stripe Morgue"""
from lib import *
r=raw();G=defaultdict(list);p=257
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
print(sorted(out));save("".join(out[i] for i in sorted(out))+"|"+",".join(sorted(bad)))
