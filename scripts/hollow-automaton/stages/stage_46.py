from lib import *
import wave,io
r=raw(46,1);c=r["receiver-card.json"]
def rd(b):
    w=wave.open(io.BytesIO(b));a=np.frombuffer(w.readframes(w.getnframes()),"<i2").reshape(-1,2).astype(float);return a[:,0]-a[:,1]
pl=rd(r["pilot.wav"]);mn=rd(r["receiver.wav"]);nz=np.nonzero(np.abs(pl)>0)[0];sp=np.nonzero(np.diff(nz)>20)[0]
seg=[(int(a[0]),int(a[-1])+1) for a in np.split(nz,sp+1)];print(len(pl),seg,[b-a for a,b in seg],len(mn))
c640=[(round(640*(k/200)),k/200) for k in range(150,260)]
F=np.array(c["low_nominal_hz"]+c["high_nominal_hz"]);tot=6+48+7;A=c["alphabet"];sy=[A.index(s) for s in c["sync"]];R=[]
d0=[b-a for a,b in seg]
cands={(d0[0]+i,d0[1]+j) for i in range(0,3) for j in range(0,3)}
for a,b in cands:
    fac=a/640
    if abs(b/800-fac)>.0008:continue
    cum=np.concatenate([np.zeros((12,1)),np.cumsum(np.exp(-2j*np.pi*np.outer(F/fac,np.arange(len(mn)))/8000)*mn,1)],1)
    for ph in(0,1):
        du=np.array([(a,b)[(i+ph)%2] for i in range(tot)]);e=np.concatenate([[0],np.cumsum(du)])
        for st in range(0,1001,4):
            if st+e[-1]>len(mn):break
            E=np.abs(cum[:,st+e[1:]]-cum[:,st+e[:-1]]);sm_=E[:4].argmax(0)*8+E[4:].argmax(0);sc=E[:4].max(0).sum()+E[4:].max(0).sum()
            s="".join(A[i] for i in sm_);R.append((sc,s,a,b,ph,st))
R.sort(reverse=True);print(R[:3])
for q in R:
    s=q[1];v=0
    for ch in s[54:]:v=v*32+A.index(ch)
    if s[:6]==c["sync"] and zlib.crc32(s[6:54].encode())==v:print("OK",q);save(46,1,s[6:54]);break
x=load(46,2)["samples.json"];P=65537;Y=[w["output"] for w in x["rows"]];H=[]
for i,j in itertools.combinations(range(6),2):
    X=np.array([[1]+w["features"]+[w["features"][i]*w["features"][j]] for w in x["rows"]])
    s=ransac(X,Y,P,30,tries=3000)
    if s is not None:
        s=[int(v)-P if v>P//2 else int(v) for v in s];bad=sorted(w["id"] for w,p,y in zip(x["rows"],X@np.array(s),Y) if p!=y);H.append((i,j,s,bad))
print(H);i,j,s,bad=H[0];assert len(H)==1 and len(bad)==14
save(46,2,f"{i},{j}|"+",".join(map(str,s))+"|"+",".join(bad));nxt(47)
