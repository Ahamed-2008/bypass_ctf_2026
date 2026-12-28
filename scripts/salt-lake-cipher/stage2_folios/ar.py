import sys,os;sys.path.insert(0,'.')
from lib import *
E_=json.load(open('inner.json'))['archive'];msg=open('disp.bin','rb').read()
def dl(n):
    prev=msg if n==1 else open(f'a{n-1}.txt','rb').read();ct=bytes.fromhex(E_['entries'][n-1])
    ks=hashlib.shake_256(E_['control']['domain'].encode()+n.to_bytes(4,'big')+prev).digest(len(ct))
    return zlib.decompress(bytes(a^b for a,b in zip(ct,ks)))
def show(n,L=900,only=None):
    r=dl(n);open(f'r{n}.json','wb').write(r)
    try:o=json.loads(r)
    except Exception:print('TERMINAL',r);return
    ks=[k for k in o if isinstance(o[k],list)];print('#### ',n,len(r),[k for k in o])
    for q in o[ks[0]]:
        if only is not None and q['record'] not in only:continue
        print('##',q['record']);print(q['specification']);obs=q['observations'];print('files',len(obs))
        for ob in (obs if len(obs)<8 else obs[:5]+obs[-1:]):
            jj=ob.get('json');print('--',ob.get('name'),{k:(type(v).__name__,len(v) if hasattr(v,'__len__') else v) for k,v in jj.items()} if isinstance(jj,dict) else type(jj));print(json.dumps({k:v for k,v in ob.items() if k!='name'})[:L])
if __name__=='__main__':show(int(sys.argv[1]),int(sys.argv[2]) if len(sys.argv)>2 else 900)
