import sys,json,subprocess,os,base64,shutil,time,re
import lib2,lib1
try:import lib3
except ImportError:pass
S=lib1.S
def mat(s,k,obs):
    D=f'rec/{s:02}_{k}';shutil.rmtree(D,ignore_errors=True);os.makedirs(D)
    if isinstance(obs,list) and obs and isinstance(obs[0],dict) and 'name' in obs[0] and ('json' in obs[0] or 'base64' in obs[0] or len(obs[0])==2):
        for f in obs:
            n=os.path.basename(f['name']);p=D+'/'+n;assert not os.path.exists(p)
            if 'json' in f:json.dump(f['json'],open(p,'w'))
            elif 'base64' in f:open(p,'wb').write(base64.b64decode(f['base64']))
            else:open(p,'w').write(next(str(v) for q,v in f.items() if q!='name'))
    else:json.dump(obs,open(D+'/observations.json','w'))
    return D
def find(o):
    if isinstance(o,dict):
        for k,v in o.items():
            if k=='answer_sha256':yield v
            else:yield from find(v)
    elif isinstance(o,list) and len(o)<200:
        for v in o:yield from find(v)
s=int(sys.argv[1])
while s<=55:
    r=subprocess.run([sys.executable,'op.py',str(s)],capture_output=True,text=True)
    if r.returncode or s==55:print(r.stdout[-3000:],r.stderr[-500:]);break
    j=json.load(open(f'raw{s:02}'));A=[];un=False
    for k,c in enumerate(j['cryptograms']):
        D=mat(s,k,c['observations']);n=c['record'];t=time.time()
        if n not in S:print(s,k,'UNKNOWN',n);un=True;A.append(None);continue
        a=S[n](D);h=list(find(c['observations']));print(s,k,n,'hash',[lib1.sha(a)==x for x in h],f'{time.time()-t:.1f}s',a[:60],flush=True)
        if h and lib1.sha(a) not in h:sys.exit('HASH MISMATCH')
        A.append(a)
    if un:break
    json.dump(A,open(f'ans{s:02}.json','w'));s+=1