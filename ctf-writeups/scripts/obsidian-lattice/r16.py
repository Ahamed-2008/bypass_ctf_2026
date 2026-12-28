import json,hashlib,collections,functools
C=collections.Counter
d=json.load(open('rec16_0/observations.json'));P=d['probes'];M=[]
for i in range(7):M.append(max((C(y[i]^x[j] for x,y in P).most_common(1)[0][::-1]+(j,) for j in range(7))))
print(M);o=[]
for t in d['target']:
    r=[None]*7
    for i,(_,m,j) in enumerate(M):
        if t[i] is not None:r[j]=t[i]^m
    k=r.index(None);r[k]=functools.reduce(lambda a,b:a^b,[v for v in r if v is not None]);o+=r[:6]
A=bytes(o).decode('latin1');print(A,hashlib.sha256(A.encode()).hexdigest()==d['answer_sha256'])
d=json.load(open('rec16_1/clock-register.json'));print({k:(len(v) if hasattr(v,'__len__') else v) for k,v in d.items()},d['events'][:2])
T=collections.defaultdict(list)
for r in d['calibration']:T[r['device']].append((r['reference'],r['raw']))
K={}
for D,R in sorted(T.items()):
    b=[]
    for g in range(1,30):
        for p in range(2,1500):
            v,n=C(y-g*t-t//p for t,y in R).most_common(1)[0]
            if n>=len(R)-6:b.append((n,g,v,p))
    b.sort(reverse=True);print(D,len(R),b[:4]);K[D]=b[0][1:]
ev=[]
for e in d['events']:
    g,b,p=K[e['device']];h=[t for t in range(0,20000) if g*t+b+t//p==e['raw']];assert len(h)==1,(e,h);ev.append((h[0],e.get('id') or e.get('event')))
assert len({t for t,_ in ev})==len(ev);print(min(ev),max(ev))
B=','.join(i for _,i in sorted(ev))+'|'+';'.join(f'{D}:{g},{b},{p}' for D,(g,b,p) in sorted(K.items()))
print(B[-200:]);json.dump([A,B],open('ans16.json','w'))