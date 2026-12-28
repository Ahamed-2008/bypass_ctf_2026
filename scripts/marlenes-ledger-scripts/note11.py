# Two-round 4-bit Feistel: rebuild F and G tables from probes, then run it backwards.
from lib import *
import hashlib
o,e=note(11);d=e['observations.json']
sw=lambda v:(v>>4)|(v&15)<<4
for s1 in (0,1):
  for s2 in (0,1):
    F={};G={};ok=1
    f=lambda v,s:divmod(sw(v) if s else v,16)
    for x,y in d['probes']:
        L,R=f(x,s1);M,Q=f(y,s2)
        ok&=F.setdefault(R,L^M)==L^M and G.setdefault(M,R^Q)==R^Q
    if not ok: continue
    out=[]
    for y in d['target']:
        M,Q=f(y,s2);R=Q^G[M];v=(M^F[R])*16+R;out.append(sw(v) if s1 else v)
    x=bytes(out).decode('latin1');print(x,hashlib.sha256(x.encode()).hexdigest()==d['answer_sha256']);commit(11,x);raise SystemExit
