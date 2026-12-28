import json,collections,time
q=json.load(open('rec11_0/short-reads.json'));print({k:v for k,v in q.items() if k!='reads'});br=json.load(open('rec11_0/paired-reads.json'))['bridges']
rc=lambda s:s[::-1].translate(str.maketrans('ACGT','TGCA'));can=lambda s:min(s,rc(s))
c=collections.Counter(can(r) for r in q['reads']);m={k:round(v/q['nominal_depth']) for k,v in c.items()};m={k:v for k,v in m.items() if v};L=q['length'];print(sum(m.values()),collections.Counter(m.values()))
a=q['anchor'];S=[];rem=dict(m);rem[can(a)]-=1;s=list(a);t0=time.time();st=[iter('ACGT')];used=[]
def ok(z):
    zz=z+z[:80]
    P=[]
    for b in br:
        f=False
        for l,r in((b['left'],b['right']),(rc(b['right']),rc(b['left']))):
            for i in range(L):
                if zz.startswith(l,i) and zz.startswith(r,i+b['start_distance']):f=True
        if not f:return False
    return True
tot=0
while st and time.time()-t0<250:
    # windows placed=len(used)+1
    if len(used)+1==L:
        z=''.join(s)
        if z[L:]==z[:16]:
            tot+=1
            if ok(z[:L]):S.append(z[:L])
        adv=False
    else:
        adv=False
        for b in st[-1]:
            k=can(''.join(s[-16:])+b)
            if rem.get(k,0)>0:
                rem[k]-=1;used.append(k);s.append(b);st.append(iter('ACGT'));adv=True;break
    if not adv:
        st.pop()
        if used:rem[used.pop()]+=1;s.pop()
print('circuits',tot,'valid',len(S),len(set(S)),'done',not st)
d=json.load(open('rec11_1/alignment.json'));A,B=d['first'],d['second'];n,w=len(A),len(B);F=[[0]*(w+1) for _ in range(n+1)]
I=float('inf')
def opts(i,j):
    o=[]
    if i<n:o.append((d['deletion'][A[i]]+F[i+1][j],'D'))
    if j<w:o.append((d['insertion'][B[j]]+F[i][j+1],'I'))
    if i<n and j<w:o.append((d['substitution'][A[i]][B[j]]+F[i+1][j+1],'M'))
    return o
for i in range(n,-1,-1):
    for j in range(w,-1,-1):
        if (i,j)!=(n,w):F[i][j]=min(opts(i,j))[0]
i=j=0;o=''
while (i,j)!=(n,w):
    x=min(opts(i,j))[1];o+=x;i+=x in'DM';j+=x in'IM'
print(F[0][0],o);assert len(set(S))==1
json.dump([S[0],f'{F[0][0]}|{o}'],open('ans11.json','w'))