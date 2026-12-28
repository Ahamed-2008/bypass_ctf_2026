"""Numbered Shares"""
from lib import *
x=load()["observations.json"];p=x["p"];mp={((v*v+17*v+9)%p,(v**3+3*v)%p):v for v in range(1,101)}
R=[(mp[a,b],c) for a,b,c in x["shares"] if (a,b) in mp];print(len(R))
s=ransac([[pow(v,i,p) for i in range(12)] for v,_ in R],[c for _,c in R],p,len(R)-9);a=",".join(map(str,s))
if chk(a,x["answer_sha256"]):save(a)
