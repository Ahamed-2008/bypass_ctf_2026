from sl import *
o=rec(44)['observations'];P=257;E=[[(d-c)%P for d,c in zip(r,s)] for r,s in zip(o['D'],mmul(o['A'],o['B'],P))]
v=E[0];k=next(i for i in range(6) if v[i]);u=[r[k]*pow(v[k],-1,P)%P for r in E]
assert all(E[i][j]==u[i]*v[j]%P for i in range(6) for j in range(6))
if done(44,[u,v]):
    tok=open('p45.json').read();a=F['sealed_archive'];d=a['descriptor'];ct=base64.b64decode(a['data']);key=hashlib.sha256(tok.encode()).digest()
    ks=b''.join(hmac.new(key,bytes.fromhex(d['nonce'])+c.to_bytes(4,'big'),hashlib.sha256).digest() for c in range(len(ct)//32+1))
    z=zlib.decompressobj();p=z.decompress(bytes(x^y for x,y in zip(ct,ks)));print(len(p),sha(p)==d['sha256'],len(z.unused_data));open('inner.json','wb').write(p);print(p[:1500])
    j=json.loads(p);print({k:(type(v).__name__,len(v) if hasattr(v,'__len__') else v) for k,v in j.items()})
