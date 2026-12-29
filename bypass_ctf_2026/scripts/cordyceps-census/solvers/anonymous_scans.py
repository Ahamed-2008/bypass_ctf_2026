"""Anonymous Scans"""
from lib import *
x=load()["clouds.json"];G=np.array(x["global"]);out=[]
for sc in sorted(x["scans"],key=lambda z:z["id"]):
    L=np.array(sc["points"]);H=[]
    for ax in itertools.permutations(range(3)):
        for sg in itertools.product((1,-1),repeat=3):
            T=L[:,ax]*np.array(sg);c=Counter(map(tuple,(G[:,None]-T[None]).reshape(-1,3).tolist())).most_common(1)[0];H.append((c[1],ax,sg,c[0]))
    H.sort(reverse=True);print(sc["id"],H[:2]);h=H[0];assert h[0]==21;out.append(sc["id"]+":"+",".join(map(str,h[1]+h[2]+tuple(h[3]))))
save(";".join(out))
