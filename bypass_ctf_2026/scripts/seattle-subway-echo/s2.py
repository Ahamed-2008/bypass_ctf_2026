import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 2: Prism Matrix + Broken Telegraph
import json,random,zlib,itertools,collections
from lib import solve_mod,matinv
R=json.load(open(sys.argv[1]))
o={x['name']:x['json'] for x in R[0]['observations']};C=o['calibration.json'];K=o['capture.json'];p=C['modulus']
perm=collections.Counter(tuple(l['canonical'].index(e) for e in l['exported']) for l in C['channel_labels']).most_common(1)[0][0]
unp=lambda e:[e[perm.index(i)] for i in range(6)]
S=[(s['id'],s['stimulus'],unp(s['exported'])) for s in C['samples']]
while True:
    T=random.sample(S,7)
    rows=[solve_mod([x+[1] for _,x,_ in T],[y[i] for *_,y in T],p) for i in range(6)]
    if None in rows: continue
    f=lambda x:[(sum(a*b for a,b in zip(r,x+[1])))%p for r in rows]
    bad=[i for i,x,y in S if f(x)!=y]
    if len(bad)==C['sample_faults']: break
A=[r[:6] for r in rows];b=[r[6] for r in rows];Ai=matinv(A,p)
prev=K['initial_feedback'];pt=[]
for blk in K['blocks']:
    c=unp(blk);z=[(ci-bi)%p for ci,bi in zip(c,b)];x=[sum(a*v for a,v in zip(r,z))%p for r in Ai]
    pt+=[(xi-pi)%p for xi,pi in zip(x,prev)];prev=c
s=''.join(K['alphabet'][i] for i in pt)
n=next(n for n in range(len(s),0,-1) if zlib.crc32(s[:n].encode())==K['crc32'])
a1=s[:n]+'|'+','.join(sorted(bad))
T=R[1]['observations'][0]['json'];bits=T['transmitted_bits'];L=len(bits)
unk=sorted(k for k,v in T['partial_lengths'].items() if v is None)
def code(lens):
    items=sorted(lens.items(),key=lambda kv:(kv[1],kv[0]));c=0;pl=items[0][1];d={}
    for ch,l in items:
        c<<=(l-pl);pl=l;d[format(c,'0%db'%l)]=ch;c+=1
    return d
lanes=[(L-k+3)//4 for k in range(4)]
def deint(t):
    out=[None]*L;pos=0
    for k in range(4):
        for j in range(lanes[k]): out[k+4*j]=t[pos];pos+=1
    return ''.join(out)
def decode(d,s):
    r=[];cur=''
    for ch in s:
        cur+=ch
        if cur in d: r.append(d[cur]);cur=''
        if len(cur)>12: return None
    return ''.join(r) if cur=='' else None
fl=lambda s,a,n:s[:a]+''.join('1' if c=='0' else '0' for c in s[a:a+n])+s[a+n:]
B=[[(a,n) for n in T['burst_lengths'] for a in range(w[0],w[1]-n+1)] for w in T['burst_windows']]
for pm in set(itertools.permutations(T['erased_length_multiset'])):
    lens={k:v for k,v in T['partial_lengths'].items() if v is not None};lens.update(zip(unk,pm))
    if sum(2**-l for l in lens.values())>1: continue
    d=code(lens)
    for b1 in B[0]:
        for b2 in B[1]:
            m=decode(d,deint(fl(fl(bits,*b1),*b2)))
            if m and len(m)==T['plaintext_length'] and zlib.crc32(m.encode())==T['crc32']:
                a2=f"{m}|{b1[0]}:{b1[1]},{b2[0]}:{b2[1]}|"+','.join(f'{k}:{lens[k]}' for k in unk)
print(json.dumps([a1,a2]))
