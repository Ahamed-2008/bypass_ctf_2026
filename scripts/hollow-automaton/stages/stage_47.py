from lib import *
r=load(47,1);L=r["left-register.json"]["records"];R=r["right-register.json"];tf=[]
for j in range(5):
    tf.append(max((Counter(b[j]-s*a[i] for a,b in R["calibration"]).most_common(1)[0][::-1]+(i,s) for i in range(5) for s in(1,-1))))
print(tf);out=[]
for l in L:
    v=[s*l["signature"][i]+o for _,o,i,s in tf];m=[q["id"] for q in R["records"] if sum(a==b for a,b in zip(v,q["signature"]))>=4];assert len(m)==1;out.append(f"{l['id']}:{m[0]}")
save(47,1,",".join(sorted(out)))
r=load(47,2);c=r["calibration.json"];q=r["capture.json"];p=31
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
save(47,2,t+"|"+",".join(bad));nxt(48)
