from lib import *
x=load(33,1)["alignment.json"];a,b,S,D,I=(x[k] for k in("first","second","substitution","deletion","insertion"));n,m=len(a),len(b)
C=[[0]*(m+1) for _ in range(n+1)]
def opt(i,j):
    if i<n:yield D[a[i]]+C[i+1][j],"D",i+1,j
    if j<m:yield I[b[j]]+C[i][j+1],"I",i,j+1
    if i<n and j<m:yield S[a[i]][b[j]]+C[i+1][j+1],"M",i+1,j+1
for i in range(n,-1,-1):
    for j in range(m,-1,-1):
        if (i,j)!=(n,m):C[i][j]=min(opt(i,j))[0]
i=j=0;s=""
while (i,j)!=(n,m):_,c,i,j=min(opt(i,j));s+=c
print(C[0][0],s);save(33,1,f"{C[0][0]}|{s}")
r=raw(33,2);T=[(bytes.fromhex(t["before"]),t["instructions"],bytes.fromhex(t["exported_after"])) for t in r["calibration.json"]["compound_traces"]];R=20
pm=[Counter(i for u,_,v in T for i in range(R) if u[i]==v[j]).most_common(2) for j in range(R)];print(pm);pm=[q[0][0] for q in pm];assert sorted(pm)==list(range(R))
rol=lambda v,n:((v<<n)|(v>>(8-n)))&255
def st(s,o,a,b):
    if o==0:s[a]^=b
    elif o==1:s[a]=s[a]+b&255
    elif o==2:s[a]=rol(s[a],b&7)
    elif o==3:s[a],s[b]=s[b],s[a]
    elif o==4:s[a]=s[a]+s[b]&255
    elif o==5:s[a]=s[a]*(b|1)&255
    else:s[a]^=s[b]
def un(s,o,a,b):
    if o==1:s[a]=s[a]-b&255
    elif o==2:s[a]=rol(s[a],-b%8)
    elif o==4:s[a]=s[a]-s[b]&255
    elif o==5:s[a]=s[a]*pow(b|1,-1,256)&255
    else:st(s,o,a,b)
N="XOR ADD ROL SWAP MIX MUL XORMIX".split()
pr=r["program.json"]["instructions"];ops=sorted({p[0] for p in pr}|{p[0] for t in T for p in t[1]});print(ops)
def ok(u,P,v,mp):
    s=bytearray(u)
    for o,a,b in P:
        if mp[o] in(3,4,6) and b>=R:return False
        st(s,mp[o],a,b)
    return all(s[pm[j]]==v[j] for j in range(R))
sol=[mp for q in itertools.permutations(range(7)) for mp in [dict(zip(ops,q))] if all(ok(*t,mp) for t in T)]
print(sol);assert len(sol)==1;mp=sol[0];s=bytearray(R)
for j,v in enumerate(bytes.fromhex(r["program.json"]["exported_terminal"])):s[pm[j]]=v
for o,a,b in reversed(pr):un(s,mp[o],a,b)
save(33,2,s.hex()+"|"+",".join(map(str,pm))+"|"+",".join(f"{o}:{N[mp[o]]}" for o in ops));nxt(34)
