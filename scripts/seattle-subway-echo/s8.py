import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 8: Binary Lattice + Textile Codec
import json,random,base64,zlib,hashlib,collections,struct
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];W=J['width'];T=J['traces']
def gf2solve(rows,n):
    piv={}
    for r,v in rows:
        for c in sorted(piv,reverse=True):
            if r>>c&1: r^=piv[c][0];v^=piv[c][1]
        if r:
            c=r.bit_length()-1
            for c2 in piv:
                if piv[c2][0]>>c&1: piv[c2]=(piv[c2][0]^r,piv[c2][1]^v)
            piv[c]=(r,v)
    return None if len(piv)<n else sum(piv[c][1]<<c for c in piv)
par=lambda z:bin(z).count('1')&1;M=[]
for j in range(W):
    while True:
        S=random.sample(T,W+1);s=gf2solve([(x|1<<W,(y>>j)&1) for x,y in S],W+1)
        if s is not None and sum(par(s&(x|1<<W))!=(y>>j)&1 for x,y in T)<=J['max_faults_per_output_bit']: M.append(s);break
a1=','.join('%05x'%gf2solve([(M[j]&((1<<W)-1),((y>>j)&1)^(M[j]>>W&1)) for j in range(W)],W) for y in J['capture'])
o={x['name']:x for x in R[1]['observations']};cal=o['codec-calibration.json']['json'];card=o['archive-card.json']['json']
tab=[None]*len(cal['possible_characters'])
for w in cal['witnesses']: tab[w['index']]=collections.Counter(w['observations']).most_common(1)[0][0]
def ibwt(L,p):
    n=len(L);order=sorted(range(n),key=lambda i:(L[i],i));r=[];i=p
    for _ in range(n): i=order[i];r.append(L[i])
    return bytes(r)
blocks={}
for name,ob in o.items():
    if not name.startswith('weaves'): continue
    b=base64.b64decode(ob['base64']);crc,size,ptag=struct.unpack('>IHB',b[:7]);rs=b[7:]
    if len(rs)%2: continue
    idx=[]
    for i in range(0,len(rs),2):
        if rs[i]==0: idx=None;break
        idx+=[rs[i+1]]*rs[i]
    if idx is None or len(idx)!=size or max(idx)>=len(tab): continue
    t=list(tab);L=[]
    for k in idx: c=t.pop(k);L.append(c);t.insert(0,c)
    for p in range(size):
        pt=ibwt(L,p)
        if zlib.crc32(pt)==crc and pt[2:3]==b'|' and pt[:2].isdigit(): blocks.setdefault(int(pt[:2]),set()).add((pt,ptag,crc))
seq=[sorted(blocks[i])[0] for i in range(card['parts'])]
for i in range(1,len(seq)): assert seq[i][1]==seq[i-1][2]&255
assert seq[-1][2]==card['terminal_crc32']
a2=''.join(s[0][3:].decode() for s in seq);assert hashlib.sha256(a2.encode()).hexdigest()==card['archive_sha256']
print(json.dumps([a1,a2]))
