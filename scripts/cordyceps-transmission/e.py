import json,zlib,hashlib,base64,re,sys
src=open('d.py').read().split('data=open(')[0];exec(src)
j=json.load(open('layer1.bin'));c=j['configuration'];print(c)
msg=b''.join(rs({'rows':[p for p in b if p[1] is not None]},257,8) for b in j['blocks'])[:c['dispatch_bytes']]
print(msg,zlib.crc32(msg)==c['dispatch_crc'],len(j['archive']))
def dl(n,prev):
    ct=base64.b64decode(j['archive'][n-1])
    ks=hashlib.shake_256(c['domain'].encode()+n.to_bytes(4,'big')+prev).digest(len(ct))
    return zlib.decompress(bytes(a^b for a,b in zip(ct,ks)))
if __name__=='__main__':
    r=dl(1,msg);open('r1.json','wb').write(r);o=json.loads(r)
    print({k:v for k,v in o.items() if k!='cryptograms'})
    for q in o['cryptograms']:print(json.dumps(q)[:1500]);print()
