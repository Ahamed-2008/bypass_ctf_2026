from lib import *
x=load(10,1)["observations.json"]
F=defaultdict(Counter);G=defaultdict(Counter)
for a,b in x["probes"]:
    L,R=a>>4,a&15;l,q=b>>4,b&15;F[R][L^l]+=1;G[l][R^q]+=1
print([c.most_common(2) for c in F.values()][:4],len(F),len(G))
F={k:c.most_common(1)[0][0] for k,c in F.items()};G={k:c.most_common(1)[0][0] for k,c in G.items()}
s=""
for b in x["target"]:
    l,q=b>>4,b&15;R=q^G[l];s+=chr((l^F[R])<<4|R)
print(s)
if chk(s,x["answer_sha256"]):save(10,1,s)
x=load(10,2)["fractional.json"];p=x["prime"];n,d=x["numerator_degree"],x["denominator_degree"]
A=[[pow(u,i,p) for i in range(n+1)]+[-y*pow(u,i,p)%p for i in range(d)] for u,y in x["rows"]];b=[y*pow(u,d,p)%p for u,y in x["rows"]]
s=ransac(A,b,p,len(b)-x["faults"]);A=np.array(A)
bad=sorted(x["rows"][i][0] for i in range(len(b)) if int(sum(int(A[i,j])*int(s[j]) for j in range(len(s))))%p!=b[i])
a=",".join(map(str,s[:n+1]))+"|"+",".join(map(str,list(s[n+1:])+[1]))+"|"+",".join(map(str,bad));print(a,len(bad));save(10,2,a);nxt(11)
