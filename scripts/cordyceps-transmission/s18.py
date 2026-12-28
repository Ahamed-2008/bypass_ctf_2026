import sys;sys.path.insert(0,'.')
from lib import *
q=load(18);d=J(q[0]);r=J(q[0],'ring.json');P=1000003
T=[(x[1:]+[1],y-x[0]) for x,y in d['trials']];print(len(T))
while 1:
    t=random.sample(T,9);X=msolve([a for a,_ in t],[[b] for _,b in t],P)
    if not X:continue
    k=[(v[0]+P//2)%P-P//2 for v in X]
    if sum(sum(a*b for a,b in zip(x,k))!=y for x,y in T)<=d['faults']:break
print(k);S=r['samples'];n=len(S);A=None
for s in range(n):
    h=r['history_oldest_first'][:];m=[]
    for y in S[s:]+S[:s]:
        v=y-k[8]-sum(k[i]*h[-1-i] for i in range(8))
        if not 0<v<128:break
        m.append(v);h.append(v)
    else:
        if zlib.crc32(bytes(m))==r['message_crc32']:A=bytes(m).decode()+'|'+','.join(map(str,[1]+k))
print(A)
d=J(q[1]);P=d['modulus'];n=d['order'];E=[(t[:n][::-1],t[n]) for t in d['traces']]
while 1:
    t=random.sample(E,n);X=msolve([a for a,_ in t],[[b] for _,b in t],P)
    if not X:continue
    c=[v[0] for v in X]
    if sum(sum(a*b for a,b in zip(x,c))%P==y for x,y in E)>35:break
w=[]
for t in d['traces']:
    h=t[:n]
    for _ in t[n:]:h.append(sum(a*b for a,b in zip(c,h[::-1]))%P)
    w.append(sum(a!=b for a,b in zip(h,t)))
print(Counter(w));h=d['terminal_seed'][:]
for _ in range(d['forecast_count']):h.append(sum(a*b for a,b in zip(c,h[::-1]))%P)
save(18,A,','.join(map(str,c))+'|'+','.join(map(str,h[n:])))
