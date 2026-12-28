"""Walking Survey"""
from lib import *
x=raw()["observations.json"];B=x["base"];H,W=len(B),len(B[0]);O=x["observations"];S=[];d=[(0,-1),(1,0),(0,1),(-1,0)]
for rf in(1,-1):
    for r in range(4):
        D=[d[(rf*i+r)%4] for i in range(4)]
        for y in range(H):
            for z in range(W):
                a,b=z,y;P_=[(a,b)]
                for m in x["moves"]:a+=D[m][0];b+=D[m][1];P_.append((a,b))
                if all(0<=a<W and 0<=b<H for a,b in P_):S.append((sum(B[b][a]!=o for (a,b),o in zip(P_,O)),P_[0],P_[-1]))
S.sort();print(S[:3])
for e,s,t in S[:1]:put(f"{s[0]},{s[1]}|{t[0]},{t[1]}",x["answer_sha256"])
