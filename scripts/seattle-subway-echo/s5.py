import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 5: Numbered Shares + State Echo
import json,random,zlib,hashlib,collections
from lib import solve_mod
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];p=J['p'];pts=[]
for a,b,y in J['shares']:
    xs=[x for x in range(1,101) if (x*x+17*x+9)%p==a and (x**3+3*x)%p==b];assert len(xs)==1;pts.append((xs[0],y))
while True:
    S=random.sample(pts,12);c=solve_mod([[pow(x,i,p) for i in range(12)] for x,_ in S],[y for _,y in S],p)
    if c and sum(sum(ci*pow(x,i,p) for i,ci in enumerate(c))%p!=y for x,y in pts)==9: break
a1=','.join(map(str,c));assert hashlib.sha256(a1.encode()).hexdigest()==J['answer_sha256']
o={x['name']:x['json'] for x in R[1]['observations']};T=o['compound-traces.json'];K=o['recording.json']
st=T['states'];I=T['input_symbols']
out={(t['start'],t['inputs'][0]):t['outputs'][0] for t in T['traces']}
sc=collections.defaultdict(collections.Counter)
for t in T['traces']:
    for q in st:
        if out[(q,t['inputs'][1])]==t['outputs'][1]: sc[(t['start'],t['inputs'][0])][q]+=1
nx={k:v.most_common(1)[0][0] for k,v in sc.items()}
s=K['initial'];msg=''
for b in K['encoded']:
    a=[a for a in I if out[(s,a)]==b];assert len(a)==1;msg+=a[0];s=nx[(s,a[0])]
assert s==K['terminal'] and zlib.crc32(msg.encode())==K['crc32']
tab='\n'.join(f'{q},{a},{out[(q,a)]},{nx[(q,a)]}' for q in sorted(st) for a in I)
print(json.dumps([a1,msg+'|'+hashlib.sha256(tab.encode()).hexdigest()]))
