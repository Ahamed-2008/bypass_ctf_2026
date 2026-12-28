"""Red Dispatch: Shared Rig"""
from lib import *
x=load()["schedule.json"];J=x["jobs"];n=len(J);cur={(0,0):(0,())}
for c,cr in enumerate(x["crews"]):
    O=[]
    for a in range(n):
        for b in range(n):
            if a==b or x["fees"][c][a] is None or x["fees"][c][b] is None:continue
            if x["transfer_time"][a][b] is None or x["transfer_fee"][a][b] is None:continue
            s=max(J[a]["earliest"],cr["ready"]+x["initial_travel"][c][a]);e=s+J[a]["duration"]
            t=max(J[b]["earliest"],e+x["transfer_time"][a][b]);f=t+J[b]["duration"]
            if e>J[a]["latest_finish"] or f>J[b]["latest_finish"]:continue
            r1=((1<<e)-(1<<s)) if J[a]["equipment"] else 0;r2=((1<<f)-(1<<t)) if J[b]["equipment"] else 0
            O.append((x["fees"][c][a]+x["fees"][c][b]+x["transfer_fee"][a][b]+x["travel_charge"]*x["initial_travel"][c][a],1<<a|1<<b,r1|r2,(a,b)))
    N2={}
    for (m,r),(co,p) in cur.items():
        for w,mm,rr,ab in O:
            if m&mm or r&rr:continue
            k=(m|mm,r|rr);v=(co+w,p+(ab,))
            if k not in N2 or v<N2[k]:N2[k]=v
    cur=N2;print(c,len(O),len(cur))
b=min(cur.values());print(b);save("|".join(f"C{i:02}:J{a:02}>J{q:02}" for i,(a,q) in enumerate(b[1]))+f"|{b[0]}")
