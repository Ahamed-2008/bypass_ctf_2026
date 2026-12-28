"""Anisotropic Survey"""
from lib import *
from fractions import Fraction as Fr
x=raw()["observations.json"];B=np.array([b[1:] for b in x["base"]]);Q=np.array(x["unlabelled"]);H=[];S={tuple(q) for q in Q.tolist()}
for ax in((0,1),(1,0)):
    for s in itertools.product([v*g for v in range(2,7) for g in(1,-1)],repeat=2):
        T=B[:,ax]*np.array(s);c=Counter(map(tuple,(Q[:,None]-T[None]).reshape(-1,2).tolist())).most_common(1)[0];H.append((c[1],ax,s,c[0]))
H.sort(reverse=True);print(H[:2]);_,ax,s,o=H[0];T=B[:,ax]*np.array(s)+np.array(o)
put(",".join(sorted(x["base"][i][0] for i in range(len(B)) if tuple(T[i].tolist()) in S)),x["answer_sha256"])
