from lib import *
r=load(39,1);x=r["impulse-calibration.json"];q=r["shuffled-ring.json"];P=65537
s=ransac([t[0]+[1] for t in x["trials"]],[t[1] for t in x["trials"]],P,32);s=[int(v)-P if v>P//2 else int(v) for v in s];print(s);k,b=s[:9],s[9]
S=q["samples"];n=len(S)
for o in range(n):
    y=S[o:]+S[:o];h=q["history_oldest_first"][:]
    for v in y:
        m=v-b-sum(k[i]*h[-i] for i in range(1,9))
        if not 32<=m<127:break
        h.append(m)
    else:
        t="".join(map(chr,h[8:]));print(o,t)
        if zlib.crc32(t.encode())==q["message_crc32"]:save(39,1,t+"|"+",".join(map(str,s)));print("ok")
x=load(39,2)["clouds.json"];G=np.array(x["global"]);out=[]
for sc in sorted(x["scans"],key=lambda z:z["id"]):
    L=np.array(sc["points"]);H=[]
    for ax in itertools.permutations(range(3)):
        for sg in itertools.product((1,-1),repeat=3):
            T=L[:,ax]*np.array(sg);c=Counter(map(tuple,(G[:,None]-T[None]).reshape(-1,3).tolist())).most_common(1)[0];H.append((c[1],ax,sg,c[0]))
    H.sort(reverse=True);print(sc["id"],H[:2]);h=H[0];assert h[0]==21;out.append(sc["id"]+":"+",".join(map(str,h[1]+h[2]+tuple(h[3]))))
save(39,2,";".join(out));nxt(40)
