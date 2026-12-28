"""Column Cipher"""
from lib import *
x=load()["observations.json"];n=7;bl=[(a[k:k+n],b[k:k+n]) for a,b in x["probes"] for k in range(0,len(a),n)];Mj={}
sc={}
for j in range(n):
    for i in range(n):
        c=defaultdict(Counter)
        for a,b in bl:c[a[i]][b[j]]+=1
        sc[j,i]=sum(max(q.values()) for q in c.values())
pi=[max(range(n),key=lambda i:sc[j,i]) for j in range(n)];print(pi,[sc[j,pi[j]] for j in range(n)],len(bl))
S=defaultdict(Counter)
for a,b in bl:
    for j in range(n):S[b[j]][a[pi[j]]]+=1
inv={k:v.most_common(1)[0][0] for k,v in S.items()};o=""
for k in range(0,len(x["target"]),n):
    t=[""]*n
    for j,ch in enumerate(x["target"][k:k+n]):t[pi[j]]=inv[ch]
    o+="".join(t)
o=o[:x["length"]];print(o)
if chk(o,x["answer_sha256"]):save(o)
