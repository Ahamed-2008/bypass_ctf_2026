import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 13a: Column Cipher (also extracts the Quiet Carrier capture for s13b.py)
import json,hashlib,itertools,base64
import numpy as np
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];blocks=[]
for p,c in J['probes']:
    for i in range(0,len(p),7): blocks.append((p[i:i+7],c[i:i+7]))
ok={}
for i in range(7):
    for j in range(7):
        m={};good=True
        for p,c in blocks:
            if m.setdefault(p[j],c[i])!=c[i]: good=False;break
        if good and len(set(m.values()))==len(m): ok.setdefault(i,[]).append(j)
for perm in itertools.product(*[ok[i] for i in range(7)]):
    if len(set(perm))<7: continue
    S={}
    for p,c in blocks:
        for i in range(7): S[p[perm[i]]]=c[i]
    inv={v:k for k,v in S.items()};t=J['target'];out=''
    for b in range(0,len(t),7):
        blk=[None]*7
        for i in range(7): blk[perm[i]]=inv.get(t[b+i],'?')
        out+=''.join(blk)
    m=out[:J['length']]
    if hashlib.sha256(m.encode()).hexdigest()==J['answer_sha256']: a1=m
o={x['name']:x for x in R[1]['observations']}
np.save(sys.argv[2],np.frombuffer(base64.b64decode(o['capture.i16']['base64']),'<i2').astype(float))
json.dump([a1],open(sys.argv[2]+'.a1.json','w'));print(json.dumps([a1]))
