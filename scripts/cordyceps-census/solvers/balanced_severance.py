"""Balanced Severance"""
from lib import *
x=load()["partition.json"];n=x["vertices"];S=[]
for c in itertools.combinations(range(1,n),x["left_size"]-1):
    s=set((0,)+c)
    if all(len(s&set(q["vertices"]))==q["left_count"] for q in x["quotas"]):S.append((sum(w for a,b,w in x["edges"] if (a in s)!=(b in s)),(0,)+c))
S.sort();print(len(S),S[:3]);save(f"{S[0][0]}|"+",".join(map(str,S[0][1])))
