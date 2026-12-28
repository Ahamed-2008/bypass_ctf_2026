import json,collections
C=collections.Counter;d=json.load(open('rec14_0/parallel-corpus.json'));T={'ak':'past','um':'present','es':'future'};N=collections.defaultdict(C);V=collections.defaultdict(C)
def ps(u):
    r={}
    for w in u.split():
        if w[-2:] in T and w[:2] not in('qu','za'):r['v']=(w[:-2],T[w[-2:]])
        elif w[:2]=='qu':r['s']=w[2:]
        elif w[:2]=='za':r['o']=w[2:]
        else:raise Exception(w)
    assert len(r)==3,u;return r
for e in d['examples']:
    r=ps(e['utterance']);g=e['gloss'];assert r['v'][1]==g[5]
    for k,i in(('s',0),('o',3)):
        N[r[k]][g[i],g[i+1]]+=1
    V[r['v'][0]][g[2]]+=1
def pick(c,q):return [x for x in c if q not in x]
for f,c in sorted(N.items()):print(f,dict(c))
for f,c in V.items():print(f,dict(c))
nm={};
for f,c in N.items():
    k=[x for x in c if x[0]!='?'];assert len(k)<=1,(f,c);nm[f]=k[0] if k else None
vb={f:[x for x in c if x!='?'][0] for f,c in V.items()};o=[]
for q in d['queries']:
    r=ps(q);s,b=nm.get(r['s']),nm.get(r['o']);
    if not(s and b):print('UNK',q,s,b);continue
    o.append('-'.join([*s,vb[r['v'][0]],*b,r['v'][1]]))
print(len(o));json.dump(['|'.join(o),json.load(open('a14b.json'))],open('ans14.json','w'))