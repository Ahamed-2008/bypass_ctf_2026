# Shared helpers: load a decrypted note, test an answer against the next page and save it to a.json.
import json,random,itertools
from ledger_core import dec,solve,D
def A(): return json.load(open('a.json'))
def note(n):
    o=json.loads(dec(n,A()[n-1])); return o,{e['name']:e.get('json',e) for e in o['evidence']}
def commit(n,a):
    print('ANS',a[:300]);r=dec(n+1,a)
    if r is None: print('WRONG');return
    L=A()[:n]+[a];json.dump(L,open('a.json','w'));open(f'n{n+1}.json','wb').write(r)
    try:o=json.loads(r)
    except Exception: print(r.decode());return
    print(n+1,len(r),o['description']);print({k:v for k,v in o.items() if k not in('description','evidence','note')})
    for e in o['evidence']: print('---',e['name'],[k for k in e]);print(json.dumps({k:v for k,v in e.items() if k!='name'})[:5000])
