from lib import *
x=load(25,1)["observations.json"];v=[int(t) for t in x["terminal"]]
for i,j,c in reversed(x["operations"]):v[i]-=c*v[j]**2
a=",".join(map(str,v));print(a)
if chk(a,x["answer_sha256"]):save(25,1,a)
r=raw(25,2);card=r["directory-card.json"];n=card["blocks"];B=defaultdict(set)
for k,b in r.items():
    if not k.endswith(".bin"):continue
    for rev in "AB":
        if rev=="A":pt,o=b[0],b[1];L=int.from_bytes(b[2:4],"little");c=int.from_bytes(b[4:8],"little")
        else:c=int.from_bytes(b[:4],"big");o,pt=b[4],b[5];L=int.from_bytes(b[6:8],"big")
        if L!=len(b)-8 or L%2:continue
        w=(pt^(o*29))&255;q=bytes(z^w for z in b[8:]);d=b""
        for i in range(0,L,2):
            ct,vl=(q[i],q[i+1]) if rev=="A" else (q[i+1],q[i])
            if ct==0:break
            d+=bytes([vl])*ct
        else:
            p=0;u=bytearray()
            for z in d:p^=z;u.append(p)
            if zlib.crc32(u)==c:B[o].add((c,pt,bytes(u)))
print({o:len(v) for o,v in B.items()})
# forward DP count/enumerate with pruning by reachability
from functools import lru_cache
@lru_cache(None)
def reach(i,tag): # block i could have parent tag
    if i<0:return tag==0
    return any(c&255==tag and reach(i-1,pt) for c,pt,_ in B[i%8])
cnt=0;done=False
def rec(i,node,acc):
    global cnt,done
    if done:return
    c,pt,u=node;acc=[u]+acc
    if i==0:
        if pt==0:
            cnt+=1;m=b"".join(acc)
            if hashlib.sha256(m).hexdigest()==card["archive_sha256"]:done=True;print("found",cnt,m[:80]);save(25,2,m.decode())
        return
    for q in B[(i-1)%8]:
        if q[0]&255==pt and (q[1]==0 if i==1 else reach(i-2,q[1])):rec(i-1,q,acc)
for q in B[(n-1)%8]:
    if q[0]==card["terminal_crc32"]:rec(n-1,q,[])
print(cnt,done)
if done:nxt(26)
