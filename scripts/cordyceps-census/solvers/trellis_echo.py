"""Trellis Echo"""
from lib import *
r=raw();tr=r["known-experiments.json"]["training"];cp=r["capture.json"];par=lambda v:bin(v).count("1")&1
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
a=by[:-4].decode()+"|"+",".join(str(m) for m,p in M)+"|"+"".join(str(p) for m,p in M);save(a)
