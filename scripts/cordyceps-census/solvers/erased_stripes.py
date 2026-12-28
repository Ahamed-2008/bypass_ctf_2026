"""Erased Stripes"""
from lib import *
r=raw();c=r["card.json"];S=defaultdict(dict)
for k,b in r.items():
    if k.endswith(".bin") and zlib.crc32(b[:-4])==int.from_bytes(b[-4:],"big"):S[int.from_bytes(b[:2],"big")][b[2]]=b[3:-4]
o=b""
for s in sorted(S):
    for l in range(6):
        if l not in S[s]:
            v=np.zeros(c["block_bytes"],np.uint8)
            for q in S[s].values():v^=np.frombuffer(q,np.uint8)
            S[s][l]=v.tobytes()
        o+=S[s][l]
for z in(o[:c["size"]],o.rstrip(b"\0")):
    if hashlib.sha256(z).hexdigest()==c["archive_sha256"]:put(z[256:304].decode());break
