"""Prism Matrix"""
from lib import *
r=load();c=r["calibration.json"];q=r["capture.json"];p=31
pm=[Counter(i for l in c["channel_labels"] for i in range(6) if l["canonical"][i]==l["exported"][j]).most_common(1)[0][0] for j in range(6)];print(pm)
X=np.array([s["stimulus"]+[1] for s in c["samples"]]);Y=np.zeros((len(X),6),int)
for k,s in enumerate(c["samples"]):
    for j in range(6):Y[k,pm[j]]=s["exported"][j]
M=np.array([ransac(X,Y[:,i],p,27) for i in range(6)]);bad=sorted(s["id"] for s,a,b in zip(c["samples"],X@M.T%p,Y) if (a!=b).any());print(bad)
f=np.array(q["initial_feedback"]);t=""
for b in q["blocks"]:
    y=np.zeros(6,int)
    for j in range(6):y[pm[j]]=b[j]
    x=solve_mod(M[:,:6],(y-M[:,6])%p,p);t+="".join(q["alphabet"][int(v)] for v in (x-f)%p);f=y
print(t,zlib.crc32(t.encode())==q["crc32"],len(bad))
save(t+"|"+",".join(bad))
