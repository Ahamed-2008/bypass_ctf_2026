"""Threefold Budget"""
from lib import *
x=load()["budgets.json"];I=x["items"]
def acc(f):
    a=np.zeros(1,dtype=np.int32)
    for i in I:a=np.concatenate([a,a+f(i)])
    return a
ok=np.ones(1<<24,bool)
for k in range(3):ok&=acc(lambda i:i["costs"][k])<=x["budgets"][k]
v=np.where(ok,acc(lambda i:i["value"]),-1);b=v.max();S=sorted(sorted(I[k]["id"] for k in range(24) if m>>k&1) for m in map(int,np.nonzero(v==b)[0]));print(b,S);save(f"{b}|"+",".join(S[0]))
