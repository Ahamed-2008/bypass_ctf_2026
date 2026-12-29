# Unpack the instruction records by majority vote, then recover bus and opcodes as in Hollow stage 33.
import os
from lib import *
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","hollow-automaton","stages","stage_33.py")).read()
exec(src[src.index("rol=lambda"):src.index("pr=r[")],globals())          # rol, st, un, N
x=raw();F=x["assembler-fixtures.json"];C=x["compound-traces.json"];R=C["registers"];H=bytes.fromhex
fx=[(f["logical"],H(f["packed"])) for f in F["fixtures"]]
pk=[max((sum(l[i]^p[j]==m for l,p in fx),i,m) for i in range(3) for m in {l[i]^p[j] for l,p in fx})[1:] for j in range(3)]
assert sorted(i for i,_ in pk)==[0,1,2] and sum(any(l[i]^p[j]!=m for j,(i,m) in enumerate(pk)) for l,p in fx)==F["faults"]
def unpack(b):
    out=[]
    for k in range(0,len(b),3):
        q=[0]*3
        for j,(i,m) in enumerate(pk):q[i]=b[k+j]^m
        out.append(q)
    return out
T=[(H(t["before"]),unpack(H(t["packed_stream"])),H(t["exported_after"])) for t in C["traces"]]
pm=[Counter(i for u,_,v in T for i in range(R) if u[i]==v[j]).most_common(1)[0][0] for j in range(R)];assert sorted(pm)==list(range(R))
pr=unpack(x["program.bin"]);ops=sorted({p[0] for t in T for p in t[1]}|{p[0] for p in pr});assert len(ops)==7
def ok(u,P,v,mp):
    s=bytearray(u)
    for o,a,b in P:
        if mp[o] in(3,4,6) and b>=R:return False
        st(s,mp[o],a,b)
    return all(s[pm[j]]==v[j] for j in range(R))
sol=[mp for q in itertools.permutations(range(7)) for mp in [dict(zip(ops,q))] if all(ok(*t,mp) for t in T)]
assert len(sol)==1;mp=sol[0];s=bytearray(R)
for j,v in enumerate(H(x["terminal.json"]["exported"])):s[pm[j]]=v
for o,a,b in reversed(pr):un(s,mp[o],a,b)
J=lambda v:",".join(map(str,v))
save("|".join([s.hex(),J(i for i,_ in pk),J(m for _,m in pk),J(pm),J(f"{o}:{N[mp[o]]}" for o in ops)]))
