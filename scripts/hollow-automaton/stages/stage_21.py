from lib import *
x=load(21,1)["observations.json"];p=x["p"]
s=ransac([[a,b] for a,b,_ in x["probes"]],[c for *_,c in x["probes"]],p,12);a,b=map(int,s);v=x["terminal"]
for i in reversed(x["inputs"]):v=(v-b*i)*pow(a,-1,p)%p
if chk(str(v),x["answer_sha256"]):save(21,1,str(v))
x=load(21,2)["preferences.json"];L=[[q.index(i) for i in range(9)] for q in x["left_preferences"]];R=[[q.index(i) for i in range(9)] for q in x["right_preferences"]]
S=[]
for m in itertools.permutations(range(9)):
    ok=True
    for i in range(9):
        for k in range(9):
            if k!=i and L[i][m[k]]<L[i][m[i]] and R[m[k]][i]<R[m[k]][k]:ok=False;break
        if not ok:break
    if ok:S.append((sum(x["costs"][i][m[i]] for i in range(9)),m))
S.sort();print(S);save(21,2,f"{S[0][0]}|"+",".join(map(str,S[0][1])));nxt(22)
