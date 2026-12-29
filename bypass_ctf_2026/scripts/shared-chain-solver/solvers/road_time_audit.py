# 26 unknown edge times, 140 totals, 22 false: consensus over random subsets, solved mod a prime.
from lib import *
d=load()["observations.json"];ix={}
for i,(a,b) in enumerate(d["edges"]):ix[a,b]=ix[b,a]=i
A=[];y=[]
for path,total in d["itineraries"]:
    r=[0]*len(d["edges"])
    for u,v in zip(path,path[1:]):r[ix[u,v]]+=1
    A.append(r);y.append(total)
x=ransac(A,y,1000003,len(A)-22);t=[int(v) for v in x]
assert all(2<=v<=41 for v in t);save(",".join(map(str,t)))
