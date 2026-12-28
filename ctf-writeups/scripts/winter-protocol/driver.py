import json, sys, hashlib, struct, zlib, base64, os, importlib, traceback
W=sys.argv[1]
lines=open(W).read().split('\n')
recs={}
for ln in lines[1:]:
    if '|' in ln:
        s,c=ln.split('|',1); recs[int(s)]=base64.b85decode(c)
def dec(seq, prev):
    c=recs[seq]; ks=hashlib.shake_256(b'WP'+struct.pack('>I',seq)+prev.encode()).digest(len(c))
    return zlib.decompress(bytes(a^b for a,b in zip(c,ks)))
ST='state.json'
state=json.load(open(ST)) if os.path.exists(ST) else {'prev':'DISPATCH-F9079D285EC075D731C6DBD159CC7C484DFD95E70E09F47C','seq':1,'answers':{}}
import solvers
while state['seq']<=len(recs):
    seq=state['seq']; raw=dec(seq,state['prev'])
    try: j=json.loads(raw)
    except Exception:
        print('TERMINAL', seq, raw); break
    open(f'rec{seq:02d}.json','wb').write(raw)
    ans=[]
    for i,c in enumerate(j['cases']):
        key=f'{seq}.{i}'
        obs={o['name']:o for o in c['observations']}
        sha=None
        for o in c['observations']:
            if 'json' in o and isinstance(o['json'],dict) and 'answer_sha256' in o['json']: sha=o['json']['answer_sha256']
        sha=sha or c.get('answer_sha256')
        if key in state['answers']: ans.append(state['answers'][key]); continue
        importlib.reload(solvers)
        fn=solvers.REG.get(c['record'])
        if not fn:
            print(f'NO SOLVER seq {seq} case {i}: {c["record"]}\n{c["specification"]}'); sys.exit(1)
        try: a=fn(c,obs)
        except Exception: traceback.print_exc(); print('FAILED',seq,i,c['record']); sys.exit(1)
        if sha and hashlib.sha256(a.encode()).hexdigest()!=sha:
            print('SHA MISMATCH',seq,i,c['record'],repr(a)[:300]); sys.exit(1)
        print('ok',seq,i,c['record'],repr(a)[:80], '(no sha)' if not sha else '')
        state['answers'][key]=a; ans.append(a)
        json.dump(state,open(ST,'w'))
    state['prev']='\n'.join(ans); state['seq']=seq+1; json.dump(state,open(ST,'w'))
else:
    print('ran out of records at', state['seq'])
if state['seq']>len(recs): pass