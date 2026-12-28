from lib import *
r=load(45,1);x=r["relative-control.json"];y=r["beacon-ranges.json"];X={"F0":(1,(0,1,2),(1,1,1),np.zeros(3,int))}
ap=lambda t,p:t[0]*np.array(p)[...,list(t[1])]*np.array(t[2])+t[3]
P=defaultdict(list)
for t in x["ties"]:P[t["a"],t["b"]].append((t["a_local"],t["b_local"]))
print({k:len(v) for k,v in P.items()})
while len(X)<5:
    for (a,b),L in P.items():
        if a in X and b not in X:K,U,Q=a,b,L
        elif b in X and a not in X:K,U,Q=b,a,[(q,p) for p,q in L]
        else:continue
        G=ap(X[K],[p for p,_ in Q]);H=[]
        for s in x["scales"]:
            for ax in itertools.permutations(range(3)):
                for sg in itertools.product((1,-1),repeat=3):
                    T=G-ap((s,ax,sg,0),[q for _,q in Q]);c=Counter(map(tuple,T.tolist())).most_common(1)[0];H.append((c[1],s,ax,sg,c[0]))
        H.sort(reverse=True);print(U,H[:2]);h=H[0];X[U]=(h[1],h[2],h[3],np.array(h[4]))
bt=sorted(t["id"] for t in x["ties"] if (ap(X[t["a"]],t["a_local"])!=ap(X[t["b"]],t["b_local"])).any());print(len(bt),bt)
S=[(s["id"],ap(X[s["frame"]],s["local"]).astype(float),s["squared_range"]) for s in y["stations"]];C={};rg=random.Random(1)
for _ in range(20000):
    q=rg.sample(S,4);A=np.array([2*(q[i][1]-q[0][1]) for i in(1,2,3)]);b=np.array([q[i][1]@q[i][1]-q[0][1]@q[0][1]-q[i][2]+q[0][2] for i in(1,2,3)])
    if abs(np.linalg.det(A))<1:continue
    v=np.linalg.solve(A,b)
    if np.abs(v).max()>1e6:continue
    v=np.round(v);n=[s[0] for s in S if ((v-s[1])**2).sum()!=s[2]];C[tuple(map(int,v))]=n
C=sorted(C.items(),key=lambda z:len(z[1]))[:3];print([(k,35-len(v)) for k,v in C])
v,n=C[0];save(45,1,",".join(map(str,v))+"|"+",".join(bt)+"|"+",".join(sorted(n)))
L=load(45,2)["labyrinth.json"];g=L["rows"];lim=L["time_limit"];print(Counter("".join(g)))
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
print(ans);save(45,2,ans);nxt(46)
