"""Single-Pass Itinerary"""
from lib import *
x=load()["itinerary.json"];C=x["costs"];n=len(C);pre=[0]*n
for a,b in x["precedence"]:pre[b]|=1<<a
cur={(1,0):(0,(0,))}
for _ in range(n-1):
    N={}
    for (m,l),(c,p) in cur.items():
        for j in range(n):
            if m>>j&1 or C[l][j] is None or pre[j]&~m or (j==n-1)!=(len(p)==n-1):continue
            k=(m|1<<j,j);v=(c+C[l][j],p+(j,))
            if k not in N or v<N[k]:N[k]=v
    cur=N
print(cur);c,p=list(cur.values())[0];save(f"{c}|"+",".join(map(str,p)))
