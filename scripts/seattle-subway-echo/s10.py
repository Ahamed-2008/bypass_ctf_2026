import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 10: Residue Chronicle + Field of Mirrors
import json,hashlib,itertools
from pairs import recover
R=json.load(open(sys.argv[1]))
o={x['name']:x['json'] for x in R[0]['observations']};cap=o['captures.json'];ch=o['channel-calibration.json']['channels']
def affine(tv,p,faults):
    for (x1,y1),(x2,y2) in itertools.combinations(tv,2):
        if (x1-x2)%p==0: continue
        g=(y1-y2)*pow(x1-x2,-1,p)%p;b=(y1-g*x1)%p
        if g and sum((g*x+b)%p==y for x,y in tv)==len(tv)-faults: return g,b
res={c['channel']:(c['modulus'],)+affine(c['test_vectors'],c['modulus'],2) for c in ch}
rr={}
for r in cap['records']:
    p,g,b=res[r['channel']];rr[r['channel']]=((r['captured']-b)*pow(g,-1,p)%p,p)
def crt(items):
    x,M=0,1
    for r,p in items: x+=M*((r-x)*pow(M,-1,p)%p);M*=p
    return x
ids=sorted(rr);sol=[]
for bad in itertools.combinations(ids,cap['faults']):
    x=crt([rr[i] for i in ids if i not in bad])
    if x<2**cap['bit_limit'] and hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==cap['sha256']: sol.append((x,bad))
assert len(sol)==1;x,bad=sol[0];a1=f"{x}|{','.join(bad)}"
o={x['name']:x['json'] for x in R[1]['observations']};B=o['bench.json'];Mi=o['mirrors.json']
P=[q for q in range(*B['prime_interval']) if all(q%d for d in range(2,int(q**.5)+1)) and sum((a*b+c)%q==r for a,b,c,r in B['register_tests'])==len(B['register_tests'])-B['register_faults']]
p=P[0];g,b=affine(B['tag_calibration'],p,B['tag_faults'])
rows=[(((r['tag']-b)*pow(g,-1,p))%p,r['pair']) for r in Mi['rows']]
lo,hi,badx=recover(rows,p,Mi['degree'],Mi['corrupted_pairs'])
a2=f"{p},{g},{b}|{','.join(map(str,lo))}|{','.join(map(str,hi))}|{','.join(map(str,badx))}"
print(json.dumps([a1,a2]))
