import sys;sys.path.insert(0,'.')
src=open('e.py').read().split("if __name__")[0];exec(src)
raw=open('Cordyceps_Transmission.dat','rb').read()
o,e=json.JSONDecoder().raw_decode(raw[8:].decode('latin1'));tok=b''.join(dec(r) for r in o['records']);key=hashlib.sha256(tok.hex().encode()).digest()
ct=raw[8+e:];ks=b''.join(hmac.new(key,bytes.fromhex(o['archive']['nonce'])+c.to_bytes(4,'big'),hashlib.sha256).digest() for c in range(len(ct)//32+1))
z=zlib.decompressobj();p=z.decompress(bytes(a^b for a,b in zip(ct,ks)));print('outer',len(p),'unused',len(z.unused_data),'eof',z.eof)
print('inner keys',list(j),'archive',len(j['archive']))
for n in range(1,21):
    prev=msg if n==1 else open(f'a{n-1}.txt','rb').read();c0=base64.b64decode(j['archive'][n-1])
    k=hashlib.shake_256(b'SC'+n.to_bytes(4,'big')+prev).digest(len(c0));z=zlib.decompressobj();p=z.decompress(bytes(a^b for a,b in zip(c0,k)))
    t=[x['record'] for x in json.loads(p)['cryptograms']] if n<20 else p
    print(n,'unused',len(z.unused_data),z.eof,t)
import glob,re
for f in glob.glob('a*.txt')+glob.glob('r*.json')+['layer1.bin']:
    if re.search(rb'BYPASS|CTF\{',open(f,'rb').read(),re.I):print('flag text in',f)
