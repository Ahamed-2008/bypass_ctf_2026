import sys;sys.path.insert(0,'.')
from lib import *
q=load(12);d=J(q[0]);t=d['transmitted_bits'];n=len(t);L=d['lanes'];A=None
pos=[i for l in range(L) for i in range(l,n,L)]
miss=sorted(k for k,v in d['partial_lengths'].items() if v is None)
W=[[(s,l) for l in d['burst_lengths'] for s in range(a,b-l+1)] for a,b in d['burst_windows']]
for pm in set(itertools.permutations(d['erased_length_multiset'])):
    ln={**d['partial_lengths'],**dict(zip(miss,pm))};S=sorted((l,c) for c,l in ln.items());D={};c=0;pl=S[0][0]
    for i,(l,ch) in enumerate(S):
        if i:c=(c+1)<<(l-pl)
        D[format(c,'0%db'%l)]=ch;pl=l
    for a in W[0]:
        for b in W[1]:
            u=list(t)
            for s,l in(a,b):
                for i in range(s,s+l):u[i]='10'[int(u[i])]
            r=['']*n
            for k,i in enumerate(pos):r[i]=u[k]
            o=[];w=''
            for x in r:
                w+=x
                if w in D:o.append(D[w]);w=''
                elif len(w)>12:break
            if w or len(o)!=d['plaintext_length']:continue
            m=''.join(o)
            if zlib.crc32(m.encode())==d['crc32']:A=f"{m}|{a[0]}:{a[1]},{b[0]}:{b[1]}|"+','.join(f"{k}:{ln[k]}" for k in miss);print(A)
E_=[1]*510;Lg=[0]*256;x=1
for i in range(255):
    E_[i]=E_[i+255]=x;Lg[x]=i;x^=(x<<1)^(0x11b if x&128 else 0);x&=0xff if x<256 else 0x1ff
mul=lambda a,b:E_[Lg[a]+Lg[b]] if a and b else 0
gi=lambda a:E_[255-Lg[a]]
def gs(rows,m):
    M=[r[:] for r in rows];r=0
    for c in range(m):
        p=next((i for i in range(r,len(M)) if M[i][c]),None)
        if p is None:return None
        M[r],M[p]=M[p],M[r];v=gi(M[r][c]);M[r]=[mul(v,z) for z in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][c]:f=M[i][c];M[i]=[a^mul(f,b) for a,b in zip(M[i],M[r])]
        r+=1
    return [M[i][m] for i in range(m)]
d=J(q[1]);w=len(d['probes'][0][0]);R=[];er=0
dot=lambda s,x:__import__('functools').reduce(lambda a,b:a^b,(mul(u,v) for u,v in zip(s,x)))
for k in range(w):
    b=(99,)
    for _ in range(3000):
        s=gs([x+[1,y[k]] for x,y in random.sample(d['probes'],w+1)],w+1)
        if s:
            e=sum(dot(s,x+[1])!=y[k] for x,y in d['probes']);b=min(b,(e,s))
            if e<=4:break
    R.append(b[1]);er+=b[0]
print('err',er)
B=b''.join(bytes(gs([R[k][:w]+[y[k]^R[k][w]] for k in range(w)],w)) for y in d['target']).rstrip(b'\0')
print(B,sha(B)==d['answer_sha256']);save(12,A,B)
