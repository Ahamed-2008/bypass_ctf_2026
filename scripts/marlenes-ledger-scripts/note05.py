# Phase mesh: estimate every node phase by majority vote over two-hop paths, refine, flag edges that disagree.
from lib import *
from collections import Counter
o,e=note(5);d=e['phase-mesh.json'];p=d['modulus'];N=d['nodes'];w={}
for r in d['readings']: w[r['a'],r['b']]=r['delta'];w[r['b'],r['a']]=-r['delta']%p
best=None
for root in N:
    ph={root:0}
    for b in N:
        if b!=root: ph[b]=Counter((w[root,k]+w[k,b])%p for k in N if k not in(root,b)).most_common(1)[0][0]
    for _ in range(20):
        for b in N: ph[b]=Counter((ph[k]+w[k,b])%p for k in N if k!=b).most_common(1)[0][0]
    bad=[r['id'] for r in d['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p]
    if best is None or len(bad)<len(best[1]): best=(ph,bad)
ph,bad=best;a,v=d['anchor'];s=v-ph[a];print(len(bad),len(d['readings']))
commit(5,','.join(str((ph[n]+s)%p) for n in N)+'|'+','.join(sorted(bad)))
