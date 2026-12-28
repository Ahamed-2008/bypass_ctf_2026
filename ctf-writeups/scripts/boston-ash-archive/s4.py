import sqlite3,json,zlib,hashlib,collections,struct,os,sys
c=sqlite3.connect('file:d.db?mode=ro&immutable=1',uri=True)
cf=json.loads(c.execute('select value from configuration').fetchone()[0])
J={}
for s,r,pa,d,pl,ck,st in c.execute('select * from journal'):
    if zlib.crc32(pl)!=ck: continue
    if hashlib.sha256(struct.pack('>HH',s,r)+bytes.fromhex(pa)+pl).hexdigest()[:32]!=d: continue
    J[d]=(s,r,pa,pl,st)
t=cf['terminal'];ch=[]
while t in J: ch.append(J[t]);t=J[t][2]
ch=ch[::-1]; print('chain',len(ch),[x[0] for x in ch],'root',t)
disp=b''.join(x[3] for x in ch); print(disp)
A=collections.defaultdict(dict)
for s,p,n,pl,ck in c.execute('select * from archive'):
    if zlib.crc32(pl)==ck: A[s][p]=(n,pl)
print({s:(len(v),next(iter(v.values()))[0],sum(len(x[1]) for x in v.values())) for s,v in sorted(A.items())})
def op(s,prev):
    ct=b''.join(A[s][p][1] for p in sorted(A[s]))
    ks=hashlib.shake_256(cf['domain'].encode()+struct.pack('>I',s)+prev).digest(len(ct))
    return zlib.decompress(bytes(a^b for a,b in zip(ct,ks)))
def unpack(s,o):
    assert o[:4]==b'PLR4';i=4;os.makedirs(f'rec{s:02}',exist_ok=True);first=True
    print('LEN',len(o),o[:12].hex())
    h,n=struct.unpack('>II',o[i:i+8]);i+=8;print(o[i:i+h].decode());open(f'rec{s:02}/_header.json','wb').write(o[i:i+h]);i+=h
    for _ in range(n):
        a,z=struct.unpack('>HI',o[i:i+6]);i+=6;nm=os.path.basename(o[i:i+a].decode());i+=a;open(f'rec{s:02}/{nm}','wb').write(o[i:i+z]);print('FILE',nm,z,o[i:i+80]);i+=z
    print('rest',len(o)-i)
if __name__=='__main__':
    ans=open('answers.json').read() if os.path.exists('answers.json') else '{}';ans=json.loads(ans);s=len(ans)+1
    prev=disp if s==1 else '\n'.join(ans[str(i)] for i in range(1,s)).encode()
    cand=[prev] + ([prev.strip(),prev.hex().encode()] if s==1 else [ans[str(s-1)].encode()])
    for p in cand:
        try:o=op(s,p)
        except Exception as e: print('no',s,e);continue
        print('opened',s,'prevlen',len(p));open(f'raw{s}','wb').write(o);unpack(s,o);break