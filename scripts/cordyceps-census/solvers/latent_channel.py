"""Latent Channel"""
from lib import *
x=load()["automaton.json"];T=x["transition_cost"];E=x["emission_cost"];O=x["observations"];N=len(O);S=x["states"];n=len(S)
C=[[0 if j==x["terminal"] else 10**9 for j in range(n)]]
for t in range(N-1,0,-1):C.append([min(T[i][j]+E[j][O[t]]+C[-1][j] for j in range(n)) for i in range(n)])
C.reverse();cur=x["start"];p="";c=0
for t in range(N):
    j=min(range(n),key=lambda j:(T[cur][j]+E[j][O[t]]+C[t][j],j));c+=T[cur][j]+E[j][O[t]];p+=S[j];cur=j
print(c,p);save(f"{c}|{p}")
