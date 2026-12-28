import sqlite3,json,zlib,hashlib,itertools,collections,bz2,lzma,random,struct,traceback,hmac
c=sqlite3.connect('file:c.bin?mode=ro&immutable=1',uri=True)
D=json.loads(c.execute('select value from directory').fetchone()[0]); C=collections.Counter
crc=zlib.crc32; sha=lambda b:hashlib.sha256(b).digest(); X=lambda a,b:bytes(x^y for x,y in zip(a,b)); be=lambda b:int.from_bytes(b,'big')
def mul(x,y):
    r=0
    while y:
        if y&1:r^=x
        x=(x<<1)^(0x11b if x&128 else 0);y>>=1
    return r
def ginv(a):
    r=1
    for _ in range(254): r=mul(r,a)
    return r
def gray(x):
    y=0
    while x: y^=x;x>>=1
    return y
def p257(pts):
    n=8;A=[[pow(x,k,257) for k in range(n)]+[y] for x,y in pts]
    for i in range(n):
        p=next(r for r in range(i,n) if A[r][i]);A[i],A[p]=A[p],A[i];q=pow(A[i][i],-1,257);A[i]=[v*q%257 for v in A[i]]
        for r in range(n):
            if r!=i and A[r][i]: f=A[r][i];A[r]=[(u-f*v)%257 for u,v in zip(A[r],A[i])]
    return [r[n] for r in A]
def affine(pr,w):
    # pr: (src,dst) bytes; solve dst=M src+b over GF256
    A=[[*s,1]+list(d) for s,d in pr];n=w+1
    for i in range(n):
        p=next(r for r in range(i,len(A)) if A[r][i]);A[i],A[p]=A[p],A[i];q=ginv(A[i][i]);A[i]=[mul(q,v) for v in A[i]]
        for r in range(len(A)):
            if r!=i and A[r][i]: f=A[r][i];A[r]=[u^mul(f,v) for u,v in zip(A[r],A[i])]
    assert all(not any(r) for r in A[n:])
    def f(s):
        o=[0]*w
        for v,row in zip([*s,1],A):
            for k in range(w): o[k]^=mul(v,row[n+k])
        return bytes(o)
    return f
def permxor(pr,w):
    out=[]
    for i in range(w): (m,n),j=max(((C(p[i]^l[j] for l,p in pr).most_common(1)[0]),j) for j in range(w)) if 0 else max((((lambda t:(t[1],t[0]))(C(p[i]^l[j] for l,p in pr).most_common(1)[0])),j) for j in range(w)); out.append((j,n))
    def inv(p):
        o=bytearray(w)
        for i,(j,m) in enumerate(out): o[j]=p[i]^m
        return bytes(o)
    return inv
def lin(pr,M):
    b=(0,)
    for (l,t),(m,u) in itertools.combinations(pr,2):
        if (l-m)%M: a=(t-u)*pow(l-m,-1,M)%M;q=(t-a*l)%M;b=max(b,(sum((a*x+q)%M==y for x,y in pr),a,q))
    return b[1:]
