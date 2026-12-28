"""Rotated Bit Bus"""
from lib import *
x=load()["observations.json"];P=x["probes"];S=[]
for j in range(32):
    q=sorted(((sum(((a>>i^b>>j)&1)==m for a,b in P),i,m) for i in range(32) for m in(0,1)),reverse=True);S.append(q[0])
print(min(s[0] for s in S),sorted(s[1] for s in S)==list(range(32)))
o=b"".join(sum(((t>>j&1)^m)<<i for j,(_,i,m) in enumerate(S)).to_bytes(4,"little") for t in x["target"]).rstrip(b"\0").decode();print(o)
if chk(o,x["answer_sha256"]):save(o)
