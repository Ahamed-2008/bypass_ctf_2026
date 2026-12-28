"""Network Projection"""
from lib import *
x=load()["network.json"];n=25
perm=[Counter(c[0].index(c[1][j]) for c in x["label_calibration"] if c[1][j] in c[0]).most_common(2) for j in range(n)]
print(perm[:5]);perm=[q[0][0] for q in perm];assert sorted(perm)==list(range(n))
P=[t["probe"] for t in x["probe_tests"]];ad=[None]*n
for j in range(n):ad[perm[j]]=ransac(P,[t["measured"][j] for t in x["probe_tests"]],10007,69)
ad=np.array(ad);print((ad==ad.T).all(),set(ad.flatten()),ad.trace())
a=",".join(f"V{i:02}>V{j:02}" for i in range(n) for j in range(i+1,n) if ad[i,j])+"|"+",".join(map(str,perm));save(a)
