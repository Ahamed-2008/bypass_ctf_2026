"""Scarred Inscription"""
from lib import *
x=load()["inscriptions.json"];Al=x["alphabet"]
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
save("".join(out[i] for i in sorted(out)))
