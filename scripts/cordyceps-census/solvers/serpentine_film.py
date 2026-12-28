"""Serpentine Film"""
from lib import *
x=load()["observations.json"]
for rm in range(2):
    G={y:[c^m^17 for c in (px[::-1] if y&1 else px)] for y,px,m in x["rows"]}
    s="".join(x["alphabet"][G[i//12][i%12]] if G[i//12][i%12]<32 else "?" for i in x["indices"]);print(s)
    if chk(s,x["answer_sha256"]):save(s);break
