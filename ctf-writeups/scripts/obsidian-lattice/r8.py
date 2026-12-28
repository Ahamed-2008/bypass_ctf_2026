import json,zlib,collections,sys,random;sys.path.insert(0,'.')
from modlib import *
def enc(n):
    b=[n>>3&1,n>>2&1,n>>1&1,n&1];c=[0]*8;c[3],c[5],c[6],c[7]=b
    c[1]=c[3]^c[5]^c[7];c[2]=c[3]^c[6]^c[7];c[4]=c[5]^c[6]^c[7];return c[1:]
d=json.load(open('rec08_0/codebook-calibration.json'));T=d['training'];M=[]
for i in range(7):M.append(max((sum((enc(n)[j]^p)==o[i] for n,o in T),j,p) for j in range(7) for p in(0,1)))
print(M,len(T));q=json.load(open('rec08_0/capture.json'));t={x['tag']:x['actual_plane'] for x in d['plane_tags']};W=q['word_count'];pl={t[g]:q['bits'][k*W:k*W+W] for k,g in enumerate(q['planes'])};N=[]
for w in range(W):
    c=[0]*8
    for i,(_,j,p) in enumerate(M):c[j+1]=int(pl[i][w])^p
    y=0
    for z in range(1,8):y^=z*c[z]
    if y:c[y]^=1
    N.append(c[3]<<3|c[5]<<2|c[6]<<1|c[7])
o=bytes(a<<4|b for a,b in zip(N[::2],N[1::2]));print(o,zlib.crc32(o[:-4])==int.from_bytes(o[-4:],'big'))
A1=o[:-4].decode()+'|'+','.join(str(j) for _,j,_ in M)+'|'+''.join(str(p) for *_,p in M)
d=json.load(open('rec08_1/binary-calibration.json'));n=d['width'];par=lambda v:bin(v).count('1')&1;R=[]
for b in range(n):
    X=[(x|1<<n,y>>b&1) for x,y in d['traces']]
    while 1:
        h=gf2solve([x|y<<(n+1) for x,y in random.sample(X,n+1)],n+1)
        if h is not None and sum(par(h&x)!=y for x,y in X)<=d['max_faults_per_output_bit']:break
    R.append(h)
O=[]
for y in d['capture']:O.append(gf2solve([(h&((1<<n)-1))|((y>>b&1)^(h>>n&1))<<n for b,h in enumerate(R)],n))
print(O[:5]);json.dump([A1,','.join(f'{x:05x}' for x in O)],open('ans08.json','w'))