import json,collections
R=json.load(open('R.json'))
G=collections.defaultdict(set);n=0
for q,t,w,s in R:
    m=[i for i in range(10) if s[i]!='.']
    if len(m)==1:
        n+=1
        for j in range(10):
            if j!=m[0]: G[(m[0],w[m[0]])].add((j,w[j]))
bad=[(a,b) for a in G for b in G[a] if a in G.get(b,())]
print(n,len(G),'2-cycles',len(bad)//2,bad[:6])
c=collections.defaultdict(list)
for q,t,w,s in R:
    m=[i for i in range(10) if s[i]!='.']
    if len(m)==1:c[m[0]].append(w[m[0]])
for k in sorted(c):print(k,sorted(c[k]))