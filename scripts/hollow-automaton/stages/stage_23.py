from lib import *
x=load(23,1)["inscriptions.json"];Al=x["alphabet"]
def ed(a,b):
    p=list(range(len(b)+1))
    for i,c in enumerate(a,1):
        q=[i]
        for j,d in enumerate(b,1):q.append(min(p[j]+1,q[-1]+1,p[j-1]+(c!=d)))
        p=q
    return p[-1]
def nb(s):
    for i in range(len(s)+1):
        for c in Al:yield s[:i]+c+s[i:]
        if i<len(s):
            yield s[:i]+s[i+1:]
            for c in Al:
                if c!=s[i]:yield s[:i]+c+s[i+1:]
out={}
for r in x["records"]:
    C=r["copies"];sc=lambda s:sum(max(0,ed(s,c)-2)*10+ed(s,c) for c in C)
    fr={c:sc(c) for c in C};seen=dict(fr);hit=None
    for _ in range(8):
        new={}
        for s in sorted(fr,key=fr.get)[:4]:
            for t in set(nb(s)):
                if t not in seen:seen[t]=new[t]=sc(t)
        for t in new:
            if len(t)==23 and zlib.crc32(t.encode())==r["crc32"] and all(ed(t,c)<=2 for c in C):hit=t
        if hit:break
        fr=new
    print(r["index"],hit);out[r["index"]]=hit
save(23,1,"".join(out[i] for i in sorted(out)))
x=load(23,2)["binary-calibration.json"];w=20;T=x["traces"];rows=[]
def wht(a):
    h=1
    while h<len(a):
        a=a.reshape(-1,2,h);a=np.stack([a[:,0]+a[:,1],a[:,0]-a[:,1]],1).reshape(-1);h*=2
    return a
for b in range(w):
    a=np.zeros(1<<w,dtype=np.int32)
    for u,v in T:a[u]+=1-2*(v>>b&1)
    a=wht(a);m=int(np.abs(a).argmax());e=(len(T)-abs(int(a[m])))//2;s=np.partition(np.abs(a),-2)[-2];rows.append((m,int(a[m]<0)));print(b,e,int(s),end="; ")
o=[]
for y in x["capture"]:
    s,rk=gf2([m|((y>>b&1)^c)<<w for b,(m,c) in enumerate(rows)],w);assert rk==w;o.append(f"{s:05x}")
print();print(o[:5]);save(23,2,",".join(o));nxt(24)
