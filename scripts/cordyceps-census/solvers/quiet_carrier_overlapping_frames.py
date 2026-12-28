"""Quiet Carrier: Overlapping Frames"""
from lib import *
r=raw();c=np.frombuffer(r["capture.i16"],"<i2").astype(float);pl=np.frombuffer(r["pilot.i16"],"<i2");R=r["receiver.json"]
runs=[len(list(g)) for _,g in itertools.groupby(np.sign(pl))];print(len(c),runs)
base=min(runs[:-1]);per=runs.index(base+1)+1;print(base,per)
nb=16+R["payload_bytes"]*2*7;nc=nb*31
lens=np.array([base+((i+1)%per==0) for i in range(nc)]);sidx=np.repeat(np.arange(nc),lens);print(len(sidx))
sync=np.array([1 if z=="1" else -1 for z in R["sync"]])
cand=[]
for ci,code in enumerate(R["chip_candidates"]):
    ch=np.tile(code,nb);S=ch[sidx];m=sidx<16*31;t=S[m]*sync[sidx[m]//31]
    for s in range(R["start_interval"][0],R["start_interval"][1]+1):
        if s+len(t)<=len(c):cand.append((abs(float(t@c[s:s+len(t)])),ci,s,np.sign(t@c[s:s+len(t)])))
cand.sort(reverse=True);print(cand[:8])
for _,ci,s,pol in cand[:8]:
    S=np.tile(R["chip_candidates"][ci],nb)[sidx];w=c[s:s+len(S)];S=S[:len(w)]
    b=np.bincount(sidx[:len(w)]//31,weights=S*w*pol,minlength=nb)>0
    for inv in(0,1):
        p=(b[16:]^bool(inv)).astype(int).reshape(7,-1).T.copy();nib=[]
        for q in p:
            e=0
            for i in range(7):
                if q[i]:e^=i+1
            if e:q[e-1]^=1
            nib.append(q[2]*8+q[4]*4+q[5]*2+q[6])
        by=bytes(nib[i]*16+nib[i+1] for i in range(0,len(nib),2))
        ok=zlib.crc32(by[:32])==int.from_bytes(by[32:],"big")
        if ok or not inv:print(ci,s,by,ok)
        if ok:save(by[:32].decode())
