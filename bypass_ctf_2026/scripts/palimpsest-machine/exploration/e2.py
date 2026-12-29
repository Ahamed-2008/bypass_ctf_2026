exec(open('fam.py').read().split('def score')[0])
import collections
par=[-1,0,0,1,1,2,2,3,3,4]
for off in range(-2,3):
  for dirn in (0,1):
    for i in range(1,10):
        p=par[i];tb={'both':collections.Counter(),'c only':collections.Counter(),'p only':collections.Counter()}
        for r,m in zip(R,popc):
            f=lambda j:int((r[2][j]+off*((1 if r[3][j]=='+' else -1 if r[3][j]=='-' else 0) if dirn else 1))%26 in Es[j])
            if m[p] and m[i]: tb['both'][(f(p),f(i))]+=1
            elif m[p]: tb['p only'][f(p)]+=1
            elif m[i]: tb['c only'][f(i)]+=1
        if off==1 and dirn==1 or off==0 and dirn==1: print(off,dirn,(p,i),{k:dict(sorted(v.items())) for k,v in tb.items()})