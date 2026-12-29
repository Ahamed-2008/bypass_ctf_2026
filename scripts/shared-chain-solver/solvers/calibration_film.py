# Nearest prototype per red value, undo each row's left shift, pack nibbles high first.
from lib import *
x=raw();c=x["card.json"];w,h=c["width"],c["height"]
px=x["film.ppm"][-3*w*h:];proto=[(v,q["nibble"]) for q in c["calibration"] for v in q["samples"]];S=[]
for r in range(h):
    row=[min(proto,key=lambda p:abs(p[0]-px[3*(r*w+i)]))[1] for i in range(w)];k=c["row_left_shifts"][r]%w
    S+=row[w-k:]+row[:w-k]
out=bytes(a<<4|b for a,b in zip(S[::2],S[1::2]))[:c["size"]]
assert hashlib.sha256(out).hexdigest()==c["archive_sha256"]
save(out[256:304].decode())
