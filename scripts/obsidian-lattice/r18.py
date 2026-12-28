import json,sys,glob,struct,zlib,hashlib,collections;sys.path.insert(0,'.')
from modlib import gf2solve
d=json.load(open('rec18_0/parity-card.json'));n=169;rows=[1<<int(k)|v<<n for k,v in d['known'].items()]
key=[k for k in d if k not in('width','known') and isinstance(d[k],list)];assert len(key)==1,key
for r in d[key[0]]:
    if isinstance(r,dict):
        c=next(v for v in r.values() if isinstance(v,list));p=next(v for v in r.values() if isinstance(v,int))
    else:c,p=r
    m=0
    for i in c:m^=1<<i
    rows.append(m|p<<n)
x=gf2solve(rows,n);A=''.join(str(x>>i&1) for i in range(n));print(A,hex(zlib.crc32(A.encode())),[v for k,v in d.items() if 'crc' in k])
W=json.load(open('rec18_1/codec-calibration.json'));T=[None]*95
for w in W['witnesses']:T[w['index']]=collections.Counter(w['observations']).most_common(1)[0][0]
print('perm',sorted(T)==W['possible_characters'])
card=json.load(open('rec18_1/archive-card.json'));G=set()
for f in sorted(glob.glob('rec18_1/*.dat')):
    b=open(f,'rb').read();c,L,pt=struct.unpack('>IHB',b[:7]);z=b[7:]
    if len(z)%2 or any(v==0 for v in z[::2]) or any(v>94 for v in z[1::2]):continue
    t=list(T);o=[]
    for k,i in zip(z[::2],z[1::2]):
        for _ in range(k):v=t.pop(i);t.insert(0,v);o.append(v)
    if len(o)!=L:continue
    # inverse BWT
    nx=sorted(range(L),key=lambda i:(o[i],i))
    for r in range(L):
        s=[];q=r
        for _ in range(L):q=nx[q];s.append(o[q])
        s=bytes(s)
        if zlib.crc32(s)==c:G.add((int(s[:2]),pt,c,s));break
N=card['parts'];print(len(G),collections.Counter(g[0] for g in G));S=[]
def go(i,p,ch):
    if i==N:
        if p==card['terminal_crc32']:
            for lab,q in(('msg',b''.join(c[3:] for c in ch)),('full',b''.join(ch))):
                if hashlib.sha256(q).hexdigest()==card['archive_sha256']:S.append((lab,b''.join(c[3:] for c in ch)))
        return
    for g in G:
        if g[0]==i and g[1]==p&255:go(i+1,g[2],ch+[g[3]])
go(0,0,[]);print(len(S),S[:1])
json.dump([A,S[0][1].decode()],open('ans18.json','w'))