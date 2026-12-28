import sys;sys.path.insert(0,'.')
from lib import *
q=load(16);P=257;G=defaultdict(list)
for f in q[0]['observations'][1:]:
    b=base64.b64decode(f['base64']);G[b[:10]].append((f['name'].split('/')[-1][:-4],b[10],struct.unpack('>20H',b[11:])))
print({len(v) for v in G.values()},len(G));bad=[];C={}
for g,S in G.items():
    for t in itertools.combinations(S,8):
        if len({s[1] for s in t})<8:continue
        X=msolve([[pow(s[1],i,P) for i in range(8)] for s in t],[s[2] for s in t],P)
        b=[s[0] for s in S if any((sum(pow(s[1],i,P)*X[i][c] for i in range(8))-s[2][c])%P for c in range(20))]
        if len(b)<=2:break
    else:raise Exception
    F=bytes(v for r in X for v in r);n=F[1];assert zlib.crc32(F[:2+n])==int.from_bytes(F[2+n:6+n],'big')
    C[F[0]]=F[2:2+n].decode();bad+=b
print(sorted(C));A=''.join(C[k] for k in sorted(C))+'|'+','.join(sorted(bad));print(A)
d=J(q[1]);a,b=d['first'],d['second'];n,m=len(a),len(b);T=[[None]*(m+1) for _ in range(n+1)];T[n][m]=0
for i in range(n,-1,-1):
    for j in range(m,-1,-1):
        o=[]
        if i<n:o.append((d['deletion'][a[i]]+T[i+1][j]))
        if j<m:o.append((d['insertion'][b[j]]+T[i][j+1]))
        if i<n and j<m:o.append((d['substitution'][a[i]][b[j]]+T[i+1][j+1]))
        if o:T[i][j]=min(o)
i=j=0;s=''
while i<n or j<m:
    if i<n and T[i][j]==d['deletion'][a[i]]+T[i+1][j]:s+='D';i+=1
    elif j<m and T[i][j]==d['insertion'][b[j]]+T[i][j+1]:s+='I';j+=1
    else:s+='M';i+=1;j+=1
save(16,A,f"{T[0][0]}|{s}")
