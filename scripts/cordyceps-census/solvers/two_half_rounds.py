"""Two Half-Rounds"""
from lib import *
x=load()["observations.json"]
F=defaultdict(Counter);G=defaultdict(Counter)
for a,b in x["probes"]:
    L,R=a>>4,a&15;l,q=b>>4,b&15;F[R][L^l]+=1;G[l][R^q]+=1
print([c.most_common(2) for c in F.values()][:4],len(F),len(G))
F={k:c.most_common(1)[0][0] for k,c in F.items()};G={k:c.most_common(1)[0][0] for k,c in G.items()}
s=""
for b in x["target"]:
    l,q=b>>4,b&15;R=q^G[l];s+=chr((l^F[R])<<4|R)
print(s)
if chk(s,x["answer_sha256"]):save(s)
