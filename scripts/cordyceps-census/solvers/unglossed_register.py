"""Unglossed Register"""
from lib import *
r=raw();x=r["compound-lexicon.json"];Q=r["long-inscription.json"];E=[(e["gloss"],e["encoded"]) for e in x["examples"]]
C={s:None for s in x["symbols"]}
for _ in range(30):
    N={s:None for s in C}
    for g,e in E:
        S=[set() for _ in g]
        for i in range(2,5):
            for j in range(2,5):
                if 2<=len(e)-i-j<=4:
                    t=(e[:i],e[i:i+j],e[i+j:])
                    if all(C[c] is None or w in C[c] for c,w in zip(g,t)) and all(t[a]==t[b] if g[a]==g[b] else not(t[a].startswith(t[b]) or t[b].startswith(t[a])) for a,b in((0,1),(0,2),(1,2))):
                        for q,w in zip(S,t):q.add(w)
        for c,q in zip(g,S):N[c]=q if N[c] is None else N[c]&q
    if N==C:break
    C=N
print({s:len(v) if v is not None else None for s,v in C.items()})
assert all(len(v)==1 for v in C.values())
D={list(v)[0]:s for s,v in C.items()};e=Q["encoded"];o="";w=""
for ch in e:
    w+=ch
    if w in D:o+=D[w];w=""
print(o,w,len(o)==Q["symbol_count"],zlib.crc32(o.encode())==Q["crc32"]);save(o+"|"+",".join(list(C[s])[0] for s in x["symbols"]))
