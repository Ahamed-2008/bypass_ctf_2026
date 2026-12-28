from lib import *
x=load(24,1)["observations.json"];p=257;S=[]
for a in range(1,p):
    for b in range(1,p):
        s0=(x["probes"][0][1][0]-a*x["probes"][0][0][0]-b)%p;ok=True
        for u,v in x["probes"]:
            s=s0
            for i,j in zip(u,v):
                if (a*i+b+s)%p!=j:ok=False;break
                s=(3*s+5*i+j)%p
            if not ok:break
        if ok:S.append((a,b,s0))
print(S)
for a,b,s in S:
    o=[]
    for y in x["target"]:
        i=(y-b-s)*pow(a,-1,p)%p;o.append(i);s=(3*s+5*i+y)%p
    if max(o)<256:
        o=bytes(o).rstrip(b"\0").decode("latin1");print(o)
        if chk(o,x["answer_sha256"]):save(24,1,o);break
x=load(24,2)["logic-samples.json"];n=8
mon=[()]+[(i,) for i in range(n)]+list(itertools.combinations(range(n),2));fe=lambda v:sum(all(v>>i&1 for i in m)<<k for k,m in enumerate(mon));Fv=[fe(v) for v in range(256)]
N=len(mon);E=x["examples"];rg=random.Random(1);O=[0]*256
for b in range(n):
    best=None
    for t in range(4000):
        s,rk=gf2([Fv[u]|(v>>b&1)<<N for u,v in rg.sample(E,N)],N)
        if s is None or rk<N-3:continue
        e=sum((bin(Fv[u]&s).count("1")&1)!=(v>>b&1) for u,v in E)
        if best is None or e<best[0]:best=(e,s)
        if e<25:break
    print(b,t,best[0],end="; ")
    for v in range(256):O[v]|=(bin(Fv[v]&best[1]).count("1")&1)<<b
print(sorted(O)==list(range(256)));m=bytes(O.index(c) for c in x["ciphertext"]);print(m,zlib.crc32(m)==x["crc32"])
if zlib.crc32(m)==x["crc32"]:save(24,2,m.decode()+"|"+bytes(O).hex());nxt(25)
