from lib import *
x=load(50,1)["partition.json"];n=x["vertices"];S=[]
for c in itertools.combinations(range(1,n),x["left_size"]-1):
    s=set((0,)+c)
    if all(len(s&set(q["vertices"]))==q["left_count"] for q in x["quotas"]):S.append((sum(w for a,b,w in x["edges"] if (a in s)!=(b in s)),(0,)+c))
S.sort();print(len(S),S[:3]);save(50,1,f"{S[0][0]}|"+",".join(map(str,S[0][1])))
x=load(50,2)["observations.json"]
F=defaultdict(Counter);G=defaultdict(Counter)
for a,b in x["probes"]:
    L,R=a>>4,a&15;l,q=b>>4,b&15;F[R][L^l]+=1;G[l][R^q]+=1
print([c.most_common(2) for c in F.values()][:4],len(F),len(G))
F={k:c.most_common(1)[0][0] for k,c in F.items()};G={k:c.most_common(1)[0][0] for k,c in G.items()}
s=""
for b in x["target"]:
    l,q=b>>4,b&15;R=q^G[l];s+=chr((l^F[R])<<4|R)
print(s)
if chk(s,x["answer_sha256"]):save(50,2,s);nxt(51)
