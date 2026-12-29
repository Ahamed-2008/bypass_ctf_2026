# Vote each exported bit's source and polarity, then decode the run-length planes.
from lib import *
x=raw();c=x["card.json"];n=c["size"];src=[]
for j in range(8):
    k,i,m=max((sum((a>>i&1)^(b>>j&1)^m^1 for a,b in c["samples"]),i,m) for i in range(8) for m in (0,1));src.append((i,m))
assert len({i for i,_ in src})==8
out=bytearray(n)
for j,(i,m) in enumerate(src):
    r=x[f"planes/{j}.rle"];p=0
    for bit,cnt in struct.iter_unpack("<BI",r):
        for q in range(p,p+cnt):out[q]|=(bit^m)<<i
        p+=cnt
    assert p==n
assert hashlib.sha256(out).hexdigest()==c["archive_sha256"]
save(out[256:304].decode())
