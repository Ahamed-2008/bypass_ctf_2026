"""Circular Multiplication"""
from lib import *
x=load()["observations.json"];p=257;n=17;c=Counter()
circ=lambda v:[[v[(i-j)%n] for j in range(n)] for i in range(n)]
for a,b in x["probes"]:
    s=solve_mod(circ(a),b,p)
    if s is not None:c[tuple(map(int,s))]+=1
print(c.most_common(2));k=c.most_common(1)[0][0]
s="".join("".join(chr(v) for v in solve_mod(circ(k),t,p)) for t in x["target"]).rstrip("\0");print(s)
if chk(s,x["answer_sha256"]):save(s)
