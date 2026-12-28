import json,glob,struct,zlib,hashlib
d=json.load(open('rec13_0/card.json'));G={}
for f in glob.glob('rec13_0/*.dat'):
    b=open(f,'rb').read();s,p,l,c=struct.unpack('>HIHI',b[:12]);z=b[12:]
    if len(z)!=l:continue
    q=0;o=bytearray()
    for v in z:q=v^q^((p^(s*41))&255);o.append(q)
    if zlib.crc32(o)==c:G[s,p]=(c,bytes(o))
s=p=0;o=b''
while (s,p) in G:p,b=G[s,p];o+=b;s+=1
print(s,p==d['terminal_crc'],hashlib.sha256(o).hexdigest()==d['archive_sha256'],o[256:304])
d=json.load(open('rec13_1/observations.json'));f={a:b for _,a,b in d['probes']};inv={v:k for k,v in f.items()}
a=','.join(str(inv[t]) for t in d['target']);print(a,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256'])
json.dump([o[256:304].decode(),a],open('ans13.json','w'))