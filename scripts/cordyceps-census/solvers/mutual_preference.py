"""Mutual Preference"""
from lib import *
x=load()["preferences.json"];L=[[q.index(i) for i in range(9)] for q in x["left_preferences"]];R=[[q.index(i) for i in range(9)] for q in x["right_preferences"]]
S=[]
for m in itertools.permutations(range(9)):
    ok=True
    for i in range(9):
        for k in range(9):
            if k!=i and L[i][m[k]]<L[i][m[i]] and R[m[k]][i]<R[m[k]][k]:ok=False;break
        if not ok:break
    if ok:S.append((sum(x["costs"][i][m[i]] for i in range(9)),m))
S.sort();print(S);save(f"{S[0][0]}|"+",".join(map(str,S[0][1])))
