# Recover the 8 Walsh planes and XOR four of them for each LDR shard (SHA-256 checked).
import pickle,numpy as np,itertools,hashlib,zlib,struct
from collections import Counter
src=open('01_frames.py').read().split('F=[]\nfor f,z')[0]
exec(src)
F=pickle.load(open(S+'F.pkl','rb'));base=F[0][1].astype(int)
R=[(x.astype(int)-base[300:476,64:640])[::2,::2,0] for _,x in F[1:9]]
P=[]
for c in itertools.product([1,-1],repeat=7):
    w=sum(a*b for a,b in zip((1,)+c,R))
    if len(np.unique(np.abs(w)))==1:P.append((w>0).astype(np.uint8));print((1,)+c,np.abs(w).max(),(w>0).mean())
pickle.dump(P,open(S+'P.pkl','wb'))
for r in range(1,9):
  for cb in itertools.combinations(range(len(P)),r):
    x=np.bitwise_xor.reduce([P[i] for i in cb])
    for inv in(0,1):
      for tr,y in(('row',x^inv),('col',(x^inv).T)):
        b=np.packbits(y.ravel()).tobytes()
        if b'LDR' in b[:64]:
            L=struct.unpack('>H',b[4:6])[0]; sh=b[6:6+L]
            print(cb,inv,tr,b[:16],L,hashlib.sha256(sh).digest()==b[6+L:38+L], hashlib.sha256(b[:6+L]).digest()==b[6+L:38+L])
            if hashlib.sha256(sh).digest()==b[6+L:38+L]:open(S+b[:4].decode(),'wb').write(sh)  # keep only verified shards
print('filters')
for i,(f,z) in enumerate(fr):
    r=zlib.decompress(z);st=f[1]*3+1;fb=r[::st]
    if i<14:print(i,f[2],Counter(fb),''.join(map(str,fb[:300])))
