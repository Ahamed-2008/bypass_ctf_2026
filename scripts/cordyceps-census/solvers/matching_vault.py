"""Matching Vault"""
from lib import *
r=load();L=r["left-register.json"]["records"];R=r["right-register.json"];tf=[]
for j in range(5):
    tf.append(max((Counter(b[j]-s*a[i] for a,b in R["calibration"]).most_common(1)[0][::-1]+(i,s) for i in range(5) for s in(1,-1))))
print(tf);out=[]
for l in L:
    v=[s*l["signature"][i]+o for _,o,i,s in tf];m=[q["id"] for q in R["records"] if sum(a==b for a,b in zip(v,q["signature"]))>=4];assert len(m)==1;out.append(f"{l['id']}:{m[0]}")
save(",".join(sorted(out)))
