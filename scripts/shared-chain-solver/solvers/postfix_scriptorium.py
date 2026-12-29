# 720 operator bijections; keep the one with exactly the stated number of faulty results.
from lib import *
d=load()["experiments.json"];T=sorted(d["operators"])
O={"ADD":lambda a,b:a+b,"SUB":lambda a,b:a-b,"MUL":lambda a,b:a*b,"XOR":lambda a,b:a^b,
   "ROL":lambda a,b:a<<(b&7)|a>>(8-(b&7)),"MIX":lambda a,b:3*a+5*b}
def ev(e,m):
    s=[]
    for t in e:
        if isinstance(t,int):s.append(t)
        else:b=s.pop();a=s.pop();s.append(O[m[t]](a,b)&255)
    assert len(s)==1;return s[0]
fit=[m for p in itertools.permutations(O) for m in [dict(zip(T,p))]
     if sum(ev(c["expression"],m)!=c["result"] for c in d["calibration"])==d["faults"]]
fit=[(m,t) for m in fit for t in [bytes(ev(e,m) for e in d["program"])] if zlib.crc32(t)==d["crc32"]]
assert len(fit)==1;m,t=fit[0]
save(t.decode()+"|"+",".join(f"{k}:{m[k]}" for k in T))
