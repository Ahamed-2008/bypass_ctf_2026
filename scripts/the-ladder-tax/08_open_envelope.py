# Key = SHA256(route); stream = HMAC-SHA256(key, u32be counter).
import json,hashlib,hmac
S='work/'
m=open(S+'path.json','rb').read();j=json.load(open(S+'j.json'))['sealed'];c=bytes.fromhex(j['ciphertext']);k=hashlib.sha256(m).digest()
st=b''.join(hmac.new(k,i.to_bytes(4,'big'),hashlib.sha256).digest() for i in range(len(c)//32+1))
p=bytes(a^b for a,b in zip(c,st));ok=hashlib.sha256(p).hexdigest()==j['sha256']
print(m.decode());print('sha256 ok:',ok);assert ok
print(p.decode());open(S+'plain','wb').write(p)
