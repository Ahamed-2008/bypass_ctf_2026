import sqlite3,json,zlib,hashlib,itertools,collections
c=sqlite3.connect('file:b.db?mode=ro&immutable=1',uri=True)
j=json.loads(c.execute('select value from configuration').fetchone()[0]); M=j['modulus']
ap=c.execute('select * from calibration').fetchall(); best=(0,)
for (l1,t1),(l2,t2) in itertools.combinations(ap,2):
    if (l1-l2)%M==0: continue
    a=(t1-t2)*pow(l1-l2,-1,M)%M; b=(t1-a*l1)%M
    best=max(best,(sum((a*l+b)%M==t for l,t in ap),a,b))
print(best); _,a,b=best
J=collections.defaultdict(lambda:collections.defaultdict(list)); bad=0
for p,r,pa,re,pl,ck in c.execute('select * from journal'):
    if zlib.crc32(pl)!=ck: bad+=1; continue
    J[p][re].append((r,pa,pl))
def rest(p,d,depth=0):
    if depth>20: return None
    for r,pa,pl in J[p][d]:
        if r==0: pg=pl if pa==bytes(12) else None
        else:
            q=rest(p,pa,depth+1); pg=q and bytes(x^y for x,y in zip(q,pl))
        if pg and hashlib.sha256(pg).digest()[:12]==d: return pg
R={};F=[]
for p,e in c.execute('select * from page_map').fetchall():
    g=rest(p,e); l=(p-b)*pow(a,-1,M)%M
    if g: R[l]=g
    else: F.append((l,p,[(k.hex()[:8],[(r,x.hex()[:8]) for r,x,_ in v]) for k,v in J[p].items()]))
print('bad crc',bad,'ok',len(R),'fail',F, 'idx',min(R),max(R))
z=b''.join(R[k] for k in sorted(R))[:j['length']]
print(hashlib.sha256(z).hexdigest()==j['volume_sha256'])
o=zlib.decompress(z); print(len(o),o[:200],hashlib.sha256(o).hexdigest()==j['volume_sha256']); open('c.bin','wb').write(o)