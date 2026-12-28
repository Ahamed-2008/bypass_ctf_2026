import json,base64,hashlib,zlib,struct,collections,sys;sys.path.insert(0,'.')
from modlib import *
d=json.load(open('rec15_0/observations.json'));b=base64.b64decode(d['image']);G={};i=0
while (i:=b.find(b'\x9dSR',i))>=0:
    try:
        L=b[i+25];e=i+26+L
        if zlib.crc32(b[i+3:e+16])==struct.unpack('>I',b[e+16:e+20])[0] and hashlib.sha256(b[i+3:e]).digest()[:16]==b[e:e+16]:G[b[e:e+16]]=(struct.unpack('>H',b[i+3:i+5])[0],b[i+9:i+25],b[i+26:e])
        elif zlib.crc32(b[i:e+16])==struct.unpack('>I',b[e+16:e+20])[0]:print('alt crc')
    except Exception:pass
    i+=1
t=bytes.fromhex(d['terminal']);o=[]
while t in G:o.append(G[t]);t=G[t][1]
o=o[::-1];print(len(G),[x[0] for x in o],t.hex());A=b''.join(x[2] for x in o).decode();print(A,hashlib.sha256(A.encode()).hexdigest()==d['answer_sha256'])
d=json.load(open('rec15_1/observations.json'));X=dict(d['lane_calibration']);P=d['p'];S=collections.defaultdict(list)
for s,l,y in d['packets']:S[s].append((X[l],y))
B=''.join(''.join(map(chr,solve([[pow(x,k,P) for k in range(6)]+[y] for x,y in S[s]],P))) for s in sorted(S));
for w in(B,B.rstrip('\0')):print(repr(w),hashlib.sha256(w.encode()).hexdigest()==d['answer_sha256'])
json.dump([A,B.rstrip('\0')],open('ans15.json','w'))