import json,itertools,numpy as np
recs=json.load(open('x/short_records.json'))['records']
A=[];S=[];first=[]
for r in recs:
    s=r['start_windows']
    for t,w in enumerate(r['windows_after_each_press']):
        A.append(s+[1,t]);S.append({i for i in range(10) if s[i]!=w[i]});s=w
A=np.array(A)
def sols(p,nv,eqs):
    # brute affine solve mod p
    M=[list(A[i][:nv]%p)+[b%p] for i,b in eqs];piv=[];r=0
    for c in range(nv):
        k=next((i for i in range(r,len(M)) if M[i][c]%p),None)
        if k is None: continue
        M[r],M[k]=M[k],M[r];inv=pow(int(M[r][c]),-1,p);M[r]=[int(x)*inv%p for x in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][c]: f=M[i][c];M[i]=[(x-f*y)%p for x,y in zip(M[i],M[r])]
        piv.append(c);r+=1
    if any(m[-1]%p for m in M[r:]): return
    free=[c for c in range(nv) if c not in piv]
    for v in itertools.product(range(p),repeat=len(free)):
        x=[0]*nv
        for c,y in zip(free,v): x[c]=y
        for i,c in enumerate(piv): x[c]=(M[i][-1]-sum(M[i][f]*x[f] for f in free))%p
        yield x
for nv in (11,12):
    sg=[(i,min(s)) for i,s in enumerate(S) if len(s)==1]
    s2=list(sols(2,nv,sg));s5=list(sols(5,nv,sg));print(nv,len(s2),len(s5))
    ok5=[]
    for x in s5:
        v=A[:,:nv]@np.array(x)%5
        if all(any(e%5==a for e in s) for a,s in zip(v,S)): ok5.append((x,v))
    ok2=[(x,A[:,:nv]@np.array(x)%2) for x in s2]
    print('mod5 ok',len(ok5),[list(x) for x,_ in ok5[:5]])
    for x,v in ok5:
        for y,u in ok2:
            src=[next(e for e in range(10) if e%5==a and e%2==b) for a,b in zip(v,u)]
            if all(e in s for e,s in zip(src,S)): print('HIT',[next(e for e in range(10) if e%5==a and e%2==b) for a,b in zip(x,y)],src)