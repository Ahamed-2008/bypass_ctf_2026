from lib import *
from sympy import isprime
x=load(52,1)["observations.json"];p=257;Q=[(u,v) for u,v in x["probes"] if u<p and v<p]
s=ransac([[u,1,-v] for u,v in Q],[u*v for u,v in Q],p,len(Q)-9);a,b,d=map(int,s)
def f(u):
    if u==p:return a
    z=(u+d)%p;return p if z==0 else (a*u+b)*pow(z,-1,p)%p
inv={f(u):u for u in range(p+1)};o="".join(chr(inv[t]) for t in x["target"]);print(o)
if chk(o,x["answer_sha256"]):save(52,1,o)
r=raw(52,2);card=r["plate-card.json"]
def bmp(b):
    off=int.from_bytes(b[10:14],"little");w=int.from_bytes(b[18:22],"little",signed=True);h=int.from_bytes(b[22:26],"little",signed=True);st=(w*3+3)//4*4
    a=np.frombuffer(b,np.uint8,st*abs(h),off).reshape(abs(h),st)[:,:w*3].reshape(abs(h),w,3)
    return a if h<0 else a[::-1]
P=defaultdict(set)
for i in range(4):
    e,f=bmp(r[f"plate-{i}-exposed.bmp"]),bmp(r[f"plate-{i}-reference.bmp"]);H,W=f.shape[:2]
    pts=[[(int(b),int(a)) for a,b in zip(*np.nonzero((f==np.array(c)).all(2)))] for c in card["fiducial_bgr"]]
    n=0
    for o in pts[0]:
        for u in pts[1]:
            for v in pts[2]:
                a=(u[0]-o[0],u[1]-o[1]);b=(v[0]-o[0],v[1]-o[1])
                if a[0]*b[0]+a[1]*b[1] or a[0]**2+a[1]**2!=b[0]**2+b[1]**2 or a[0]*a[1]:continue
                C=[(o[0]+x*a[0]+y*b[0],o[1]+x*a[1]+y*b[1],x,y) for y in range(1,16) for x in range(1,16)]
                if not all(0<=X<W and 0<=Y<H for X,Y,_,_ in C):continue
                n+=1
                for c in range(3):
                    bits="".join(str((int(e[Y,X,(x+2*y+c)%3])^int(f[Y,X,(x+2*y+c)%3]))&1) for X,Y,x,y in C)
                    B=int(bits[:208],2).to_bytes(26,"big")
                    if zlib.crc32(B[:22])==int.from_bytes(B[22:],"big"):print(i,c,B);P[B[0]].add(B[2:22])
    print(i,[len(q) for q in pts],n)
for t in itertools.product(*(P[k] for k in range(3))):
    m=b"".join(t)
    if zlib.crc32(m)==card["combined_crc32"]:print(m);save(52,2,m.decode())
nxt(53)
