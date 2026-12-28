from lib import *
x=load(30,1)["budgets.json"];I=x["items"]
def acc(f):
    a=np.zeros(1,dtype=np.int32)
    for i in I:a=np.concatenate([a,a+f(i)])
    return a
ok=np.ones(1<<24,bool)
for k in range(3):ok&=acc(lambda i:i["costs"][k])<=x["budgets"][k]
v=np.where(ok,acc(lambda i:i["value"]),-1);b=v.max();S=sorted(sorted(I[k]["id"] for k in range(24) if m>>k&1) for m in map(int,np.nonzero(v==b)[0]));print(b,S);save(30,1,f"{b}|"+",".join(S[0]))
x=load(30,2)["polygon.json"];n=x["vertices"];C=x["diagonal_cost"];D={}
w=lambda i,j:0 if j-i==1 or (i==0 and j==n-1) else C[i][j]
for i in range(n-1):D[i,i+1]=(0,1,None)
for L in range(2,n):
    for i in range(n-L):
        j=i+L;m=min(D[i,k][0]+D[k,j][0] for k in range(i+1,j));ks=[k for k in range(i+1,j) if D[i,k][0]+D[k,j][0]==m]
        D[i,j]=(m+w(i,j),sum(D[i,k][1]*D[k,j][1] for k in ks),ks[0])
E=[]
def rec(i,j):
    if j-i<2:return
    if (i,j)!=(0,n-1):E.append((i,j))
    k=D[i,j][2];rec(i,k);rec(k,j)
rec(0,n-1);E.sort();print(D[0,n-1],len(E),n-3);assert D[0,n-1][1]==1
save(30,2,f"{D[0,n-1][0]}|"+",".join(f"{a}-{b}" for a,b in E));nxt(31)
