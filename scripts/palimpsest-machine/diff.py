import json,numpy as np,collections
D=json.load(open('D.json'))
c=collections.defaultdict(collections.Counter)
for a,b in zip(D,D[1:]):
    if a[0]==b[0] and b[1]==a[1]+1 and len(a[4])==len(b[4])==1:
        df=[(j,(y-x+13)%26-13) for j,(x,y) in enumerate(zip(a[2],b[2])) if x!=y]
        if len(df)==1:
            j,e=df[0];wrap=abs(a[2][j]-b[2][j])>1
            c[j][(e*(b[4][0]-a[4][0]))%10,'wrap' if wrap else '']+=1
for j in sorted(c):print(j,dict(c[j]))
D=[r for r in D if len(r[4])==1 and r[7]>.99]
W=np.array([r[2] for r in D]);d=np.array([r[3] for r in D]);s=np.array([r[4][0] for r in D]);T=np.array([r[1] for r in D])
Es=[set(e) for e in json.load(open('x/machine.json'))['engage']];En=np.array([[int(w[i] in Es[i]) for i in range(10)] for w in W])
fam={(a,b):np.array([a*i+b for i in range(10)]) for a in range(0,30) for b in range(0,30) if a or b}
for b in range(2,40): fam['p',b]=np.array([b**i for i in range(10)],dtype=object);fam['rp',b]=fam['p',b][::-1]
pr=[2,3,5,7,11,13,17,19,23,29,31];fam['pr']=np.array(pr[:10]);fam['pr1']=np.array(pr[1:]);fam['sq']=np.arange(10)**2;fam['sq1']=np.arange(1,11)**2
res=[]
for bn,B in {'W':W,'WE':W*En,'E':En,'Wd':W*d,'d':d,'W+E':W+En,'W+d':W+d}.items():
  for f,c_ in fam.items():
    for tt in (0,1):
      v0=B@c_+tt*T
      for m in range(5,80):
        v=(v0%m).astype(int);tb=np.zeros((m,10),int);np.add.at(tb,(v,s),1);res.append((tb.max(1).sum()-.0-(309*.1+1.35*m),tb.max(1).sum(),m,bn,f,tt))
res.sort(key=lambda r:-r[0]);print(len(s),*res[:10],sep='\n')