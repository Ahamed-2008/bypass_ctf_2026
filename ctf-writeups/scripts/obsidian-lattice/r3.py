import json,zlib,hashlib,collections
def ed(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1):q.append(min(p[j]+1,q[-1]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1]
d=json.load(open('rec03_0/inscriptions.json'));O=[]
for r in sorted(d['records'],key=lambda r:r['index']):
    s=set()
    for c in r['copies']:
        if len(c)==24: B={c[:i]+c[i+1:] for i in range(24)};break
    else:B={c[:i]+x+c[i:] for c in r['copies'][:1] for i in range(23) for x in d['alphabet']}
    for b in B:
        for i in range(23):
            for x in d['alphabet']:
                z=b[:i]+x+b[i+1:]
                if zlib.crc32(z.encode())==r['crc32'] and all(ed(z,c)<=2 for c in r['copies']):s.add(z)
    print(r['index'],s);O.append(s.pop())
d=json.load(open('rec03_1/card.json'));P=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in d['calibration']];M=[]
for i in range(8):
    M.append(max((collections.Counter(p[i]^l[j] for l,p in P).most_common(1)[0][::-1]+(j,) for j in range(8)),key=lambda t:t[1]))
print(M);L=[open(f'rec03_1/{i}.bin','rb').read() for i in range(8)];o=bytearray(8*len(L[0]))
for i,(m,_,j) in enumerate(M):
    for w,v in enumerate(L[i]):o[8*w+j]=v^m
o=bytes(o[:d['size']]);print(hashlib.sha256(o).hexdigest()==d['archive_sha256'],o[:400])
json.dump([''.join(O),o[256:304].decode()],open('ans03.json','w'))