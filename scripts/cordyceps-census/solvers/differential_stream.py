"""Differential Stream"""
from lib import *
import networkx as nx
r=raw();c=r["card.json"];B=defaultdict(dict)
for k,b in r.items():
    if not k.endswith(".dat"):continue
    s=int.from_bytes(b[:2],"big");pc=int.from_bytes(b[2:6],"big");L=int.from_bytes(b[6:8],"big");cc=int.from_bytes(b[8:12],"big");q=b[12:]
    if len(q)!=L:continue
    p=0;o=bytearray();w=(pc^(s*41))&255
    for z in q:p=z^p^w;o.append(p)
    if zlib.crc32(o)==cc:B[s][pc,cc]=bytes(o)
print({s:list(v) for s,v in B.items()})
def rec(s,pc,acc):
    if pc==c["terminal_crc"] and s and hashlib.sha256(acc[:c["size"]]).hexdigest()==c["archive_sha256"]:put(acc[256:304].decode());return
    for (a,b),o in B[s].items():
        if a==pc:rec(s+1,b,acc+o)
rec(0,0,b"")
