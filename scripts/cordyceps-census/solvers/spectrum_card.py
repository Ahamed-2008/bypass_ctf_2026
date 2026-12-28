"""Spectrum Card"""
from lib import *
import wave,io
import wave,io
r=raw();c=r["terminal-card.json"]
def rd(b):
    w=wave.open(io.BytesIO(b));return w.getframerate(),np.frombuffer(w.readframes(w.getnframes()),"<i2").astype(float)
fs,tr=rd(r["training.wav"]);_,mn=rd(r["recording.wav"]);n=len(tr)/32;fac=n/c["nominal_training_samples"];print(fs,n,fac,len(mn))
n=int(n);F=c["nominal_frequency_candidates"]
def bank(fc):return np.exp(-2j*np.pi*np.outer(np.array(F)/fc,np.arange(1000))/fs)
for fc in(fac,1/fac):
    K=bank(fc);P={};q=[]
    for k,s in enumerate(c["training_symbols"]):
        e=np.abs(K[:,:n]@tr[k*n:k*n+n]);o=np.argsort(-e);q.append(e[o[1]]/e[o[2]]);P[s]=tuple(sorted((int(o[0]),int(o[1]))))
    print(fc,min(q),len(set(P.values())))
    if len(set(P.values()))==32:break
A=c["alphabet"];pi=np.array([P[s] for s in A])
cum=np.concatenate([np.zeros((len(F),1)),np.cumsum(np.exp(-2j*np.pi*np.outer(np.array(F)/fc,np.arange(len(mn)))/fs)*mn,1)],1)
tot=len(c["sync"])+64+7;R=[]
sy=[A.index(s) for s in c["sync"]]
for d in c["actual_duration_delta_candidates"]:
    for short in range(n-100,n+101):
        for ph in(0,1):
            du=np.array([short+(d if (i&1)^ph else 0) for i in range(tot)]);e=np.concatenate([[0],np.cumsum(du)])
            for st in range(0,601,12):
                if st+e[-1]>len(mn):break
                E=np.abs(cum[:,st+e[1:]]-cum[:,st+e[:-1]]);T=E[pi[:,0]]+E[pi[:,1]]
                R.append((T.max(0).sum(),d,short,ph,st)) if all(T[:,:6].argmax(0)==sy) else 0
R.sort(reverse=True);print(len(R),R[:4])
for _,d,short,ph,st in R[:200]:
    du=np.array([short+(d if (i&1)^ph else 0) for i in range(tot)]);e=np.concatenate([[0],np.cumsum(du)]);E=np.abs(cum[:,st+e[1:]]-cum[:,st+e[:-1]]);T=E[pi[:,0]]+E[pi[:,1]]
    s="".join(A[i] for i in T.argmax(0));m=s[6:70];v=0
    for ch in s[70:]:v=v*32+A.index(ch)
    if zlib.crc32(m.encode())==v:
        print(m,d,short,ph,st);save(m+"|"+",".join(f"{F[a]}/{F[b]}" for a,b in pi));break
else:print("no",s)