def solve(lab,k,R):
    S=collections.defaultdict(list)
    for s,p,b,_,x in R: S[s].append((p,b,x))
    one=lambda:b''.join(S[s][0][1] for s in sorted(S))
    if lab=='Mixed compression journal':
        o=b''
        for s in sorted(S):
            b=S[s][0][1]
            for f in(zlib.decompress,bz2.decompress,lzma.decompress):
                try: d=f(b[8:])
                except Exception: continue
                if sha(d)[:8]==b[:8]: o+=d;break
            else: raise Exception(s)
        return o
    if lab=='Circular offset window':
        b=one()
        for n in range(5,21):
            for r in(b[n:],b[:-n]):
                if crc(r)==k['expected_crc']: return r
    if lab=='Torn-byte checks':
        o=b''
        for s in sorted(S):
            b=S[s][0][1];n=b[0];g=b[1:1+n];w=be(b[1+n:5+n]);d=bytearray(b[5+n:])
            for v in itertools.product(range(256),repeat=n):
                for i,x in zip(g,v): d[i]=x
                if crc(d)==w: break
            else: raise Exception
            o+=d
        return o
    if lab=='Double-erasure stripes':
        o=b''
        for s in sorted(S):
            d={p:b[0] for p,b,_ in S[s]};i,j=[q for q in range(9) if q not in d];P=d[9];Q=d[10]
            for q in range(9):
                if q in d: P^=d[q];Q^=mul(q+1,d[q])
            # di^dj=P,(i+1)di^(j+1)dj=Q
            d[i]=mul(Q^mul(j+1,P),ginv((i+1)^(j+1)));d[j]=P^d[i];o+=bytes(d[q] for q in range(9))
        return o
    if lab=='Rolled word bus':
        rl=lambda x,r:((x<<r)|(x>>(32-r)))&0xffffffff
        for r in range(32):
            m={rl(l,r)^p for l,p in k['probes']}
            if len(m)==1:
                m=m.pop();return b''.join(rl(int.from_bytes(S[s][0][1],'little')^m,(32-r)%32).to_bytes(4,'big') for s in sorted(S))
    if lab=='Extension-field read controller':
        f=affine([(bytes.fromhex(p),bytes.fromhex(l)) for l,p in k['probes']],4);return b''.join(f(S[s][0][1]) for s in sorted(S))
    if lab=='Cyclic transform pages':
        def ib(i,L,sent):
            n=len(L);T=sorted(range(n),key=lambda q:(L[q],q));o=[];q=i
            for _ in range(n): q=T[q];o.append(L[q])
            assert o[-1]==sent;return bytes(o[:-1])
        return b''.join(ib(b[1],b[2:],b[0]) for b in(S[s][0][1] for s in sorted(S)))
    if lab=='Detached lanes':
        f=permxor([(bytes.fromhex(a),bytes.fromhex(b)) for a,b in k['samples']],9);L=[S[s][0][1] for s in range(9)];return b''.join(f(bytes(x)) for x in zip(*L))
    if lab=='Page generation manifest':
        return b''.join(next(b for _,b,_ in S[i] if sha(b).hex()==h) for i,h in enumerate(k['leaf_sha256']))
    if lab=='Escaped run table':
        b=one();o=b'';i=0
        while i<len(b):
            if b[i]==255:
                if b[i+1]==0:o+=b'\xff'
                else:o+=bytes([b[i+2]])*b[i+1]
                i+=2 if b[i+1]==0 and rl0 else 3
            else:o+=b[i:i+1];i+=1
        return o
    if lab=='Anonymous overlapping fragments':
        W=[b for *_,b,_,_ in R];pre=bytes.fromhex(k['first_prefix']);st=[b for b in W if b.startswith(pre)]
        while st:
            v=st.pop()
            if sha(v).hex()==k['full_sha256']: return v
            if len(v)<192: st+=[v+b[12:] for b in W if b[:12]==v[-12:]]
    if lab=='Corrected nibble wire':
        cal=k['calibration'];m=[]
        for i in range(7):
            m.append(next((j,x) for j in range(7) for x in(0,1) if all((p>>i&1)==((l>>j&1)^x) for l,p in cal)))
        o=[]
        for p in one():
            l=0
            for i,(j,x) in enumerate(m): l|=((p>>i&1)^x)<<j
            B=[0]+[l>>q&1 for q in range(7)];y=0
            for q in range(1,8): y^=q*B[q]
            if y:B[y]^=1
            o.append(B[3]<<3|B[5]<<2|B[6]<<1|B[7])
        return bytes(a<<4|b for a,b in zip(o[::2],o[1::2]))
    if lab=='Overlapped residual strips':
        o=b''
        for s in sorted(S):
            d={p:b for p,b,_ in S[s]};B=X(d[1],d[2]);o+=X(d[0],B)+B+d[2]
        return o
    if lab=='Scrambled sector addresses':
        a,b=lin(k['probes'],101);return b''.join(S[(a*i+b)%101][0][1] for i in range(len(S)))
    if lab=='Prime-field coded sectors':
        return b''.join(bytes(p257([(p,be(b)) for p,b,_ in S[s][:8]])) for s in sorted(S))
    if lab=='Corrupted field-coded sectors':
        o=b''
        for s in sorted(S):
            P=[(p,be(b)) for p,b,_ in S[s]]
            while 1:
                q=p257(random.sample(P,8))
                if max(q)<256 and sum(sum(v*pow(x,i,257) for i,v in enumerate(q))%257==y for x,y in P)>=len(P)-5: break
            o+=bytes(q)
        return o
    if lab=='Escaped frames':
        F={}
        for f in one().split(b'\x7e'):
            d=bytearray();i=0
            while i<len(f):
                if f[i]==0x7d and i+1<len(f): d.append(f[i+1]^32);i+=2
                else:d.append(f[i]);i+=1
            if len(d)>7 and len(d)==d[2]+7 and crc(d[:-4])==be(d[-4:]):F[be(d[:2])]=bytes(d[3:-4])
        o=bytearray(192)
        for a,b in F.items():o[a:a+len(b)]=b
        assert sum(map(len,F.values()))>=192;return bytes(o)
    if lab=='Linked page allocation':
        st=[(k['start'],0,b'',())]
        while st:
            s,pv,o,seen=st.pop()
            if s==0:
                if len(o)==192:yield_.append(o)
                continue
            if s in seen: continue
            for _,b,_ in S.get(s,[]):
                p,n,l=struct.unpack('>IIH',b[:10])
                if p==pv: st.append((n,s,o+b[10:10+l],seen+(s,)))
        return next(o for o in yield_ if crc(o[:-4])==be(o[-4:]))
    if lab=='Torn Merkle tree':
        for v in itertools.product(*([b for _,b,_ in S[s]] for s in sorted(S))):
            h=[sha(b) for b in v]
            while len(h)>1:
                if len(h)&1:h.append(h[-1])
                h=[sha(a+b) for a,b in zip(h[::2],h[1::2])]
            if h[0].hex()==k['root']: return b''.join(v)
    if lab=='Local-clock journal':
        p=k['p'];ev=[]
        for ch in S:
            pr=[(u,t) for q,u,t in k['probes'] if q==ch];s,a,b=max((sum((a*u+b)%p==t for u,t in pr),a,b) for a in range(2,30) for b in {(t-a*u)%p for u,t in pr})
            for t,bd,_ in S[ch]:
                u=(t-b)*pow(a,-1,p)%p;assert 10000<=u<20000,(ch,u,s);ev.append((u,bd))
        ev.sort();return b''.join(b for _,b in ev)
    if lab=='Stuffed transition samples':
        b=one();pv=k['initial'];bits=[];n=0
        for x in b:
            v=int(x==pv);pv=x
            if n==5: n=0;assert v==0;continue
            bits.append(v);n=n+1 if v else 0
        return bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,1536,8))
    if lab=='Gray-coded sector bus':
        return b''.join(bytes(gray(v>>4)<<4|gray(v&15) for v in S[s][0][1]) for s in sorted(S,key=gray))
    if lab=='Physical bus cache':
        f=permxor([(bytes.fromhex(a),bytes.fromhex(b)) for a,b in k['calibration']],8);return b''.join(f(S[s][0][1]) for s in sorted(S))
    if lab=='Back-reference log':
        b=one();o=bytearray();i=0
        while i<len(b):
            if b[i]==0:o.append(b[i+1]);i+=2
            else:
                for _ in range(b[i+2]):o.append(o[-b[i+1]])
                i+=3
        return bytes(o)
    if lab=='Checkpoint patch log':
        o=bytearray.fromhex(k['initial']);sv={}
        for s in sorted(S):
            q=json.loads(S[s][0][1])
            if q[0]=='save':sv[q[1]]=bytes(o)
            elif q[0]=='restore':o=bytearray(sv[q[1]])
            else:
                for i,x in enumerate(bytes.fromhex(q[2])):o[q[1]+i]^=x
        return bytes(o)
    if lab=='Overlapping torn replicas':
        o=bytearray(192)
        for s in S:
            for _,b,_ in S[s]:o[s:s+len(b)]=b
        return bytes(o)
    if lab=='Periodic export bias':
        pr=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in k['probes']]
        bi=[C((q[i]-p[i])&255 for p,q in pr for i in range(r,len(p),13)).most_common(1)[0][0] for r in range(13)]
        return b''.join(bytes((v-bi[i%13])&255 for i,v in enumerate(S[s][0][1])) for s in sorted(S))
    if lab=='Canonical entropy page':
        b=one();bits=''.join(f'{v:08b}' for v in b)[:k['bits']];code=0;pl=0;T={}
        for s,l in sorted(k['lengths'],key=lambda t:(t[1],t[0])):
            code<<=l-pl;pl=l;T[f'{code:0{l}b}']=s;code+=1
        o=[];w=''
        for ch in bits:
            w+=ch
            if w in T:o.append(T[w]);w=''
        assert not w;return bytes(o)
    if lab=='Torn mirror deltas':
        o=b''
        for s in sorted(S):
            d={p:b for p,b,_ in S[s]};o+=next(v for v in(X(d[0],d[1]),X(d[0],d[2])) if crc(v)==k['page_crc'][s])
        return o
    if lab=='Adaptive dictionary volume':
        d=[None]*256
        for s,i in k['reset_probes']:d[i]=s
        ho=[i for i in range(256) if d[i] is None];ms=[s for s in range(256) if s not in d];print('  mtf missing',len(ho));b=one()
        for pm in itertools.permutations(ms):
            t=d[:]
            for i,s in zip(ho,pm):t[i]=s
            o=[]
            for i in b:s=t.pop(i);t.insert(0,s);o.append(s)
            o=bytes(o)
            if crc(o[:188])==be(o[188:192]): return o
    if lab=='Cross-check pages':
        o=b''
        for s in sorted(S):
            d={p:b for p,b,_ in S[s]}
            for y in range(8):
                m=[x for x in range(8) if y*8+x not in d];v=d[64][y]
                for x in range(8):
                    if x not in m:v^=d[y*8+x][0]
                assert len(m)==1;d[y*8+m[0]]=bytes([v])
            o+=b''.join(d[i] for i in range(64))
        return o
    if lab=='Permuted parity tags':
        G={}
        for s in S:
            _,b,x=S[s][0]
            for i in range(len(S)):
                q=bytes(v^((i*17+j*3)&255) for j,v in enumerate(b[::-1]))
                if crc(q)==x:G[i]=q
        return b''.join(G[i] for i in range(len(S)))
