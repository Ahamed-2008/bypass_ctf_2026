import json,hashlib,zlib,itertools
from collections import Counter
o=json.load(open('r2.json'))['cryptograms']
E=o[0]['observations'][0]['json'];T=o[0]['observations'][1]['json'];sy=E['symbols']
ex=[(e['gloss'],e['encoded']) for e in E['examples']]
def opts(g,s):
    r=[]
    for a in(2,3,4):
        for b in(2,3,4):
            c=len(s)-a-b
            if 2<=c<=4:
                p=(s[:a],s[a:a+b],s[a+b:]);
                if all((g[i]==g[j])==(p[i]==p[j]) for i,j in((0,1),(0,2),(1,2))):r.append(p)
    return r
O=[(g,opts(g,s)) for g,s in ex]
D={c:None for c in sy}
def prop(D,O):
    ch=True
    while ch:
        ch=False;N=[]
        for g,ps in O:
            ps=[p for p in ps if all(D[c] is None or w in D[c] for c,w in zip(g,p))]
            if not ps:return None
            N.append((g,ps))
            for i,c in enumerate(g):
                s={p[i] for p in ps};n=s if D[c] is None else D[c]&s
                if n!=D[c]:D[c]=n;ch=True
        O=N
        for c in D:
            if D[c] and len(D[c])==1:
                w=next(iter(D[c]))
                for e in D:
                    if e!=c and D[e]:
                        n={x for x in D[e] if not x.startswith(w) and not w.startswith(x)}
                        if n!=D[e]:D[e]=n;ch=True
                        if not n:return None
    return D,O
sols=[]
def go(D,O):
    r=prop(dict(D),O)
    if not r:return
    D,O=r;u=[c for c in D if len(D[c])>1]
    if not u:sols.append({c:next(iter(D[c])) for c in D});return
    c=min(u,key=lambda c:len(D[c]))
    for w in D[c]:go({**D,c:{w}},O)
go(D,O);print('sols',len(sols))
for s in sols:
    inv={v:k for k,v in s.items()};m='';b=''
    for ch in T['encoded']:
        b+=ch
        if b in inv:m+=inv[b];b=''
    if not b and len(m)==T['symbol_count'] and zlib.crc32(m.encode())==T['crc32']:A=m+'|'+','.join(s[c] for c in sy);print('crc ok')
d=o[1]['observations'][0]['json'];pr=d['probes'];mp=[]
for q in range(8):
    mp.append(max((sum((x>>p&1)^(y>>q&1)^m==0 for x,y in pr),p,m) for p in range(8) for m in(0,1)))
print(mp)
ns=[]
for w in d['channel']:
    x=0
    for q,(n,p,m) in enumerate(mp):x|=((w>>q&1)^m)<<p
    b=[0]+[x>>i&1 for i in range(7)];s=0
    for i in range(1,8):
        if b[i]:s^=i
    if s:b[s]^=1
    ns.append(b[3]*8+b[5]*4+b[6]*2+b[7])
B=bytes(ns[i]*16+ns[i+1] for i in range(0,96,2));print(B,hashlib.sha256(B).hexdigest()==d['answer_sha256'])
open('a2.txt','w').write(A+'\n'+B.decode())
