# usage: drv.py layer1.bin answers.json workdir -> decrypt as far as answers allow, dump next stage
import sys,os,json,struct,io,contextlib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
sys.argv,argv=[sys.argv[0],sys.argv[1]],sys.argv
with contextlib.redirect_stdout(io.StringIO()):
    import c
ans=json.load(open(argv[2])) if os.path.exists(argv[2]) else {}
prev=c.o
def recs(q):
    p=4;o=[]
    while p<len(q):
        n=struct.unpack('<I',q[p:p+4])[0];o.append(json.loads(q[p+4:p+4+n]));p+=4+n
    return o
for i in range(1,20):
    q=c.dec(i,prev)
    if i==19 or q[:4]!=b'LNP3': print('FINAL',q.decode());break
    R=recs(q);json.dump(R,open(f'{argv[3]}/stage{i}.json','w'))
    a=ans.get(str(i))
    if a is None: print('need stage',i,[r['record'] for r in R]);break
    prev='\n'.join(a).encode()
