import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Layer 1: calibrate H from isolated impulses, exact deconvolution, readout token, decrypt bDAT
import json,struct,hashlib,hmac,zlib
from a import chunks
from fractions import Fraction as F
b=open(sys.argv[1],'rb').read();out=sys.argv[2]
c=dict(chunks(b));cfg=json.loads(c[b'bCFG'].rstrip(b'\0'));cap=cfg['capture'];a=cfg['archive']
d=c[b'data'];v=struct.unpack('<%dh'%(len(d)//2),d);y=list(zip(v[::2],v[1::2]))
tok=b''
for s in sorted(cap['segments'],key=lambda s:s['segment']):
    q=y[s['start_frame']:s['start_frame']+s['frames']]
    imp={src:(t,amp) for t,src,amp in s['calibration_impulses']}
    H=[[[F(q[imp[j][0]+k][i],imp[j][1]) for j in (0,1)] for i in (0,1)] for k in range(14)]
    (p,r),(t_,u)=H[0];det=p*u-r*t_
    x=[]
    for t in range(len(q)):
        e=[q[t][i]-sum(H[k][i][j]*x[t-k][j] for k in range(1,min(13,t)+1) for j in (0,1)) for i in (0,1)]
        x.append(((u*e[0]-r*e[1])/det,(p*e[1]-t_*e[0])/det))
    for k in range(s['symbol_pairs']):
        n=[z/70+8 for z in x[s['readout_start']+k*s['symbol_stride']]]
        assert all(z.denominator==1 and 0<=z<16 for z in n),(s['segment'],k,n)
        tok+=bytes([int(n[0])<<4|int(n[1])])
T=tok.hex().encode();print('token',T.decode())
ct=c[cfg['archive_chunk'].encode()];nonce=bytes.fromhex(a['nonce']);key=hashlib.sha256(T).digest()
ks=b''.join(hmac.digest(key,nonce+struct.pack('>I',i),'sha256') for i in range(len(ct)//32+1))
r=zlib.decompressobj().decompress(bytes(m^n for m,n in zip(ct,ks)),a['bytes']+1)
print('inner wav sha256 ok:',hashlib.sha256(r).hexdigest()==a['sha256'])
open(f'{out}/layer1.bin','wb').write(r)
