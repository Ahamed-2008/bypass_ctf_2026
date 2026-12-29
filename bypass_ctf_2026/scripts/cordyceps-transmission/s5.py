import json,hashlib
o=json.load(open('r5.json'))['cryptograms']
d=o[0]['observations'][0]['json'];P=d['p'];E=[]
T={};v=1
for i in range(P-1):T[v]=i;v=v*3%P
ks=[T[y] for g,y in d['calibration']]
A=''.join(chr(pow(c,pow(ks[j%8],-1,P-1),P)) for j,c in enumerate(d['target']))
print(A,hashlib.sha256(A.encode()).hexdigest()==d['answer_sha256'])
d=o[1]['observations'][0]['json'];mp=[max((sum((x>>p&1)^(y>>q&1)^m^1 for x,y in d['probes']),p,m) for p in range(32) for m in(0,1)) for q in range(32)]
print(sorted(m[1] for m in mp)==list(range(32)))
B=b''.join(sum(((w>>q&1)^m)<<p for q,(_,p,m) in enumerate(mp)).to_bytes(4,'little') for w in d['target'])
print(B,hashlib.sha256(B).hexdigest()==d['answer_sha256'])
open('a5.txt','w').write(A+'\n'+B.decode())
