"""Lane Permutation"""
from lib import *
r=raw();c=r["card.json"];L=[r[f"lanes/{i}.bin"] for i in range(8)];K=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in c["calibration"]]
F=[Counter((i,a[i]^b[j]) for a,b in K for i in range(8)).most_common(1)[0] for j in range(8)];print(F)
o=bytearray(8*len(L[0]))
for j,((i,m),_) in enumerate(F):
    for w,b in enumerate(L[j]):o[8*w+i]=b^m
o=bytes(o)[:c["size"]]
if hashlib.sha256(o).hexdigest()==c["archive_sha256"]:put(o[256:304].decode())
