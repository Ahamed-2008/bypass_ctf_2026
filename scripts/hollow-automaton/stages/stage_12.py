from lib import *
x=load(12,1)["telegraph.json"];b=[int(c) for c in x["transmitted_bits"]];n=len(b);Lz=x["lanes"]
order=[i for l in range(Lz) for i in range(l,n,Lz)] # tx idx -> raw pos
un=sorted(k for k,v in x["partial_lengths"].items() if v is None);sol=set()
W=[[(s,l) for l in x["burst_lengths"] for s in range(a,e-l+1)] for a,e in x["burst_windows"]]
for pm in set(itertools.permutations(x["erased_length_multiset"])):
    L=dict(x["partial_lengths"]);L.update(zip(un,pm));code=0;pv=None;T={}
    for c in sorted(L,key=lambda c:(L[c],c)):
        if pv is not None:code<<=L[c]-pv
        pv=L[c];T[pv,code]=c;code+=1
    if code>1<<pv:continue
    for w in itertools.product(*W):
        q=b[:]
        for s,l in w:
            for i in range(s,s+l):q[i]^=1
        rw=[0]*n
        for i,p in enumerate(order):rw[p]=q[i]
        o=[];v=l=0
        for z in rw:
            v=v*2+z;l+=1
            if (l,v) in T:o.append(T[l,v]);v=l=0
            elif l>8:break
        if l==0 and len(o)==x["plaintext_length"] and zlib.crc32("".join(o).encode())==x["crc32"]:
            sol.add("".join(o)+"|"+",".join(f"{s}:{l}" for s,l in w)+"|"+",".join(f"{c}:{L[c]}" for c in un))
print(sol);assert len(sol)==1;save(12,1,sol.pop())
r=raw(12,2);tr=r["known-experiments.json"]["training"];cp=r["capture.json"];par=lambda v:bin(v).count("1")&1
xs=[];ys=[[],[],[]]
for t in tr:
    h=0
    for i,z in enumerate(t["input"]):
        v=h<<1|int(z);xs.append(v);h=v&15
        for c in range(3):ys[c].append(int(t["output"][3*i+c]))
M=[]
for c in range(3):
    s=sorted((sum((par(v&m)^p)!=y for v,y in zip(xs,ys[c])),m,p) for m in range(1,32) for p in(0,1));print(s[:2],len(xs));M.append(s[0][1:])
e=[int(z) for z in cp["encoded"]];cost={0:(0,())};n=len(e)//3;bk=[]
cost=[0]+[9**9]*15
for i in range(n):
    N=[9**9]*16;K=[None]*16
    for h in range(16):
        for z in(0,1):
            if i>=n-4 and z:continue
            v=h<<1|z;c=cost[h]+sum((par(v&m)^p)!=e[3*i+j] for j,(m,p) in enumerate(M))
            if c<N[v&15]:N[v&15]=c;K[v&15]=(h,z)
    cost=N;bk.append(K)
h=0;bits=[]
for K in reversed(bk):h,z=K[h];bits.append(z)
bits=bits[::-1][:-4];by=int("".join(map(str,bits)),2).to_bytes(len(bits)//8,"big");print(n,cost[0],by,zlib.crc32(by[:-4])==int.from_bytes(by[-4:],"big"))
a=by[:-4].decode()+"|"+",".join(str(m) for m,p in M)+"|"+"".join(str(p) for m,p in M);save(12,2,a);nxt(13)
