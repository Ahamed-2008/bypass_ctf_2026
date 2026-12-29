"""Sable Grammar: Fractured Dialects"""
from lib import *
x=load()["parallel-corpus.json"];N=defaultdict(Counter);V=defaultdict(Counter);T=defaultdict(Counter)
def seg(u):
    s=[w for w in u.split() if w[:2]=="qu"];o=[w for w in u.split() if w[:2]=="za"];v=[w for w in u.split() if w[:2] not in("qu","za")]
    assert len(s)==len(o)==len(v)==1,u;return s[0][2:],v[0],o[0][2:]
for e in x["examples"]:
    s,v,o=seg(e["utterance"]);g=e["gloss"];N[s][g[0],g[1]]+=1;N[o][g[3],g[4]]+=1;V[v[:-2]][g[2]]+=1;T[v[-2:]][g[5]]+=1
for D in(N,V,T):
    for k,c in sorted(D.items(),key=lambda z:str(z[1])):print(k,dict(c),end="; ")
    print()
def best(c):
    c=[(k,n) for k,n in c.most_common() if "?" not in k];return c[0][0]
out=[]
for q in x["queries"]:
    s,v,o=seg(q);a=best(N[s]);b=best(N[o]);out.append("-".join([a[0],a[1],best(V[v[:-2]]),b[0],b[1],best(T[v[-2:]])]))
save("|".join(out).lower());print(out)
