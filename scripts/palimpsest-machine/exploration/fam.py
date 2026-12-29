import json,numpy as np,itertools
Es=[set(e) for e in json.load(open('x/machine.json'))['engage']]
R=json.load(open('R.json'));N=len(R)
W=np.array([r[2] for r in R]);T=np.array([r[1] for r in R])
mask=np.array([sum(1<<i for i in range(10) if r[3][i]!='.') for r in R])
En=np.array([[int(w[i] in Es[i]) for i in range(10)] for w in W])
S=json.load(open('x/samples.json'))['messages'];C={x['id']:x for x in json.load(open('x/short_records.json'))['records']}
def msg(q): return S[int(q)] if q[0]!='R' else C[q]
P=np.array([ord(msg(r[0])['plaintext'][r[1]])-65 for r in R]);K=np.array([ord(msg(r[0])['ciphertext'][r[1]])-65 for r in R])
popc=np.array([[m>>i&1 for i in range(10)] for m in mask])
def score(v,m):
    # best label per residue: number explained, minus baseline
    tot=0
    for a in range(m):
        s=popc[v==a]
        if len(s): tot+=s.sum(0).max()
    return tot
fams={}
for a in range(0,14):
  for b in range(0,14): fams[(a,b)]=np.array([a*i+b for i in range(10)])
for b in range(2,27): fams[('p',b)]=np.array([pow(b,i,10**6+3) if 0 else b**i for i in range(10)],dtype=object); fams[('rp',b)]=np.array([b**(9-i) for i in range(10)],dtype=object)
pr=[2,3,5,7,11,13,17,19,23,29,31];fams['pr']=np.array(pr[:10]);fams['pr1']=np.array(pr[1:]);fams['sq']=np.array([i*i for i in range(10)]);fams['sq1']=np.array([(i+1)**2 for i in range(10)])
fams['depth']=np.array([0,1,1,2,2,2,2,3,3,3]);fams['d1']=fams['depth']+1
rng=np.random.default_rng(1)
rnd=rng.integers(0,100,(300,10))
out=[]
import collections
base={}
for m in range(2,41):
    x=[score((W@c)%m,m) for c in rnd];base[m]=(np.mean(x),np.std(x)+.5)
print({m:round(b[0]) for m,b in base.items()},N)
B={'w':W,'we':W*En,'e':En,'w+e':W+En,'w(1-e)':W*(1-En)}
ex={'':0*T,'t':T,'p':P,'k':K}
for bn,X in B.items():
  for f,c in fams.items():
    v0=X@c
    for en,e in ex.items():
      for m in range(2,41):
        v=((v0+e)%m).astype(int);s=score(v,m);out.append(((s-base[m][0])/base[m][1],s,m,bn,f,en))
for o in sorted(out,key=lambda o:-o[0])[:20]:print(o)