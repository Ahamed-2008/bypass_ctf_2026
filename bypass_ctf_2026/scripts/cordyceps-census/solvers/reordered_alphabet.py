"""Reordered Alphabet"""
from lib import *
r=raw();c=r["card.json"];M=defaultdict(Counter)
for e in c["examples"]:
    s=base64.b32encode(bytes.fromhex(e["raw"])).decode().rstrip("=")
    for a,b in zip(e["encoded"],s):M[a][b]+=1
print(len(M),max(len(v) for v in M.values()));M={a:v.most_common(1)[0][0] for a,v in M.items()}
R={q["order"]:q["content"] for q in r["records.json"] if zlib.crc32(q["content"].encode())==q["crc32"]};print(sorted(R))
s="".join(M[ch] for o in sorted(R) for ch in R[o]);o=base64.b32decode(s+"="*(-len(s)%8))[:c["size"]]
if hashlib.sha256(o).hexdigest()==c["archive_sha256"]:put(o[256:304].decode())
