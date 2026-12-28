# Calibration records (linear register, damaged polynomial, residue seal, subset moments), native token, and the page-decryption routine.
import os
import json,hashlib,hmac,base64,zlib,itertools,struct,sys,glob
D=json.load(open(os.environ.get('LEDGER','Marlenes_Ledger.json')))
c=D['calibration']
def solve(A,b,p):
    M=[r[:]+[y] for r,y in zip(A,b)];n=len(A[0]);r=0;pv=[]
    for j in range(n):
        k=next((i for i in range(r,len(M)) if M[i][j]%p),None)
        if k is None: return None
        M[r],M[k]=M[k],M[r];q=pow(M[r][j],-1,p);M[r]=[x*q%p for x in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][j]: f=M[i][j];M[i]=[(x-f*y)%p for x,y in zip(M[i],M[r])]
        r+=1
    if any(m[n]%p for m in M[n:]): return None
    return [M[i][n] for i in range(n)]
P=c[0]['probes'];a1=[]
for o in range(4):
    R=[(x,y[o]) for x,y in P if y[o] is not None]
    s=solve([x for x,_ in R],[y for _,y in R],257)
    if s is None:
        print('row',o,'inconsistent')
        best=(0,)
        for C in itertools.combinations(R,6):
            t=solve([x for x,_ in C],[y for _,y in C],257)
            if t: best=max(best,(sum(sum(a*b for a,b in zip(t,x))%257==y for x,y in R),t))
        print(best,len(R)); s=best[1]
    a1.append(s)
p=65537;R=c[1]['rows'];a2=None
for C in itertools.combinations(range(18),7):
    t=solve([[pow(R[i][0],k,p) for k in range(7)] for i in C],[R[i][1] for i in C],p)
    bad=[i for i,(x,y) in enumerate(R) if sum(a*pow(x,k,p) for k,a in enumerate(t))%p!=y]
    if len(bad)<=5: a2=[t,bad];break
m,r=c[2]['moduli'],c[2]['residues'];x=0;N=1
for mi,ri in zip(m,r):
    while x%mi!=ri:x+=N
    N*=mi
e=c[3]['elements'];S=[list(C) for C in itertools.combinations(range(12),6) if all(sum(pow(e[i],k,257) for i in C)%257==v for k,v in enumerate(c[3]['moments_1_to_6'],1))]
ans=[a1,a2,x,S[0]]
tok=hashlib.sha256(json.dumps(ans,separators=(',',':')).encode()).hexdigest()
salt=bytes.fromhex(D['notebook']['salt'])
def dec(n,prev):
    pg=D['notebook']['pages'][n-1];b=base64.b64decode(pg['body']);k=hashlib.sha256(prev.encode()+salt).digest()
    ks=b''.join(hmac.new(k,struct.pack('>HI',n,i),'sha256').digest() for i in range(len(b)//32+1))
    try: o=zlib.decompress(bytes(a^b for a,b in zip(b,ks)))
    except zlib.error: return None
    assert hashlib.sha256(o).hexdigest()==pg['sha256'];return o
if __name__=='__main__':
    o=dec(1,tok);print(o and o.decode())
