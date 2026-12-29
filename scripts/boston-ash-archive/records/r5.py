import json,zlib
d=json.load(open('rec05_0/schedule.json'));J=d['jobs'];S={(0,0):(0,())}
for c,C in enumerate(d['crews']):
    O=[]
    for a in range(14):
        for b in range(14):
            if a==b or d['fees'][c][a] is None or d['fees'][c][b] is None:continue
            s=max(J[a]['earliest'],C['ready']+d['initial_travel'][c][a]);f=s+J[a]['duration'];t=max(J[b]['earliest'],f+d['transfer_time'][a][b]);g=t+J[b]['duration']
            if f>J[a]['latest_finish'] or g>J[b]['latest_finish']:continue
            r=0;m=lambda x,y:((1<<(y-x))-1)<<x
            if J[a]['equipment']:r|=m(s,f)
            if J[b]['equipment']:
                if r&m(t,g):continue
                r|=m(t,g)
            O.append((1<<a|1<<b,r,d['fees'][c][a]+d['fees'][c][b]+d['transfer_fee'][a][b]+d['initial_travel'][c][a]*d['travel_charge'],(a,b)))
    N={}
    for (j,r),(co,v) in S.items():
        for x,y,z,p in O:
            if j&x or r&y:continue
            k=(j|x,r|y);q=(co+z,v+(p,))
            if k not in N or q<N[k]:N[k]=q
    S=N;print(c,len(O),len(S))
co,v=min(S.values());A1='|'.join(f'C{c:02}:J{a:02}>J{b:02}' for c,(a,b) in enumerate(v))+f'|{co}';print(A1)
k=json.load(open('rec05_1/known-experiments.json'));par=[bin(i).count('1')&1 for i in range(32)];M=[]
for ch in range(3):
    R=[]
    for m in range(1,32):
        for p in(0,1):
            e=n=0
            for t in k['training']:
                h=0
                for i,b in enumerate(t['input']):
                    x=h<<1|int(b);e+=(par[x&m]^p)!=int(t['output'][3*i+ch]);n+=1;h=x&15
            R.append((e,m,p))
    R.sort();print(R[:2],n);M.append(R[0])