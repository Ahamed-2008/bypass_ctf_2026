"""Residue Chronicle"""
from lib import *
from sympy.ntheory.modular import crt
r=raw();K={}
for c in r["channel-calibration.json"]["channels"]:
    p=c["modulus"];tv=c["test_vectors"];B=[]
    for (a,b),(e,f) in itertools.combinations(tv,2):
        if (a-e)%p:
            g=(b-f)*pow(a-e,-1,p)%p;q=(b-g*a)%p;B.append((sum((g*u+q)%p==w for u,w in tv),g,q))
    n,g,q=max(B);assert n==len(tv)-2 and g;K[c["channel"]]=(p,g,q)
R={}
for z in r["captures.json"]["records"]:
    p,g,q=K[z["channel"]];R[z["channel"]]=(p,(z["captured"]-q)*pow(g,-1,p)%p)
ch=sorted(R);rg=random.Random(1)
while 1:
    s=rg.sample(ch,16);N=int(crt([R[c][0] for c in s],[R[c][1] for c in s])[0])
    if N<2**150:
        bad=[c for c in ch if N%R[c][0]!=R[c][1]]
        if len(bad)==5:break
print(hashlib.sha256(N.to_bytes(19,"big")).hexdigest()==r["captures.json"]["sha256"]);a=f"{N}|"+",".join(bad);print(a);save(a)
