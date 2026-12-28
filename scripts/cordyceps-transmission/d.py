import json,sys,zlib,hashlib,hmac,itertools
from collections import Counter
par=lambda x:bin(x).count('1')&1
def clmul(a,b):
    r=0
    while b:
        if b&1:r^=a
        a<<=1;b>>=1
    return r
def b2B(s): 
    return bytes(int(s[i:i+8],2) for i in range(0,len(s)//8*8,8))
def linear(r):
    k=r['message_bits'];m=r['mode'];out=''
    cb=[]
    for x in range(1<<k):
        if 'generator' in r:c=clmul(x,r['generator'])
        elif 'basis' in r:
            c=0
            for i in range(k):
                if x>>i&1:c^=r['basis'][i]
        elif 'Reed' in m:c=sum((par(x&31&i)^(x>>5&1))<<i for i in range(32))
        elif 'Hamming' in m:
            p=[0]*9
            for i,q in enumerate((3,5,6,7)):p[q]=x>>i&1
            for q in(1,2,4):p[q]=sum(p[j] for j in range(1,8) if j&q and j!=q)&1
            p[8]=sum(p[1:8])&1
            c=sum(p[j]<<(j-1) for j in range(1,9))
        else:raise Exception(m)
        cb.append(c)
    for w in r['words']:
        d=sorted((bin(w^c).count('1'),x) for x,c in enumerate(cb))
        if d[0][0]>r['max_errors'] or d[0][0]==d[1][0]:print('  WARN',m,w,d[:3])
        out+=format(d[0][1],'0%db'%k)
    if r['pad_bits']:out=out[:-r['pad_bits']]
    assert len(out)%8==0,m
    return b2B(out)
def conv(r):
    b=r['bits'];n=len(b)//2;st={0:(0,())}
    for i in range(n):
        ns={}
        for s,(c,p) in st.items():
            for v in((0,1) if i<n-2 else (0,)):
                z=((s<<1)|v)&7;k=(c+(par(z&7)!=b[2*i])+(par(z&5)!=b[2*i+1]),p+(v,))
                if z&3 not in ns or k<ns[z&3]:ns[z&3]=k
        st=ns
    print('  conv cost',st[0][0]);return b2B(''.join(map(str,st[0][1][:-2])))
def rs(r,P=257,K=14):
    pts=r['rows'];n=len(pts);e=(n-K)//2
    # Berlekamp-Welch, with decreasing e
    for e in range(e,-1,-1):
        N=K+e;M=[]
        for x,y in pts:
            M.append([pow(x,i,P) for i in range(N)]+[-y*pow(x,i,P)%P for i in range(e)]+[y*pow(x,e,P)%P])
        c=N+e;piv=[];rr=0
        for col in range(c):
            p=next((i for i in range(rr,n) if M[i][col]),None)
            if p is None:continue
            M[rr],M[p]=M[p],M[rr];iv=pow(M[rr][col],-1,P);M[rr]=[a*iv%P for a in M[rr]]
            for i in range(n):
                if i!=rr and M[i][col]:
                    f=M[i][col];M[i]=[(a-f*b)%P for a,b in zip(M[i],M[rr])]
            piv.append(col);rr+=1
        if any(M[i][c] for i in range(rr,n)):continue
        s=[0]*c
        for i,col in enumerate(piv):s[col]=M[i][c]
        Q=s[:N];E=s[N:]+[1];q=[0]*K
        for i in range(K-1,-1,-1):
            q[i]=Q[i+e]
            for j in range(e+1):Q[i+j]=(Q[i+j]-q[i]*E[j])%P
        if any(Q):continue
        pass
        return bytes(q)
    raise Exception('rs')
def quat(r):
    d=[Counter(w).most_common(1)[0][0] for w in r['words']]
    return bytes(d[i]*64+d[i+1]*16+d[i+2]*4+d[i+3] for i in range(0,len(d),4))
def prod(r):
    o=''
    for t in r['tiles']:
        R=[i for i in range(5) if sum(t[i])&1];C=[j for j in range(5) if sum(t[i][j] for i in range(5))&1]
        if R or C:
            assert len(R)==len(C)==1;t[R[0]][C[0]]^=1
        o+=''.join(str(t[i][j]) for i in range(4) for j in range(4))
    return b2B(o)
def pref(r):
    L=sorted((l,s) for s,l in enumerate(r['lengths']) if l);c=0;pl=L[0][0];D={}
    for i,(l,s) in enumerate(L):
        if i:c=(c+1)<<(l-pl)
        D[format(c,'0%db'%l)]=s;pl=l
    o=[];b=''
    for x in r['bits']:
        b+=x
        if b in D:o.append(D[b]);b=''
    print('  prefix left',repr(b),len(o));return bytes(o[i]*16+o[i+1] for i in range(0,len(o)-1,2))
def punc(r):
    o=[]
    for w in r['rows']:
        s=[x for x in range(256) if all(par(x&w['masks'][i])==v for i,v in w['present'])]
        assert len(s)==1,s;o+=s
    return bytes(o)
def dec(r):
    m=r['mode']
    if 'words' in r and 'message_bits' in r:return linear(r)
    for k,f in(('Convol',conv),('Prime',rs),('Quat',quat),('Product',prod),('Canonical',pref),('Punct',punc)):
        if m.startswith(k):return f(r)
    raise Exception('unknown '+m+' '+r.get('spec',''))
data=open(sys.argv[1],'rb').read()
for layer in range(50):
    i=data.find(b'{"')
    print('LAYER',layer,len(data),'head',data[:16],'json at',i)
    if i<0 or i>64:break
    try:j,e=json.JSONDecoder().raw_decode(data[i:].decode('latin1'))
    except Exception as x:print(x);break
    print({k:v for k,v in j.items() if k!='records'})
    if 'records' not in j:break
    tok=b''
    for r in j['records']:
        b=dec(r);print(' ',r['mode'],b.hex());tok+=b
    a=j['archive'];key=hashlib.sha256(tok.hex().encode()).digest()
    ok=False
    for off in range(0,9):
        ct=data[i+e+off:]
        ks=b''.join(hmac.new(key,bytes.fromhex(a['nonce'])+c.to_bytes(4,'big'),hashlib.sha256).digest() for c in range(len(ct)//32+1))
        pt=bytes(x^y for x,y in zip(ct,ks))
        try:o=zlib.decompressobj().decompress(pt)
        except zlib.error:continue
        if hashlib.sha256(o).hexdigest()==a['sha256']:ok=True;break
    print('ok',ok,'off',off,'tail')
    if not ok:break
    data=o;open('layer%d.bin'%(layer+1),'wb').write(o)
