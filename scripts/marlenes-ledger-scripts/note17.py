# Prefix-free dictionary of 2-4 letter codes inferred from 3-symbol compounds by backtracking, checked by CRC32.
from lib import *
import zlib
o,e=note(17);d=e['compound-lexicon.json'];print({k:v for k,v in d.items() if k!='examples'});sy=d['symbols'];X=[(x['gloss'],x['encoded']) for x in d['examples']]
sols=[]
def opts(g,s,M):
    if not g: return [{}] if not s else []
    r=[]
    c=g[0]
    if c in M:
        return opts(g[1:],s[len(M[c]):],M) if s.startswith(M[c]) else []
    if not(2*len(g)<=0+len(s)): return []
    for L in (2,3,4):
        w=s[:L]
        if len(w)<L or any(v.startswith(w) or w.startswith(v) for v in M.values()): continue
        for q in opts(g[1:],s[L:],{**M,c:w}): r.append({c:w,**q})
    return r
def rec(M,ex):
    if len(sols)>3: return
    b=None;R=[]
    for x in ex:
        q=opts(x[0],x[1],M)
        if not q: return
        if q==[{}]: continue
        R.append(x)
        if b is None or len(q)<len(b): b=q
    if b is None: sols.append(M);return
    for q in b: rec({**M,**q},R)
rec({},X);print(len(sols))
l=e['long-inscription.json']
for M in sols:
    I={v:k for k,v in M.items()};s=l['encoded'];t='';w=''
    for ch in s:
        w+=ch
        if w in I:t+=I[w];w=''
    print(t,w,len(t),l['symbol_count'],zlib.crc32(t.encode())==l['crc32'])
    if zlib.crc32(t.encode())==l['crc32']: commit(17,t+'|'+','.join(M[c] for c in sy))
