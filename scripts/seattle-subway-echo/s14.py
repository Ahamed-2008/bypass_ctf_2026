import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 14: Unglossed Register + Trellis Echo
import json,zlib,itertools
R=json.load(open(sys.argv[1]))
o={x['name']:x['json'] for x in R[0]['observations']};L=o['compound-lexicon.json']
ex=[(e['gloss'],e['encoded']) for e in L['examples']]
syms=sorted(set(''.join(g for g,_ in ex)));cand={s:None for s in syms}
def splits(g,e):
    for ls in itertools.product((2,3,4),repeat=3):
        if sum(ls)!=len(e): continue
        p=0;parts=[]
        for l in ls: parts.append(e[p:p+l]);p+=l
        ok=True;m={}
        for s,c in zip(g,parts):
            if (cand[s] is not None and c not in cand[s]) or m.setdefault(s,c)!=c: ok=False;break
        if ok: yield parts
changed=True
while changed:
    changed=False
    for g,e in ex:
        use={s:set() for s in set(g)}
        for parts in splits(g,e):
            for s,c in zip(g,parts): use[s].add(c)
        for s,v in use.items():
            if cand[s]!=v and (cand[s] is None or v<cand[s]): cand[s]=v;changed=True
assert all(len(v)==1 for v in cand.values())
dic={s:next(iter(v)) for s,v in cand.items()};inv={v:k for k,v in dic.items()}
LI=o['long-inscription.json'];out='';cur=''
for ch in LI['encoded']:
    cur+=ch
    if cur in inv: out+=inv[cur];cur=''
assert len(out)==LI['symbol_count'] and zlib.crc32(out.encode())==LI['crc32']
a1=out+'|'+','.join(dic[s] for s in L['symbols'])
o={x['name']:x['json'] for x in R[1]['observations']};K=o['known-experiments.json'];C=o['capture.json']
par=lambda z:bin(z).count('1')&1
def enc(bits,m,pp):
    h=0;o=[]
    for b in bits: x=(h<<1)|b;o.append(par(x&m)^pp);h=x&15
    return o
ms=[];pol=[]
for j in range(3):
    s=max((sum(int(tr['output'][3*i+j])==v for tr in K['training'] for i,v in enumerate(enc([int(c) for c in tr['input']],m,pp))),m,pp) for m in range(1,32) for pp in (0,1))
    ms.append(s[1]);pol.append(s[2])
y=[int(c) for c in C['encoded']];n=len(y)//3
INF=10**9;cost=[0]+[INF]*15;bp=[]
for t in range(n):                         # hard-decision Viterbi
    nc=[INF]*16;nb=[None]*16
    for h in range(16):
        if cost[h]>=INF: continue
        for b in (0,1):
            x=(h<<1)|b;e=sum((par(x&m)^pp)!=y[3*t+j] for j,(m,pp) in enumerate(zip(ms,pol)))
            if cost[h]+e<nc[x&15]: nc[x&15]=cost[h]+e;nb[x&15]=(h,b)
    cost=nc;bp.append(nb)
s=0;bits=[]
for t in range(n-1,-1,-1): h,b=bp[t][s];bits.append(b);s=h
bits=bits[::-1][:-C['tail_bits']]
by=bytes(int(''.join(map(str,bits[i:i+8])),2) for i in range(0,len(bits),8));msg=by[:-4]
assert zlib.crc32(msg)==int.from_bytes(by[-4:],'big')
print(json.dumps([a1,msg.decode()+'|'+','.join(map(str,ms))+'|'+''.join(map(str,pol))]))
