from lib import *
x=load(43,1)["automaton.json"];T=x["transition_cost"];E=x["emission_cost"];O=x["observations"];N=len(O);S=x["states"];n=len(S)
C=[[0 if j==x["terminal"] else 10**9 for j in range(n)]]
for t in range(N-1,0,-1):C.append([min(T[i][j]+E[j][O[t]]+C[-1][j] for j in range(n)) for i in range(n)])
C.reverse();cur=x["start"];p="";c=0
for t in range(N):
    j=min(range(n),key=lambda j:(T[cur][j]+E[j][O[t]]+C[t][j],j));c+=T[cur][j]+E[j][O[t]];p+=S[j];cur=j
print(c,p);save(43,1,f"{c}|{p}")
x=load(43,2)["loom.json"];w=x["width"];M=(1<<w)-1
rl=lambda v,k:((v<<k)|(v>>(w-k)))&M
def F(b,r):
    L=rl(b,1);R=rl(b,w-1);o=0 # bit i of L = b[i-1]
    for k in range(8):
        if r>>k&1:o|=(L if k&4 else ~L)&(b if k&2 else ~b)&(R if k&1 else ~R)
    return o&M
for r in range(256):
    ks=set(range(w))
    for c in x["calibration"]:
        a,b=c["initial"]
        for _ in range(c["steps"]):a,b=b,a^F(b,r)
        ks={k for k in ks if [rl(a,k),rl(b,k)]==c["exported"]}
        if not ks:break
    for k in ks:
        a,b=(rl(v,w-k) for v in x["exported_terminal"])
        for _ in range(x["main_steps"]):a,b=b^F(a,r),a
        print(r,k,a,b)
        for kk in(k,):
            save(43,2,f"{r},{kk},{a},{b}")
            try:nxt(44);print("used",kk);break
            except zlib.error:pass
