import json,collections
d=json.load(open('rec06_0/seating.json'));N=d['names'];by=collections.defaultdict(list)
for c in d['constraints']:by[max(N.index(c['a']),N.index(c['b']))].append(c)
S=[]
def go(i,q):
    if i==10:S.append(','.join(sorted(q,key=q.get)));return
    for p in range(10):
        if p in q.values():continue
        q[N[i]]=p;ok=1
        for c in by[i]:
            D=abs(q[c['a']]-q[c['b']]);k=c['kind'];v=c['value']
            if not {'before':q[c['a']]<q[c['b']],'distance':D==v,'parity':D%2==v,'gap':D>=v}[k]:ok=0;break
        if ok:go(i+1,q)
        del q[N[i]]
go(0,{});print(S)
d=json.load(open('rec06_1/echo-ranges.json'));P=collections.defaultdict(list)
for a,b,v in d['replicates']:P[tuple(sorted((a,b)))].append(v)
M={k:collections.Counter(v).most_common(1)[0] for k,v in P.items()};print(collections.Counter(n for _,n in M.values()))
cl={l:frozenset([l]) for l in d['leaves']};o=[]
for h in sorted({v for v,_ in M.values()}):
    ps=[k for k,(v,_) in M.items() if v==h];s={cl[x] for p in ps for x in p};u=frozenset().union(*s);assert len(s)==2,(h,len(s));a,b=s;assert len(ps)==len(a)*len(b)
    for x in u:cl[x]=u
    o.append(f'{h}:'+','.join(sorted(u)))
print(len(o));json.dump([S[0],';'.join(o)],open('ans06.json','w'))