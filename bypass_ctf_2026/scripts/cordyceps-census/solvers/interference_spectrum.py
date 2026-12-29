"""Interference Spectrum"""
from lib import *
from ortools.sat.python import cp_model
x=load()["spectrum-graph.json"];K=x["costs"];n=len(K);A=[[] for _ in K]
for a,b in x["edges"]:A[max(a,b)].append(min(a,b))
mn=[0]*(n+1)
for i in range(n-1,-1,-1):mn[i]=mn[i+1]+min(K[i])
best=(10**9,);a=[0]*n;cnt=0
def r(i,c):
    global best
    if c+mn[i]>best[0]:return
    if i==n:best=min(best,(c,tuple(a)));return
    for k in range(4):
        if all(a[j]!=k for j in A[i]):a[i]=k;r(i+1,c+K[i][k])
r(0,0);print(best);save(f"{best[0]}|"+"".join(map(str,best[1])))
