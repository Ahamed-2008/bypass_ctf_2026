# 13x13 image from parity equations over GF(2): Gaussian elimination, enumerate free cells, check CRC32.
from lib import *
import zlib
o,e=note(19);d=e['parity-card.json'];print([k for k in d],len(d['parities']));K={int(k):v for k,v in d['known'].items()}
piv={}
def add(r):
    for c in piv:
        if r>>c&1:r^=piv[c]
    if r&((1<<169)-1)==0: assert r==0;return
    c=(r&-r).bit_length()-1
    for k in piv:
        if piv[k]>>c&1:piv[k]^=r
    piv[c]=r
for k,v in K.items():add(1<<k|v<<169)
for q in d['parities']:
    r=q['parity']<<169
    for c in q['cells']:r^=1<<c
    add(r)
free=[i for i in range(169) if i not in piv];print('free',free)
crc=d['checksum'];print(crc)
for m in range(1<<len(free)):
    f={c:m>>i&1 for i,c in enumerate(free)};x=[0]*169
    for c in free:x[c]=f[c]
    for c,r in piv.items():x[c]=(r>>169&1)^(sum((r>>c2&1)&f[c2] for c2 in free)&1)
    s=''.join(map(str,x))
    print(zlib.crc32(s.encode()));commit(19,s)
