import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 11: Differential Stream + Quadrature Watermark
import json,base64,struct,zlib,hashlib
import numpy as np
R=json.load(open(sys.argv[1]))
o={x['name']:x for x in R[0]['observations']};card=o['card.json']['json'];good={}
for n,ob in o.items():
    if not n.startswith('blocks'): continue
    b=base64.b64decode(ob['base64'])
    if len(b)<12: continue
    seq,par,ln,crc=struct.unpack('>HIHI',b[:12]);st=b[12:]
    if len(st)!=ln: continue
    k=(par^seq*41)&255;pv=0;pt=bytearray()
    for c in st: v=c^pv^k;pt.append(v);pv=v
    if zlib.crc32(pt)==crc: good[seq]=(par,crc,bytes(pt))
out=b'';prev=0
for s in sorted(good):
    assert good[s][0]==prev;prev=good[s][1];out+=good[s][2]
assert prev==card['terminal_crc'] and hashlib.sha256(out).hexdigest()==card['archive_sha256']
a1=out[256:304].decode()
J=R[1]['observations'][0]['json'];N=J['block_samples'];bins=J['bins']
def sym(x):
    F=np.abs(np.fft.rfft(x))[bins];o=np.argsort(F)[::-1]
    return frozenset([bins[o[0]]]+([bins[o[1]]] if F[o[1]]>0.4*F[o[0]] else []))
P=np.array(J['pilot'],float);mp=dict(zip([sym(P[i*N:(i+1)*N]) for i in range(len(P)//N)],J['alphabet']))
X=np.array(J['target'],float);m=''.join(mp[sym(X[i*N:(i+1)*N])] for i in range(len(X)//N))
assert hashlib.sha256(m.encode()).hexdigest()==J['answer_sha256']
print(json.dumps([a1,m]))
