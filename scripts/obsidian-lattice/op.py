import sys,json,hashlib,zlib,os
s=int(sys.argv[1]);D='DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B'
# Everything below was missing from the published file and has been rewritten.
prev='\n'.join(json.load(open(f'ans{s-1:02}.json'))) if s>1 else D
ct=bytes.fromhex(json.load(open('a.json'))['archive']['entries'][s-1])
o=zlib.decompress(bytes(a^b for a,b in zip(ct,hashlib.shake_256(b'OL'+s.to_bytes(4,'big')+prev.encode()).digest(len(ct)))))
open(f'raw{s:02}','wb').write(o)
print(o.decode()[:int(sys.argv[2]) if len(sys.argv)>2 else 3000])
