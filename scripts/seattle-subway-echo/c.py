import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Layer 2: decode the dual-tone Base32 dispatch, split ecAR, SHAKE256 record decryption
import json,struct,hashlib,zlib,math,base64
from a import chunks
c=dict(chunks(open(sys.argv[1],'rb').read()));d=c[b'data'];v=struct.unpack('<%dh'%(len(d)//2),d)
N=384
def mag(b,k):
    return abs(sum(z*complex(math.cos(2*math.pi*k*i/N),-math.sin(2*math.pi*k*i/N)) for i,z in enumerate(b)))
S=[]
for i in range(len(v)//N):
    b=v[i*N:i*N+N];S.append(tuple(max(range(l,l+8),key=lambda k:mag(b,k)) for l in (12,32)))
A='ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';mp=dict(zip(S[:32],A))
t=''.join(mp.get(s,'?') for s in S[32:])
o=base64.b32decode(t+'='*(-len(t)%8))
cfg=json.loads(c[b'ecOR'])
print('dispatch',o.decode(),'crc ok:',zlib.crc32(o)==cfg['dispatch_crc'])
r=c[b'ecAR'];p=0;R=[]
while p<len(r):
    n=struct.unpack('>I',r[p:p+4])[0];R.append(r[p+4:p+4+n]);p+=4+n
def dec(i,prev):
    x=R[i-1];ks=hashlib.shake_256(b'EC'+struct.pack('>I',i)+prev).digest(len(x))
    return zlib.decompressobj().decompress(bytes(a^b for a,b in zip(x,ks)),50_000_000)
