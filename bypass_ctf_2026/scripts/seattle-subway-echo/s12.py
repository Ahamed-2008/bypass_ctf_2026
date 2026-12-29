import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 12: Frozen Recurrence + Phase Mesh
import json,random,collections
from lib import solve_mod
R=json.load(open(sys.argv[1]))
J=R[0]['observations'][0]['json'];p=J['modulus'];k=J['order'];T=J['traces']
def sim(c,seed,n):
    s=list(seed)
    for _ in range(n): s.append(sum(ci*s[-1-i] for i,ci in enumerate(c))%p)
    return s[len(seed):]
eqs=[(t[:k][::-1],t[k]) for t in T]
while True:
    S=random.sample(eqs,k);c=solve_mod([a for a,_ in S],[b for _,b in S],p)
    if c and all(sum(x!=y for x,y in zip(sim(c,t[:k],len(t)-k),t[k:]))==1 for t in T): break
a1=','.join(map(str,c))+'|'+','.join(map(str,sim(c,J['terminal_seed'],J['forecast_count'])))
M=R[1]['observations'][0]['json'];p=M['modulus'];nodes=M['nodes'];d={}
for r in M['readings']: d[(r['a'],r['b'])]=r['delta'];d[(r['b'],r['a'])]=(-r['delta'])%p
an,av=M['anchor'];ph={an:av}
for n in nodes:
    if n!=an:
        v=collections.Counter([d[(an,n)]]+[(d[(an,m)]+d[(m,n)])%p for m in nodes if m not in(an,n)])
        ph[n]=(av+v.most_common(1)[0][0])%p
for _ in range(3):
    new={an:av}
    for n in nodes:
        if n!=an: new[n]=collections.Counter((ph[m]+d[(m,n)])%p for m in nodes if m!=n).most_common(1)[0][0]
    ph=new
bad=sorted(r['id'] for r in M['readings'] if (ph[r['b']]-ph[r['a']])%p!=r['delta'])
print(json.dumps([a1,','.join(str(ph[n]) for n in nodes)+'|'+','.join(bad)]))
