import sys,json;exec(open('e.py').read().split("if __name__")[0].replace("print(c)","").replace("print(msg","(lambda*a:0)(msg"))
n=int(sys.argv[1])
prev=msg if n==1 else open(f'a{n-1}.txt','rb').read()
r=dl(n,prev);open(f'r{n}.json','wb').write(r)
try:o=json.loads(r)
except Exception:print(r);sys.exit()
print({k:v for k,v in o.items() if k!='cryptograms'},len(r))
L=int(sys.argv[2]) if len(sys.argv)>2 else 900
for q in o['cryptograms']:
    print('##',q['record']);print(q['specification']);print({k for k in q})
    print('files',len(q['observations']))
    for ob in (q['observations'] if len(q['observations'])<8 else q['observations'][:5]+q['observations'][-1:]):
        jj=ob.get('json');print('--',ob.get('name'),{k:(type(v).__name__,len(v) if hasattr(v,'__len__') else v) for k,v in jj.items()} if isinstance(jj,dict) else type(jj));print(json.dumps({k:v for k,v in ob.items() if k!='name'})[:L])