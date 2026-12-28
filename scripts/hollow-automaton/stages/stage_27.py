from lib import *
x=load(27,1)["observations.json"];B=x["bases"];n=len(B);c=[set(range(n)) for _ in range(n)]
def dg(v):
    o=[]
    for b in B:v,r=divmod(v,b);o.append(r)
    return o
for v,e in x["probes"]:
    d=dg(v)
    for j in range(n):c[j]&={i for i in range(n) if d[i]==e[j]}
print(c);d=[0]*n
for j in range(n):d[min(c[j])]=x["target"][j]
v=0
for b,q in zip(reversed(B),reversed(d)):v=v*b+q
if chk(str(v),x["answer_sha256"]):save(27,1,str(v))
x=load(27,2)["itinerary.json"];C=x["costs"];n=len(C);pre=[0]*n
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
print(cur);c,p=list(cur.values())[0];save(27,2,f"{c}|"+",".join(map(str,p)));nxt(28)
