import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 6: Chirp Alphabet + Reordered Alphabet
import json,hashlib,base64,zlib
import numpy as np
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];al=J['alphabet']
def tmpl(k,L):
    n=np.arange(L);return np.exp(2j*np.pi*(14*n/L+k*n*n/(2*L*L)))   # slope normalised to actual length
def sc(x,k): return abs(np.vdot(tmpl(k,79),x[:79]))
P=np.array(J['pilot'],float);X=np.array(J['recording'],float)
ks=[max(range(-16,17),key=lambda k:sc(P[i*79:],k)) for i in range(32)];inv=dict(zip(ks,al))
m=''.join(inv[max(ks,key=lambda k:sc(X[i*79:],k))] for i in range(len(X)//79))
assert hashlib.sha256(m.encode()).hexdigest()==J['answer_sha256']
C={x['name']:x['json'] for x in R[1]['observations']};K=C['card.json'];mp={}
for e in K['examples']:
    s=base64.b32encode(bytes.fromhex(e['raw'])).decode().rstrip('=')
    for a,b in zip(s,e['encoded']): assert mp.setdefault(b,a)==a
recs={r['order']:r['content'] for r in C['records.json'] if zlib.crc32(r['content'].encode())==r['crc32']}
t=''.join(mp[c] for c in ''.join(recs[i] for i in sorted(recs)))
raw=base64.b32decode(t+'='*(-len(t)%8));assert hashlib.sha256(raw).hexdigest()==K['archive_sha256']
print(json.dumps([m,raw[256:304].decode()]))
