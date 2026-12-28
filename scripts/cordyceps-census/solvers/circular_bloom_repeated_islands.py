"""Circular Bloom: Repeated Islands"""
from lib import *
sys.setrecursionlimit(10000)
r=raw();x=r["short-reads.json"];Br=r["paired-reads.json"]["bridges"];n,k=x["length"],x["k"]
rc=lambda s:s[::-1].translate(str.maketrans("ACGT","TGCA"));can=lambda s:min(s,rc(s))
c=Counter(can(s) for s in x["reads"]);M={s:int(v/x["nominal_depth"]+.5) for s,v in c.items()};M={s:v for s,v in M.items() if v};print(sum(M.values()),n,Counter(M.values()),Counter(c.values()))
A=x["anchor"];L=M[can(A)];print("anchor",L)
sols=[];cnt=[0];lim=3*10**6
def chkb(s):
    d=s+s
    for b in Br:
        ok=False
        for l,q in((b["left"],b["right"]),(rc(b["right"]),rc(b["left"]))):
            for i in range(n):
                if d.startswith(l,i) and d.startswith(q,(i+b["start_distance"])%n):ok=True
        if not ok:return False
    return True
rem=dict(M);rem[can(A)]-=1;path=[A];total=0
# iterative DFS
def opts(u):return [u[1:]+b for b in "ACGT" if rem.get(can(u[1:]+b),0)>0]
st=[iter(opts(A))]
while st:
    cnt[0]+=1
    if cnt[0]>2*10**7:print("limit");break
    v=next(st[-1],None)
    if v is None:
        st.pop();u=path.pop();rem[can(u)]+=1;continue
    rem[can(v)]-=1;path.append(v)
    if len(path)==n:
        total+=1
        if v[1:]==A[:-1]:
            s="".join(p[0] for p in path)
            if chkb(s):sols.append(s)
        path.pop();rem[can(v)]+=1;continue
    st.append(iter(opts(v)))
print(cnt,total,len(sols),len(set(sols)))
if len(set(sols))==1:put(sols[0])
