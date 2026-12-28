import json,hashlib,zlib,collections,itertools
d=json.load(open('rec10_0/observations.json'));D={k:bytes.fromhex(v) for k,v in d['initial'].items()};C={}
for r in sorted(d['journal']):
    k=r[1]
    if k=='checkpoint':C[r[2]]=dict(D)
    elif k=='rollback':D=dict(C[r[2]])
    elif k=='rename':D[r[3]]=D.pop(r[2])
    else:
        b=bytearray(D[r[2]])
        for i,x in enumerate(bytes.fromhex(r[4])):b[r[3]+i]^=x
        D[r[2]]=bytes(b)
A1=D[d['target']].hex();print(A1,hashlib.sha256(A1.encode()).hexdigest()==d['answer_sha256'])
d=json.load(open('rec10_1/observations.json'));G=collections.defaultdict(list)
for s,k,p,b,c in d['rows']:G[s,k,p,c].append(b)
o=''
for (s,k,p,c),R in sorted(G.items()):
    op=[[v for v,_ in collections.Counter(x).most_common()] for x in zip(*R)]
    for w in itertools.product(*op):
        q=p;t=bytearray()
        for v in w:q=v^q^k;t.append(q)
        if zlib.crc32(t)==c:break
    else:print('fail',s)
    o+=t.decode('latin1')
print(o,hashlib.sha256(o.encode()).hexdigest()==d['answer_sha256'])
json.dump([A1,o],open('ans10.json','w'))