"""State Echo"""
from lib import *
r=raw();c=r["compound-traces.json"];q=r["recording.json"];O={};
for t in c["traces"]:assert O.setdefault((t["start"],t["inputs"][0]),t["outputs"][0])==t["outputs"][0]
S=c["states"];I=c["input_symbols"];print(len(O));NX={}
for s in S:
    for i in I:
        v=Counter()
        for t in c["traces"]:
            if t["start"]==s and t["inputs"][0]==i:
                if len(t["inputs"])>1:
                    for u in S:v[u]+=O[u,t["inputs"][1]]==t["outputs"][1]
                else:v[t["end"]]+=5
        NX[s,i]=v.most_common(1)[0][0]
bad=0;bt=Counter()
for t in c["traces"]:
    s=t["start"]
    for k,i in enumerate(t["inputs"]):
        if O[s,i]!=t["outputs"][k]:bt[k]+=1
        s=NX[s,i]
    bad+=s!=t["end"]
print("end mismatches",bad,bt)
s=q["initial"];o=""
for e in q["encoded"]:
    i=[i for i in I if O[s,i]==e][0];o+=i;s=NX[s,i]
ok=s==q["terminal"] and zlib.crc32(o.encode())==q["crc32"];print(ok)
ser="\n".join(f"{s},{i},{O[s,i]},{NX[s,i]}" for s in S for i in I)
if ok:save(o+"|"+hashlib.sha256(ser.encode()).hexdigest())
