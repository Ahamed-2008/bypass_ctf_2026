from lib import *
x=load(14,1)["observations.json"];p=257;n=17;c=Counter()
circ=lambda v:[[v[(i-j)%n] for j in range(n)] for i in range(n)]
for a,b in x["probes"]:
    s=solve_mod(circ(a),b,p)
    if s is not None:c[tuple(map(int,s))]+=1
print(c.most_common(2));k=c.most_common(1)[0][0]
s="".join("".join(chr(v) for v in solve_mod(circ(k),t,p)) for t in x["target"]).rstrip("\0");print(s)
if chk(s,x["answer_sha256"]):save(14,1,s)
x=load(14,2)["experiments.json"]
N=["ADD","SUB","MUL","XOR","ROL","MIX"];rol=lambda v,n:((v<<n)|(v>>(8-n)))&255
f=[lambda a,b:a+b&255,lambda a,b:a-b&255,lambda a,b:a*b&255,lambda a,b:a^b,lambda a,b:rol(a,b&7),lambda a,b:3*a+5*b&255]
def ev(e,m):
    s=[]
    for t in e:
        if isinstance(t,str):b=s.pop();a=s.pop();s.append(f[m[t]](a,b))
        else:s.append(t)
    return s[0]
for q in itertools.permutations(range(6)):
    m=dict(zip(x["operators"],q))
    if sum(ev(c["expression"],m)!=c["result"] for c in x["calibration"])==x["faults"]:
        t=bytes(ev(e,m) for e in x["program"]);print(t,zlib.crc32(t)==x["crc32"])
        if zlib.crc32(t)==x["crc32"]:save(14,2,t.decode()+"|"+",".join(f"{o}:{N[m[o]]}" for o in sorted(m)));nxt(15)
