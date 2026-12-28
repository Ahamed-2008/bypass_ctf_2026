"""Locked Circuit: Clockwork Labyrinth"""
from lib import *
L=load()["labyrinth.json"];g=L["rows"];lim=L["time_limit"];print(Counter("".join(g)))
for i,row in enumerate(g):
    if "S" in row:st=(i,row.index("S"))
D={"D":(1,0),"L":(0,-1),"R":(0,1),"U":(-1,0)};lay=[{} for _ in range(lim+5)];lay[0][(*st,0,0,0)]="";ans=None
for t in range(lim+1):
    fin=[p for (i,j,*_),p in lay[t].items() if g[i][j]=="X"]
    if fin:ans=f"{t}|{min(fin)}";break
    for (i,j,k,d,s),p in lay[t].items():
        def put(tt,key,q):
            o=lay[tt].get(key)
            if tt<=lim and (o is None or q<o):lay[tt][key]=q
        put(t+1,(i,j,k,d,s),p+"W")
        for m,(a,b) in D.items():
            u,v=i+a,j+b;c=g[u][v];tt=t+(3 if c=="~" else 1);K,Q,R=k,d,s
            if c=="#":continue
            if c in "abc":K|=1<<"abc".index(c)
            if c in "ABC":
                z="ABC".index(c)
                if not d>>z&1:
                    if not k>>z&1:continue
                    Q|=1<<z
            if c in "1234":R^=1<<(int(c)-1)
            if c=="!" and s!=15:continue
            if c=="%" and s&5!=5:continue
            if c=="?" and tt%5>1:continue
            if c=="X" and not(k==7 and d==7 and s==15):continue
            put(tt,(u,v,K,Q,R),p+m)
    lay[t]=None
print(ans);save(ans)
