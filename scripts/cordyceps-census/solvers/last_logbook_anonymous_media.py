"""Last Logbook: Anonymous Media"""
from lib import *
x=load();H=x["headers.json"];sh=lambda s:hashlib.sha256(s.encode()).hexdigest()
off={}
for m in("amber","obsidian"):off[m]=Counter(c["raw"]-c["trusted"] for c in H["clock_calibration"] if c["medium"]==m).most_common(1)[0];print(m,off[m])
fr={m:[(f["raw_time"]-off[m][0],f["fragment"]) for f in x[m+".json"]["fragments"]] for m in off}
V={}
for h in H["headers"]:
    a=[f for t,f in fr["amber"] if abs(t-h["time"])<=2];b=[f for t,f in fr["obsidian"] if abs(t-h["time"])<=2]
    for p in a:
        for q in b:
            if sh(f'{h["id"]}|{h["sequence"]}|{h["time"]}|{p+q}|{h["parent"]}')==h["digest"]:V[h["digest"]]=(h,p+q)
print(len(V));c=H["terminal"];L=[]
while c!=H["genesis"]:
    L.append(V[c]);c=V[c][0]["parent"]
L.reverse();print([l[0]["sequence"] for l in L]==list(range(42)))
a=",".join(l[0]["id"] for l in L)+"|"+sh("".join(l[1] for l in L));save(a)
