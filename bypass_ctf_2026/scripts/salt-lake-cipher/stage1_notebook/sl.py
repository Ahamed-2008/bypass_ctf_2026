import sys;sys.path.insert(0,'.')
from lib import *
import hmac
F=json.load(open('Salt_Lake_Cipher.json'))
def canon(r):return json.dumps(r,separators=(',',':'),ensure_ascii=True)
def unseal(n,prev):
    e=next(x for x in F['sealed_experiments'] if x['number']==n);ct=bytes.fromhex(e['ciphertext']);k=hashlib.sha256(canon(prev).encode()).digest()
    ks=b''.join(hmac.new(k,bytes.fromhex(e['nonce'])+c.to_bytes(4,'big'),hashlib.sha256).digest() for c in range(len(ct)//32+1))
    p=bytes(a^b for a,b in zip(ct,ks));return p if sha(p)==e['digest'] else None
def rec(n):return F['first_experiment'] if n==1 else json.load(open(f'p{n}.json'))
def done(n,*cands):
    """try candidate results for record n; open n+1"""
    for r in cands:
        p=unseal(n+1,r)
        if p is not None:
            json.dump(r,open(f'res{n}.json','w'));open(f'p{n+1}.json','wb').write(p)
            print('OK',n,canon(r)[:200]);
            try:o=json.loads(p)
            except Exception:print(p);return True
            show(o);return True
    print('FAIL',n,[canon(c)[:300] for c in cands[:3]]);return False
def show(o,L=1800):
    print('=====',{k:v for k,v in o.items() if k not in('specification','observations')});print(o['specification'])
    def s(v,k,d):
        if isinstance(v,dict) and d<3 and len(v)<25:
            print('  '*d+k+':');[s(b,a,d+1) for a,b in v.items()]
        else:print('  '*d+k,type(v).__name__,len(v) if hasattr(v,'__len__') else '',json.dumps(v)[:700])
    s(o['observations'],'obs',0)
