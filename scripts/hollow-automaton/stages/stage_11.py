from lib import *
r=raw(11,1);c=np.frombuffer(r["capture.i16"],"<i2").astype(float);pl=np.frombuffer(r["pilot.i16"],"<i2");R=r["receiver.json"]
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
        if ok:save(11,1,by[:32].decode())
x=load(11,2)["sensor.json"];I=x["impulses"];T=len(I);S=[]
for d in range(x["divisors"][0],x["divisors"][1]+1):
    v=np.arange(x["final_velocity_bounds"][0],x["final_velocity_bounds"][1]+1);fv=v.copy();X=np.full_like(v,x["final_position"]);H=[None]*T
    for t in range(T-1,-1,-1):
        H[t]=X.copy();xp=X-v;v=v-I[t]+np.floor_divide(xp,d);X=np.clip(xp,-10**12,10**12);v=np.clip(v,-10**12,10**12)
    a,b=x["initial_x_bounds"];e,f=x["initial_v_bounds"]
    for i in np.nonzero((X>=a)&(X<=b)&(v>=e)&(v<=f))[0]:
        h=[int(q[i]) for q in H]
        for k in range(-3,4):
            for g in x["gain_options"]:
                B=Counter(z["sensor"]-g*h[z["tick"]+k] for z in x["readings"] if 0<=z["tick"]+k<T).most_common(1)[0]
                if B[1]>=len(x["readings"])-6 and abs(B[0])<=600:
                    bad=sorted(z["tick"] for z in x["readings"] if not(0<=z["tick"]+k<T) or z["sensor"]-g*h[z["tick"]+k]!=B[0])
                    S.append(f"{X[i]},{v[i]},{d},{fv[i]},{k},{g},{B[0]}|"+",".join(map(str,bad)))
print(S);assert len(S)==1;save(11,2,S[0]);nxt(12)
