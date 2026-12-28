import json, sys, hashlib, struct, zlib, base64
lines=open(sys.argv[1]).read().split('\n')
recs={}
for ln in lines[1:]:
    if '|' in ln:
        s,c=ln.split('|',1); recs[int(s)]=base64.b85decode(c)
def dec(seq, prev):
    c=recs[seq]; ks=hashlib.shake_256(b'WP'+struct.pack('>I',seq)+prev.encode()).digest(len(c))
    return zlib.decompress(bytes(a^b for a,b in zip(c,ks)))
if __name__=='__main__':
    d=dec(int(sys.argv[2]), sys.argv[3]).decode()
    j=json.loads(d); print(json.dumps(j,indent=1)[:6000])