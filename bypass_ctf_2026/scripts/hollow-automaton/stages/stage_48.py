from lib import *
from ortools.sat.python import cp_model
x=load(48,1)["chronology.json"]
m=cp_model.CpModel();v={e:m.NewIntVar(0,23,e) for e in x["events"]};m.AddAllDifferent(v.values())
for a,b in x["precedence"]:m.Add(v[a]<v[b])
for g in x["groups"]:
    M=sorted(g["members"]);m.Add(sum(v[e] for e in M)==g["slot_sum"]);m.Add(sum((i+1)*v[e] for i,e in enumerate(M))==g["weighted"])
class C(cp_model.CpSolverSolutionCallback):
    n=0
    def on_solution_callback(s):
        s.n+=1;o=",".join(sorted(v,key=lambda e:s.Value(v[e])))
        if zlib.crc32(o.encode())==x["order_crc32"]:print("found",s.n,o);save(48,1,o);s.StopSearch()
s=cp_model.CpSolver();s.parameters.enumerate_all_solutions=True;c=C();print(s.StatusName(s.Solve(m,c)),c.n)

x=load(48,2)["observations.json"];p=257;n=17;c=Counter()
circ=lambda v:[[v[(i-j)%n] for j in range(n)] for i in range(n)]
for a,b in x["probes"]:
    s=solve_mod(circ(a),b,p)
    if s is not None:c[tuple(map(int,s))]+=1
print(c.most_common(2));k=c.most_common(1)[0][0]
s="".join("".join(chr(v) for v in solve_mod(circ(k),t,p)) for t in x["target"]).rstrip("\0");print(s)
if chk(s,x["answer_sha256"]):save(48,2,s);nxt(49)
