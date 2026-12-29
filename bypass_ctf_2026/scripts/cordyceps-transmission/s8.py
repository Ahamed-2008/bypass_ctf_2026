import sys;sys.path.insert(0,'.')
from lib import *
q=load(8);d=J(q[0]);A=None
for P in range(5,11):
    for a in range(251):
        cl=[Counter() for _ in range(P)];st=Counter()
        for m,c in d['probes']:
            st[(c[0]-m[0])%251]+=1
            for i in range(1,len(m)):cl[i%P][(c[i]-m[i]-a*c[i-1])%251]+=1
        good=sum(x.most_common(1)[0][1] for x in cl);tot=sum(sum(x.values()) for x in cl)
        if good>=tot-4:
            k=[x.most_common(1)[0][0] for x in cl];s0=st.most_common(1)[0][0];t=d['target']
            m=bytes([(t[0]-s0)%251]+[(t[i]-k[i%P]-a*t[i-1])%251 for i in range(1,len(t))])
            print(P,a,good,tot,m,sha(m)==d['answer_sha256'])
            if sha(m)==d['answer_sha256']:A=m
d=J(q[1]);bl=[(p[i:i+7],c[i:i+7]) for p,c in d['probes'] for i in range(0,len(p),7)]
perm=[];S={}
for j in range(7):
    for p in range(7):
        mp={};
        if all(mp.setdefault(x[p],y[j])==y[j] for x,y in bl):perm.append(p);S.update(mp)
print(perm,len(S));I={v:k for k,v in S.items()}
o=''
for i in range(0,len(d['target']),7):
    b=['?']*7
    for j in range(7):b[perm[j]]=I.get(d['target'][i+j],'?')
    o+=''.join(b)
o=o[:d['length']];print(o,sha(o)==d['answer_sha256']);save(8,A,o)
