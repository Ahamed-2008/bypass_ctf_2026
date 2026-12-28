import json,sys,glob,os,struct,zlib,collections,itertools;sys.path.insert(0,'.')
from fractions import Fraction as F
from modlib import solve
d=json.load(open('rec19_0/press.json'));w=d['weights'];S=sum(w);x=F(int(d['tag_hex'],16),1<<d['denominator_power']);A=''
cum=[0]
for v in w:cum.append(cum[-1]+v)
for _ in range(d['length']):
    y=x*S;i=max(k for k in range(len(w)) if cum[k]<=y);A+=d['alphabet'][i];x=(y-cum[i])/w[i]
print(A,zlib.crc32(A.encode())==d['crc32'],0<x<1)
G=collections.defaultdict(list)
for f in glob.glob('rec19_1/*.bin'):
    b=open(f,'rb').read();assert len(b)==51
    G[b[:10]].append((os.path.basename(f)[:-4],b[10],struct.unpack('>20H',b[11:])))
P=257;bad=[];C={}
for g,R in G.items():
    n=len(R);ok=None
    for B in itertools.combinations(range(n),2):
        K=[r for i,r in enumerate(R) if i not in B]
        s=[solve([[pow(r[1],e,P) for e in range(8)]+[r[2][c]] for r in K],P) for c in range(20)]
        if all(s):assert ok is None;ok=(B,s)
    B,s=ok;bad+=[R[i][0] for i in B];fr=bytes(s[c][e] for e in range(8) for c in range(20))
    for il in(1,2,4):
        L=fr[il];h=fr[:il+1+L]
        if zlib.crc32(h)==int.from_bytes(fr[il+1+L:il+5+L],'big'):C[int.from_bytes(fr[:il],'big')]=h[il+1:].decode();break
    else:print('frame?',fr)
    print(g,n,len(B),sorted(C))
T=''.join(C[k] for k in sorted(C));B=T+'|'+','.join(sorted(bad));print(B)
json.dump([A,B],open('ans19.json','w'))