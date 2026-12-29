from lib import *
x=load(15,1)["clock-register.json"];K={}
for d in sorted({c["device"] for c in x["calibration"]}):
    cs=[(c["reference"],c["raw"]) for c in x["calibration"] if c["device"]==d];S=[]
    for g in x["gain_options"]:
        for p in range(x["step_period_bounds"][0],x["step_period_bounds"][1]+1):
            b,n=Counter(r-g*t-t//p for t,r in cs).most_common(1)[0];S.append((n,g,b,p))
    S.sort(reverse=True);print(d,len(cs),S[:2]);K[d]=S[0][1:]
ev=[]
for e in x["events"]:
    g,b,p=K[e["device"]];t0=int((e["raw"]-b)/(g+1/p));c=[t for t in range(t0-5,t0+6) if g*t+b+t//p==e["raw"]];assert len(c)==1,(e,c);ev.append((c[0],e["id"]))
assert len({t for t,_ in ev})==len(ev)
a=",".join(i for _,i in sorted(ev))+"|"+";".join(f"{d}:{g},{b},{p}" for d,(g,b,p) in K.items());save(15,1,a)
x=load(15,2)["observations.json"];m={(s,o):(i,n) for s,i,o,n in x["probes"]};s=0;a=""
for o in x["target"]:i,s=m[s,o];a+=str(i)
print(a)
if chk(a,x["answer_sha256"]):save(15,2,a);nxt(16)
