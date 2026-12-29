# Integer affine model with one pairwise interaction: RANSAC over every feature pair mod a large prime, keep small coefficients.
from lib import *
o,e=note(18);d=e['samples.json'];p=1000003;S=set();random.seed(3)
for i,j in itertools.combinations(range(6),2):
    R=[(r['id'],[1]+r['features']+[r['features'][i]*r['features'][j]],r['output']) for r in d['rows']]
    for _ in range(600):
        C=random.sample(R,8);c=solve([r[1] for r in C],[r[2] for r in C],p)
        if not c: continue
        c=[v-p if v>p//2 else v for v in c]
        if max(map(abs,c))>15 or not c[7]: continue
        bad=[n for n,x,y in R if sum(a*b for a,b in zip(c,x))!=y]
        if len(bad)<=14: S.add(f"{i},{j}|{','.join(map(str,c))}|{','.join(sorted(bad))}")
print(S)
for a in S: commit(18,a)