B={};rl0=False
for oid,lab,card in c.execute('select * from catalog').fetchall():
    k=json.loads(card);R=[r for r in c.execute('select slot,part,body,crc,aux from fragments where oid=?',(oid,)) if lab=='Permuted parity tags' or crc(r[2])==r[3]]
    try:
        for rl0 in (False,True):
            yield_=[];o=(solve(lab,k,R) or b'')[:192]
            if len(o)==192 and o[:4]==b'RBL7' and crc(o[:188])==be(o[188:]): break
        good=len(o)==192 and o[:4]==b'RBL7' and crc(o[:188])==be(o[188:])
        print('OK ' if good else 'BAD',oid,lab,'' if good else (len(o),o[:24].hex()))
        if good:B[oid]=o
    except Exception as e: print('ERR',oid,lab,repr(e),traceback.extract_tb(e.__traceback__)[-1].lineno)
seq=[];n=D['entry'];sh=[]
while n in B and n not in seq:
    o=B[n];seq.append(n);assert be(o[4:6])==len(sh),(n,be(o[4:6]));l=o[18];sh.append(o[19:19+l]);n=o[6:18].hex()
print('chain',len(seq),'next',n,'lens',{len(s) for s in sh})
if len(sh)==D['objects']:
    t=sh[0]
    for s in sh[1:]:t=X(t,s)
    print('TOKEN',t)
    a=sqlite3.connect('file:a.db?mode=ro&immutable=1',uri=True);d,b=a.execute('select description,data from sealed_evidence').fetchone();d=json.loads(d)
    K=sha(t);nn=bytes.fromhex(d['nonce']);st=b''.join(hmac.new(K,nn+i.to_bytes(4,'big'),'sha256').digest() for i in range(len(b)//32+1))
    o=zlib.decompress(X(b,st));print(len(o),sha(o).hex()==d['sha256']);open('d.db','wb').write(o)