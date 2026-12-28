"""Anonymous Landmarks"""
from lib import *
x=raw()["observations.json"];B=np.array([b[1:] for b in x["base"]]);Q=np.array(x["plate"]);n=B.shape[1];H=[]
for s in range(2,6):
    for ax in itertools.permutations(range(n)):
        for sg in itertools.product((1,-1),repeat=n):
            T=s*B[:,ax]*np.array(sg);c=Counter(map(tuple,(Q[:,None]-T[None]).reshape(-1,n).tolist())).most_common(1)[0];S={tuple(q) for q in Q.tolist()}
            H.append((c[1],s,ax,sg,sorted(x["base"][i][0] for i in range(len(B)) if tuple((T[i]+c[0]).tolist()) in S)))
H.sort(reverse=True);print([h[:4] for h in H[:2]]);put(",".join(H[0][4]),x["answer_sha256"])
