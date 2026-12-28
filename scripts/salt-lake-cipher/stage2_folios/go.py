from sv2 import *
import glob,importlib
for m in ('sv3',):
    if os.path.exists(m+'.py'):importlib.import_module(m)
n=int(sys.argv[1])
while True:
    r=dl(n);open(f'r{n}.json','wb').write(r)
    try:o=json.loads(r)
    except Exception:print('TERMINAL',n,r);break
    A=[];stop=False;bad=[]
    for q in next(v for v in o.values() if isinstance(v,list)):
        k=q['record']
        if k not in SV:print('UNKNOWN',n,k);stop=True;bad.append(k);continue
        try:
            a=SV[k](q);assert a;A.append(a);print('ok',n,k,flush=True)
        except Exception as e:print('ERR',n,k,repr(e)[:300]);stop=True;bad.append(k)
    if stop:show(n,1500,bad);break
    save(n,*A);n+=1
