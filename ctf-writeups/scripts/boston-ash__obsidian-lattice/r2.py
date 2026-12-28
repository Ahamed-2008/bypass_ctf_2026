import json,itertools,zlib,collections
d=json.load(open('rec02_0/chronology.json'));pre=d['precedence'];opts=[]
for g,G in enumerate(d['groups']):
    m=sorted(G['members']);o=[]
    for p in itertools.permutations(range(4*g,4*g+4)):
        q=dict(zip(m,p))
        if sum((i+1)*x for i,x in enumerate(p))==G['weighted'] and all(q[a]<q[b] for a,b in pre if a in q and b in q):o.append(q)
    opts.append(o)
S=[]
for v in itertools.product(*opts):
    q={k:x for t in v for k,x in t.items()}
    if all(q[a]<q[b] for a,b in pre):
        s=','.join(sorted(q,key=q.get))
        if zlib.crc32(s.encode())==d['order_crc32']:S.append(s)
print(len(S),S)
d=json.load(open('rec02_1/inventory.json'));I=d['items'];h=18
def en(it):
    r=[(0,0,0,0)]
    for i,x in enumerate(it): r+=[(a+x['mass'],b+x['flux'],c+(1<<(6*x['class'])),m|1<<i) for a,b,c,m in r]
    return r
T=(d['total_mass'],d['total_flux'],sum(n<<(6*i) for i,n in enumerate(d['class_counts'])))
L={(a,b,c):m for a,b,c,m in en(I[:h])};R=[]
for a,b,c,m in en(I[h:]):
    k=(T[0]-a,T[1]-b,T[2]-c)
    if k in L:R.append(','.join(sorted([I[i]['id'] for i in range(h) if L[k]>>i&1]+[I[h+i]['id'] for i in range(18) if m>>i&1])))
print(R);json.dump([S[0],R[0]],open('ans02.json','w'))