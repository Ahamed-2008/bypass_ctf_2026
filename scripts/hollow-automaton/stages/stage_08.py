from lib import *
from sympy.ntheory.modular import crt
x=load(8,1)["echo-ranges.json"];d=defaultdict(list)
for a,b,h in x["replicates"]:d[min(a,b),max(a,b)].append(h)
D={}
for k,v in d.items():
    c=Counter(v).most_common(2);assert len(v)==7 and c[0][1]>=5,(k,v);D[k]=c[0][0]
cl={l:frozenset([l]) for l in x["leaves"]};out=[]
for h in sorted(set(D.values())):
    S=set()
    for (a,b),v in D.items():
        if v==h:S|={cl[a],cl[b]}
    assert len(S)==2;A,B=S
    assert all(D[min(a,b),max(a,b)]==h for a in A for b in B)
    U=A|B;out.append(f"{h}:"+",".join(sorted(U)))
    for l in U:cl[l]=U
print(len(out));save(8,1,";".join(out))
r=raw(8,2);K={}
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
print(hashlib.sha256(N.to_bytes(19,"big")).hexdigest()==r["captures.json"]["sha256"]);a=f"{N}|"+",".join(bad);print(a);save(8,2,a);nxt(9)
