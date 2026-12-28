# Weighted CYK parse: minimum cost, ties broken by the lexicographically smallest serialized tree.
from lib import *
o,e=note(7);d=e['parse.json'];t=d['terminals'];n=len(t)
for mode in (0,1):
    B={}
    for L in range(1,n+1):
        for i in range(n-L+1):
            j=i+L
            for A_ in d['symbols']:
                c=[(d['leaf_costs'][A_][t[i]],f"{A_}({i if mode==0 else t[i]})")] if L==1 else [(B[i,k,l][0]+B[k,j,r][0]+w,f"{A_}({B[i,k,l][1]},{B[k,j,r][1]})") for P,l,r,w in d['rules'] if P==A_ for k in range(i+1,j)]
                B[i,j,A_]=min(c)
    x=B[0,n,d['root']];a=f'{x[0]}|{x[1]}'
    if dec(8,a): commit(7,a);break
    print(a)
