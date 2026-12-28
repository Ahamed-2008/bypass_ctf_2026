# Parse the APNG, decode all 129 frames, group them by delay numerator.
import struct,zlib,io,numpy as np
from PIL import Image
from collections import defaultdict
import os
d=open('The_Ladder_Tax.png','rb').read()
S='work/'
def ch(t,b):return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b))
p=8;fr=[]
while p<len(d):
    s,=struct.unpack('>I',d[p:p+4]);t=d[p+4:p+8];b=d[p+8:p+8+s]
    if t==b'fcTL':fr.append([struct.unpack('>IIIIIHHBB',b),b''])
    elif t==b'IDAT':fr[-1][1]+=b
    elif t==b'fdAT':fr[-1][1]+=b[4:]
    p+=12+s
F=[]
for f,z in fr:
    png=b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',f[1],f[2],8,2,0,0,0))+ch(b'IDAT',z)+ch(b'IEND',b'')
    F.append((f[5],np.array(Image.open(io.BytesIO(png)).convert('RGB'))))
import pickle;pickle.dump(F,open(S+'F.pkl','wb'))
base=F[0][1]
A=[x for _,x in sorted(F[1:9],key=lambda q:q[0])]
crop=base[300:476,64:640]
for i,x in enumerate(A):
    df=x.astype(int)-crop; print(i,'diff',df.min(),df.max(),np.abs(df).mean())
Image.fromarray(np.vstack([crop]+A[:3])).save(S+'out/A.png')
x=np.bitwise_xor.reduce(A);Image.fromarray(x).save(S+'out/Axor.png');print('xor8 mean',x.mean())
g=defaultdict(list)
for k,x in F[9:]:g[k].append(x)
ks=sorted(g);print(ks)
bc=base[128:392,64:136]
X=[g[k][0]^g[k][1]^g[k][2] for k in ks]
M=[np.median(g[k],axis=0).astype('uint8') for k in ks]
for k in ks[:4]:
    a=g[k];print(k,[(np.abs(q.astype(int)-bc).mean().round(2)) for q in a],[(a[i]==a[j]).mean().round(3) for i,j in((0,1),(0,2),(1,2))],X[ks.index(k)].mean())
for n,L in(('X',X),('M',M),('raw',[g[k][0] for k in ks])):
    Image.fromarray(np.vstack([np.hstack(L[:20]),np.hstack(L[20:])])).save(S+f'out/{n}.png')
