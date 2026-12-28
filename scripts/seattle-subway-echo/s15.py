import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 15: Carry Cipher + Sheared Codebook
import json,hashlib,zlib
from lib import solve_mod
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];p=J['p'];A=[];B=[]
for xs,ys in J['probes']:                  # y_t = a*x_t + b + 3^t*S0 + K_t  (linear in a,b,S0)
    K=0;c3=1
    for x,y in zip(xs,ys): A.append([x,1,c3]);B.append((y-K)%p);K=(3*K+5*x+y)%p;c3=c3*3%p
a,b,S0=solve_mod(A,B,p);S=S0;out=[]
for y in J['target']:
    x=(y-b-S)*pow(a,-1,p)%p;out.append(x);S=(3*S+5*x+y)%p
a1=bytes(out).decode();assert hashlib.sha256(a1.encode()).hexdigest()==J['answer_sha256']
o={x['name']:x['json'] for x in R[1]['observations']};C=o['capture.json'];cal=o['codebook-calibration.json'];T=cal['training']
def canon(n):
    d=[(n>>3)&1,(n>>2)&1,(n>>1)&1,n&1];b=[0]*8;b[3],b[5],b[6],b[7]=d
    b[1]=b[3]^b[5]^b[7];b[2]=b[3]^b[6]^b[7];b[4]=b[5]^b[6]^b[7];return b[1:]
perm=[];pol=[]
for i in range(7):
    s=max((sum((canon(n)[j]^pp)==obs[i] for n,obs in T),j,pp) for j in range(7) for pp in (0,1));perm.append(s[1]);pol.append(s[2])
W=C['word_count'];bits=C['bits'];tg={d['tag']:d['actual_plane'] for d in cal['plane_tags']}
def dec(w):
    c=[0]*7
    for i in range(7): c[perm[i]]=w[i]^pol[i]
    b=[0]+c;s=0
    for i in range(1,8):
        if b[i]: s^=i
    if s: b[s]^=1
    return b[3]<<3|b[5]<<2|b[6]<<1|b[7]
words=[[None]*7 for _ in range(W)]
for k,t in enumerate(C['planes']):
    for w in range(W): words[w][tg[t]]=int(bits[k*W+w])
nib=[dec(w) for w in words];by=bytes(nib[i]<<4|nib[i+1] for i in range(0,W,2))
assert zlib.crc32(by[:-4])==int.from_bytes(by[-4:],'big')
print(json.dumps([a1,by[:-4].decode()+'|'+','.join(map(str,perm))+'|'+''.join(map(str,pol))]))
