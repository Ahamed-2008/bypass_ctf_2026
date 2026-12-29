import json, sys, functools
sys.setrecursionlimit(10000)
h=json.loads(open(sys.argv[1]).readline())
print(h['archive-record']['transport'])
L=h['layers']; G=h['glyphs']; B=h['budget']
print(len(L), len(G))
@functools.lru_cache(None)
def f(l,node,b):
    if l==len(L): return (0,())
    best=None
    for p,d,c,r in L[l]:
        if p!=node or c>b: continue
        sub=f(l+1,d,b-c)
        if sub is None: continue
        cand=(r+sub[0],(d,)+sub[1])
        if best is None or cand[0]>best[0] or (cand[0]==best[0] and cand[1]<best[1]): best=cand
    return best
rw,seq=f(0,0,B)
print(rw,seq)
print(''.join(G[i][d] for i,d in enumerate(seq)))