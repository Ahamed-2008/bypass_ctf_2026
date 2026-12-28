from lib import *
r=raw(34,1);cb=r["codebook-calibration.json"];cp=r["capture.json"]
def enc(n):
    a,b,c,d=n>>3&1,n>>2&1,n>>1&1,n&1;return [a^b^d,a^c^d,a,b^c^d,b,c,d]
sc=[]
for j in range(7):
    q=sorted(((sum((enc(n)[i]^p)==w[j] for n,w in cb["training"]),i,p) for i in range(7) for p in(0,1)),reverse=True);print(q[:2],end=" ");sc.append(q[0][1:])
W=cp["word_count"];tag={t["tag"]:t["actual_plane"] for t in cb["plane_tags"]};B=[[0]*7 for _ in range(W)]
for k,t in enumerate(cp["planes"]):
    for w in range(W):B[w][tag[t]]=int(cp["bits"][k*W+w])
nb=[]
for w in B:
    c=[0]*7
    for j,(i,p) in enumerate(sc):c[i]=w[j]^p
    e=0
    for i in range(7):
        if c[i]:e^=i+1
    if e:c[e-1]^=1
    nb.append(c[2]*8+c[4]*4+c[5]*2+c[6])
m=bytes(nb[i]*16+nb[i+1] for i in range(0,W,2));print(m,zlib.crc32(m[:-4])==int.from_bytes(m[-4:],"big"))
save(34,1,m[:-4].decode()+"|"+",".join(str(i) for i,_ in sc)+"|"+"".join(str(p) for _,p in sc))
x=load(34,2)["partition.json"];n=x["vertices"];S=[]
for c in itertools.combinations(range(1,n),x["left_size"]-1):
    s=set((0,)+c)
    if all(len(s&set(q["vertices"]))==q["left_count"] for q in x["quotas"]):S.append((sum(w for a,b,w in x["edges"] if (a in s)!=(b in s)),(0,)+c))
S.sort();print(len(S),S[:3]);save(34,2,f"{S[0][0]}|"+",".join(map(str,S[0][1])));nxt(35)
