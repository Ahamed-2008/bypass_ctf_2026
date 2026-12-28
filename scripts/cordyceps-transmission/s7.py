import sys;sys.path.insert(0,'.')
from lib import *
q=load(7);d=J(q[0]);R=[];E=0
for k in range(32):
    s,e=noisy([(x|1<<32,y>>k&1) for x,y in d['probes']],33,17);R.append(s);E+=e
print('err',E)
B=b''.join(gf2([(R[k]&0xffffffff,(y>>k&1)^(R[k]>>32)) for k in range(32)],32).to_bytes(4,'little') for y in d['target'])if gf2([(R[k]&0xffffffff,0) for k in range(32)],32) is not None else None
print(B,sha(B)==d['answer_sha256'])
d=J(q[1]);T=d['transition_cost'];Em=d['emission_cost'];S=len(d['states'])
best={d['start']:(0,())}
for o in d['observations']:
    best={j:min((c+T[i][j]+Em[j][o],p+(j,)) for i,(c,p) in best.items()) for j in range(S)}
c,p=best[d['terminal']];A=f"{c}|{''.join(d['states'][i] for i in p)}";print(A)
save(7,B,A)
