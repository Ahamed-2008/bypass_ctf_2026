from lib import *
x=load(3,1)["observations.json"]
F=[]
for s in range(4):
    c=Counter()
    for l,p in x["assembly"]:
        for f in range(4):c[f,l[f]^p[s]]+=1
    print(s,c.most_common(3));F.append(c.most_common(1)[0][0])
def dc(p):
    r=[0]*4
    for s in range(4):r[F[s][0]]=p[s]^F[s][1]
    return r
rol=lambda v,n:((v<<n)|(v>>(8-n)))&255
def st(s,op,a,b,c):
    if op==0:s[a]^=s[b]^s[c]
    elif op==1:s[a]=(s[a]+s[b]-s[c])&255
    elif op==2:s[a]=rol(s[a],s[b]&7)
    else:s[a],s[b]=s[b],s[a]
def un(s,op,a,b,c):
    if op==0:s[a]^=s[b]^s[c]
    elif op==1:s[a]=(s[a]-s[b]+s[c])&255
    elif op==2:s[a]=rol(s[a],(8-(s[b]&7))&7)
    else:s[a],s[b]=s[b],s[a]
pr=[dc(p) for p in x["program"]];ops=sorted({p[0] for p in pr});print(ops,Counter(p[0] for p in pr),max(max(p[1:]) for p in pr))
for pm in itertools.permutations(range(4)):
    m=dict(zip(ops,pm));ok=0
    for a,ps,b in x["traces"]:
        s=a[:]
        for p in ps:
            q=dc(p);st(s,m[q[0]],*q[1:])
        ok+=s==b
    if ok>10:
        print(m,ok);s=x["terminal"][:]
        for q in reversed(pr):un(s,m[q[0]],*q[1:])
        a=bytes(s).hex();print(a)
        if chk(a,x["answer_sha256"]):save(3,1,a)
x=load(3,2)["observations.json"];p=257
fe=lambda v:[1]+v+[v[i]*v[j] for i in range(7) for j in range(i+1,7)]
s=ransac([fe(v) for v,_ in x["probes"]],[y for _,y in x["probes"]],p,80)
a=",".join(map(str,s));print(a)
if chk(a,x["answer_sha256"]):save(3,2,a);nxt(4)
