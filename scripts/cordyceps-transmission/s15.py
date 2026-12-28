import sys;sys.path.insert(0,'.')
from lib import *
q=load(15);d=J(q[0]);print(d['packing'],d['answer_sha256'][:8]);W=d['width'];pr=d['probes'];F=[]
for i in range(W):
    lo=(1<<i)-1;found=[]
    cand=[(0,0)] if i<2 else list(itertools.combinations(range(i),2))
    for a,b in cand:
        def rows(N):
            return [((x&lo)|1<<i,((x>>i^y>>i)&1)^((x>>a&x>>b&1) if i>=2 else 0)) for x,y in N]
        pv={};bad=0
        for m,r in rows(pr):
            for p,(pm,pb) in pv.items():
                if m>>p&1:m^=pm;r^=pb
            if m:
                k=m.bit_length()-1
                for p in pv:
                    if pv[p][0]>>k&1:pv[p]=(pv[p][0]^m,pv[p][1]^r)
                pv[k]=(m,r)
            elif r:bad=1;break
        if not bad:found.append((a,b,sum(v[1]<<p for p,v in pv.items()),len(pv)))
    if len(found)!=1:print(i,len(found))
    F.append(found[0] if found else None)
if None in F:sys.exit('noise')
o=[]
for y in d['target']:
    x=0
    for i,(a,b,s,_) in enumerate(F):
        v=(y>>i&1)^(s>>i&1)^par(x&s&((1<<i)-1))^((x>>a&x>>b&1) if i>=2 else 0);x|=v<<i
    o.append(x)
for e in('little','big'):
    B=b''.join(x.to_bytes(3,e) for x in o)
    for B in (B,B.rstrip(b'\0')):
        if sha(B)==d['answer_sha256']:A=B;print(B)
d=J(q[1]);n=d['original_length'];al=d['alphabet'];out=[]
def lev(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        c=[i]
        for j,y in enumerate(b,1):c.append(min(p[j]+1,c[-1]+1,p[j-1]+(x!=y)))
        p=c
    return p[-1]
for r in sorted(d['records'],key=lambda r:r['index']):
    S=set()
    for c in r['copies']:
        if len(c)==n+1:Z={c[:i]+c[i+1:] for i in range(n+1)}
        else:Z={c[:i]+h+c[i:] for i in range(n) for h in al}
        for z in Z:
            if len(c)==n+1:
                for i in range(n):
                    for h in al:
                        w=z[:i]+h+z[i+1:]
                        if zlib.crc32(w.encode())==r['crc32']:S.add(w)
        S={w for w in S if all(lev(w,k)<=2 for k in r['copies'])}
        if S:break
    print(r['index'],S);out.append(S.pop())
save(15,A,''.join(out))
