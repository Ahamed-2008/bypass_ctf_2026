import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 18: Scarred Inscription + Spectrum Card   (run t18.py first)
import json,zlib,collections
import numpy as np
R=json.load(open(sys.argv[1]));pre=sys.argv[2]
o={x['name']:x for x in R[1]['observations']};C=o['terminal-card.json']['json']
T=np.load(pre+'T.npy');X=np.load(pre+'X.npy');fac=len(T)/32/C['nominal_training_samples'];sr=8000
nom=C['nominal_frequency_candidates'];al=C['alphabet']
def pair(seg):
    n=np.arange(len(seg));e=[abs(np.dot(seg,np.exp(-2j*np.pi*(f/fac)*n/sr))) for f in nom]
    t=np.argsort(e)[::-1];return tuple(sorted((nom[t[0]],nom[t[1]])))
L=len(T)//32;cb={ch:pair(T[i*L:(i+1)*L]) for i,ch in enumerate(C['training_symbols'])}
inv={v:k for k,v in cb.items()};assert len(inv)==32
st0=np.nonzero(np.abs(X)>50)[0][0];nsym=len(C['sync'])+C['payload_symbols']+7;a2=None
for d in C['actual_duration_delta_candidates']:
    for st in range(max(0,st0-30),st0+5):
        p=st;s=''
        for i in range(nsym):
            ln=L+(d if i%2==1 else 0)             # short, long, short, ...
            s+=inv.get(pair(X[p+20:p+ln-20]),'?');p+=ln
        if not s.startswith(C['sync']): continue
        m=s[6:70];v=0
        for ch in s[70:]: v=v*32+al.index(ch) if ch in al else -1
        if v==zlib.crc32(m.encode()): a2=m+'|'+','.join(f'{cb[ch][0]}/{cb[ch][1]}' for ch in al);break
    if a2: break
J=R[0]['observations'][0]['json'];A=J['alphabet'];n=J['original_length']
def ed(a,b):
    D=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        P=D[:];D[0]=i
        for j,y in enumerate(b,1): D[j]=min(P[j]+1,D[j-1]+1,P[j-1]+(x!=y))
    return D[-1]
out={}
for r in J['records']:
    cp=r['copies'];cands=set()
    for c in cp:                              # undo the indel every possible way
        if len(c)==n-1: cands|={c[:i]+ch+c[i:] for i in range(n) for ch in A}
        elif len(c)==n+1: cands|={c[:i]+c[i+1:] for i in range(n+1)}
        else: cands.add(c)
    tot=lambda t:sum(ed(t,c) for c in cp);best=None
    for cur in sorted(cands,key=tot)[:15]:    # median-string local search, then CRC
        cv=tot(cur);imp=True
        while imp:
            imp=False
            for i in range(n):
                for ch in A:
                    t=cur[:i]+ch+cur[i+1:];v=tot(t)
                    if v<cv: cur,cv,imp=t,v,True
        for t in [cur]+[cur[:i]+ch+cur[i+1:] for i in range(n) for ch in A]:
            if zlib.crc32(t.encode())==r['crc32'] and all(ed(t,c)<=2 for c in cp): best=t;break
        if best: break
    out[r['index']]=best
print(json.dumps([''.join(out[i] for i in sorted(out)),a2]))
