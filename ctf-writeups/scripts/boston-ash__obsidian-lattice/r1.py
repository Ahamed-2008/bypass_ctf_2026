import json,collections,zlib,hashlib,itertools,struct
C=collections.Counter
d=json.load(open('rec01_0/phase-mesh.json'));p=d['modulus'];D={}
for r in d['readings']:D[r['a'],r['b']]=r['delta'];D[r['b'],r['a']]=-r['delta']%p
N=d['nodes'];a0,v0=d['anchor'];ph={a0:v0}
for n in N:
    if n!=a0: ph[n]=C([(v0+D[a0,n])%p]+[(v0+D[a0,m]+D[m,n])%p for m in N if m not in(a0,n)]).most_common(1)[0][0]
for _ in range(9): ph={n:(v0 if n==a0 else C((ph[m]+D[m,n])%p for m in N if m!=n).most_common(1)[0][0]) for n in N}
bad=sorted(r['id'] for r in d['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p);print('faults',len(bad),d['faults'])
A1=','.join(str(ph[n]) for n in N)+'|'+','.join(bad)
q=json.load(open('rec01_1/observations.json'));F=collections.defaultdict(lambda:collections.defaultdict(set))
for h in q['pages']:
    b=bytes.fromhex(h)
    if len(b)>=10 and zlib.crc32(b[:-4])==struct.unpack('<I',b[-4:])[0]: F[b[:4],b[5]][b[4]].add(b[6:-4])
G={}
for (i,n),fr in F.items():
    if len(fr)==n or all(x in fr for x in range(n)):
        for v in itertools.product(*(fr[x] for x in range(n))):
            z=b''.join(v)
            if len(z)==38 and zlib.crc32(z[:-4])==struct.unpack('<I',z[-4:])[0] and hashlib.blake2s(z[:22],digest_size=12).digest()==z[22:34]: G[z[22:34]]=(struct.unpack('<H',z[:2])[0],z[2:14],z[14:22])
t=next((bytes.fromhex(v) for k,v in q.items() if k!='pages' and isinstance(v,str)),None);o=[]
print('frames',len(G),'term',t)
while t in G:o.append(G[t]);t=G[t][1]
print([x[0] for x in o[::-1]],t);A2=b''.join(x[2] for x in o[::-1]).decode();print(A1[:80],A2)
json.dump([A1,A2],open('ans01.json','w'))