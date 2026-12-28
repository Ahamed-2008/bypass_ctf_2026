from lib import *
from ortools.sat.python import cp_model
r=raw(9,1);card=r["archive-card.json"];cal=r["codec-calibration.json"]
T=[None]*95
for w in cal["witnesses"]:
    c=Counter(w["observations"]).most_common(1)[0];assert c[1]>=3;T[w["index"]]=c[0]
assert sorted(T)==cal["possible_characters"]
B=defaultdict(dict)
for k,b in r.items():
    if not k.endswith(".dat"):continue
    crc=int.from_bytes(b[:4],"big");n=int.from_bytes(b[4:6],"big");prev=b[6];q=b[7:]
    t=T[:];o=[]
    if len(q)%2:continue
    try:
        for i in range(0,len(q),2):
            if q[i]==0:raise ValueError
            if q[i]>n:raise ValueError
            for _ in range(q[i]):
                c=t.pop(q[i+1]);t.insert(0,c);o.append(c)
    except (ValueError,IndexError):continue
    if len(o)!=n:continue
    # inverse cyclic BWT
    lf=sorted(range(n),key=lambda i:(o[i],i))
    for s in range(n):
        p=s;u=[]
        for _ in range(n):p=lf[p];u.append(o[p])
        u=bytes(u)
        if zlib.crc32(u)==crc:
            if len(u)==69 and u[2:3]==b"|":B[int(u[:2])][crc,prev,u]=1
            break
print({i:[(hex(c),p) for c,p,_ in B[i]] for i in sorted(B)})
ends=[]
def rec(i,crc,acc):
    if i<0:ends.append(acc);return
    for c,p,u in B[i]:
        if (crc is None and c==card["terminal_crc32"]) or (crc is not None and c&255==crc):rec(i-1,p,[u]+acc)
rec(card["parts"]-1,None,[])
for e in ends:
    for nm,j in(("full",b"".join(e)),("strip",b"".join(u[3:] for u in e))):
        if hashlib.sha256(j).hexdigest()==card["archive_sha256"]:
            a=b"".join(u[3:] for u in e).decode();print(nm,a);save(9,1,a)
x=load(9,2)["projection.json"];m=cp_model.CpModel();v=[m.NewIntVar(0,3,"") for _ in range(36)]
for i in range(6):
    m.Add(sum(v[6*i:6*i+6])==x["row_totals"][i]);m.Add(sum(v[i::6])==x["column_totals"][i])
F={}
for q in x["measurements"]:
    f=F[q["id"]]=m.NewBoolVar("");e=sum(a*b for a,b in zip(q["mask"],v));m.Add(e==q["reading"]).OnlyEnforceIf(f.Not());m.Add(e!=q["reading"]).OnlyEnforceIf(f)
m.Add(sum(F.values())==x["faults"])
s=cp_model.CpSolver();print(s.StatusName(s.Solve(m)));V=[s.Value(z) for z in v]
a="".join(map(str,V))+"|"+",".join(sorted(k for k in F if s.Value(F[k])));print(a)
save(9,2,a);nxt(10)
