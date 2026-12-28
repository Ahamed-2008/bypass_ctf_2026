"""Resonance Kernel"""
from lib import *
r=load();x=r["impulse-calibration.json"];q=r["shuffled-ring.json"];P=65537
s=ransac([t[0]+[1] for t in x["trials"]],[t[1] for t in x["trials"]],P,32);s=[int(v)-P if v>P//2 else int(v) for v in s];print(s);k,b=s[:9],s[9]
S=q["samples"];n=len(S)
for o in range(n):
    y=S[o:]+S[:o];h=q["history_oldest_first"][:]
    for v in y:
        m=v-b-sum(k[i]*h[-i] for i in range(1,9))
        if not 32<=m<127:break
        h.append(m)
    else:
        t="".join(map(chr,h[8:]));print(o,t)
        if zlib.crc32(t.encode())==q["message_crc32"]:save(t+"|"+",".join(map(str,s)));print("ok")
