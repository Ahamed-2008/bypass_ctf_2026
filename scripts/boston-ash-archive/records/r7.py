import json,hashlib,sys;sys.path.insert(0,'.')
from modlib import *
d=json.load(open('rec07_0/card.json'));C=d['calibration'];s,a,b=max((sum((a*x+b)%256==y for x,y in C),a,b) for a in range(1,256,2) for b in range(256));print(s,len(C),a,b)
e=open('rec07_0/capture.bin','rb').read();p=d['initial_feedback'];o=bytearray();ai=pow(a,-1,256)
for y in e:o.append((y-b)*ai%256^p);p=y
o=bytes(o);print(hashlib.sha256(o).hexdigest()==d['archive_sha256'],o[256:304])
d=json.load(open('rec07_1/observations.json'));P=d['p'];X=[x+[1] for x,_ in d['probes']];R=[ransac(X,[y[i] for _,y in d['probes']],P,25) for i in range(6)];print([r[0] for r in R])
m=[]
for t in d['target']:m+=solve([r[1][:6]+[t[i]-r[1][6]] for i,r in enumerate(R)],P)
print(m);w=''.join(map(chr,m)).rstrip('\0');print(w,hashlib.sha256(w.encode()).hexdigest()==d['answer_sha256'])
json.dump([o[256:304].decode(),w],open('ans07.json','w'))