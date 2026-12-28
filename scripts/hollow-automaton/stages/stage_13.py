from lib import *
x=load(13,1)["parity-card.json"];N=169;rows=[1<<int(k)|v<<N for k,v in x["known"].items()]
for p in x["parities"]:rows.append(sum(1<<c for c in p["cells"])|p["parity"]<<N)
s,rk=gf2(rows,N);a="".join(str(s>>i&1) for i in range(N));print(rk,zlib.crc32(a.encode())==x["checksum"]);save(13,1,a)
x=load(13,2)["observations.json"];P=x["probes"];n=len(P);ALL=(1<<n)-1
X=[sum((u>>i&1)<<t for t,(u,_) in enumerate(P)) for i in range(24)];Y=[sum((v>>i&1)<<t for t,(_,v) in enumerate(P)) for i in range(24)]
F=[]
for i in range(24):
    # basis of span{1,x_0..x_{i-1}} in 360-dim with combo tracking
    B={}
    def red(v,c):
        for b in sorted(B,reverse=True):
            if v>>(b-1)&1:v^=B[b][0];c^=B[b][1]
        return v,c
    for j,v in enumerate([ALL]+X[:i]):
        v,c=red(v,1<<j)
        if v:B[v.bit_length()]=(v,c)
    t,ct=red(Y[i]^X[i],0);f=[]
    if i<2 and t==0:f.append((ct,None))
    for j in range(i):
        for k in range(j+1,i):
            u,cu=red(X[j]&X[k],0)
            if u==t:f.append((ct^cu,(j,k)))
    F.append(f)
print([len(f) for f in F])
def dec(y):
    v=0
    for i in range(24):
        c,q=F[i][0];z=(y>>i&1)^(c&1)^(bin((c>>1)&v).count("1")&1)
        if q:z^=(v>>q[0]&1)&(v>>q[1]&1)
        v|=z<<i
    return v
if all(F):
    s=b"".join(dec(y).to_bytes(3,"little") for y in x["target"]).rstrip(b"\0").decode();print(s)
    if chk(s,x["answer_sha256"]):save(13,2,s);nxt(14)
