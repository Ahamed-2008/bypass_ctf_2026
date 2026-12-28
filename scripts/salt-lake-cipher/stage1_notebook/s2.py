from sl import *
o=rec(2)['observations'];P=o['P'];Q=o['Q'];n=len(P[0]);C=[]
for s in range(n):
    S={0:s};st=[0];ok=1
    while st and ok:
        x=st.pop()
        for p,q in zip(P,Q):
            a,b=p[x],q[S[x]]
            if a not in S:S[a]=b;st.append(a)
            elif S[a]!=b:ok=0
    if ok and len(S)==n:C.append([S[i] for i in range(n)])
print(len(C));done(2,*C)
