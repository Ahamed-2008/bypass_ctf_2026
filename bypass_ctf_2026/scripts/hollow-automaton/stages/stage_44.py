from lib import *
x=load(44,1)["seating.json"];N=x["names"];ix={n:i for i,n in enumerate(N)};K=[(ix[c["a"]],ix[c["b"]],c["kind"],c["value"]) for c in x["constraints"]];S=[]
print(Counter((k,str(v)) for *_,k,v in K))
def ck(p,a,b,k,v):
    d=abs(p[a]-p[b]);return {"distance":d==v,"before":p[a]<p[b],"parity":d%2==v,"gap":d>=(v or 0)}[k]
def rec(i,p,u):
    if i==10:S.append(p[:]);return
    for s in range(10):
        if not u>>s&1:
            p.append(s)
            if all(ck(p,*c) for c in K if max(c[0],c[1])==i):rec(i+1,p,u|1<<s)
            p.pop()
rec(0,[],0);print(len(S));save(44,1,",".join(N[S[0].index(s)] for s in range(10)))
x=load(44,2)["schedule.json"];J=x["jobs"];n=len(J);cur={(0,0):(0,())}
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
b=min(cur.values());print(b);save(44,2,"|".join(f"C{i:02}:J{a:02}>J{q:02}" for i,(a,q) in enumerate(b[1]))+f"|{b[0]}");nxt(45)
