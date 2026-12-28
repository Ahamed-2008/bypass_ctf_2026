import archive
C_=archive.C
from archive import *
from collections import Counter,defaultdict
x=load(54,1);B=x["balances.json"];C=x["clearing.json"];M=x["merchant.json"]
def dd(l):
    r={}
    for e in l:
        if e["id"] in r:assert r[e["id"]]==e
        r[e["id"]]=e
    return list(r.values())
off={}
for t in {c["terminal"] for c in C["clock_calibration"]}:
    c=Counter(q["raw"]-q["trusted"] for q in C["clock_calibration"] if q["terminal"]==t);assert c.most_common(1)[0][1]==5;off[t]=c.most_common(1)[0][0]
cr=dd(C["credits"]);ev=dd(M["events"]);rf=dd(M["refunds"]);print(len(cr),len(ev),len(rf))
conv=lambda r,m:(2*C["rates"][r][0]*m+C["rates"][r][1])//(2*C["rates"][r][1])
g=defaultdict(lambda:([],[]))
for e in ev:g[e["terminal"],e["auth"],e["rate"],conv(e["rate"],e["minor"])][0].append((e["time"],e["id"],e))
for c in cr:g[c["terminal"],c["auth"],c["rate"],c["settled_minor"]][1].append((c["raw_time"]-off[c["terminal"]],c["id"],c))
bal=dict(B["opening"]);dst={};amb=0
for k,(a,b) in g.items():
    a.sort(key=lambda z:z[:2]);b.sort(key=lambda z:z[:2]);assert len(a)==len(b),(k,a,b)
    if len(a)>1:amb+=1
    for p,c in zip(a,b):
        assert c[0]-p[0] in(0,1),(p,c)
        bal[p[2]["source"]]-=p[2]["minor"];bal[c[2]["destination"]]+=c[2]["settled_minor"];dst[p[1]]=(p[2],c[2]["destination"])
for r in rf:
    p,d=dst[r["payment"]];bal[p["source"]]+=r["minor"];bal[d]-=conv(p["rate"],r["minor"])
df=[(k,B["reported_close"][k]-bal[k]) for k in sorted(bal) if B["reported_close"][k]!=bal[k]]
print(amb,len(df));a=",".join(f"{k}:{v}" for k,v in df);print(a);save(54,1,a)
from fractions import Fraction
x=load(54,2)["press.json"];W=sum(x["weights"]);t=Fraction(int(x["tag_hex"],16),2**x["denominator_power"]);s=""
for _ in range(x["length"]):
    v=t*W;c=0
    for a,w in zip(x["alphabet"],x["weights"]):
        if v<c+w:break
        c+=w
    s+=a;t=(v-c)/w
print(s,zlib.crc32(s.encode())==x["crc32"]);save(54,2,s)

d=json.load(open("ans.json"));prev=d["54_1"]+"\n"+d["54_2"];c=C_[54];ks=hashlib.shake_256(b"HA"+struct.pack(">I",55)+prev.encode()).digest(len(c));r=bytes(x^y for x,y in zip(c,ks));print(r)
try:print("FLAG:",zlib.decompress(r).decode())
except Exception as e:print(e)
