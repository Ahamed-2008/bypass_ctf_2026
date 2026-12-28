"""Feedback Cell"""
from lib import *
x=load()["observations.json"];p=x["p"]
s=ransac([[a,b] for a,b,_ in x["probes"]],[c for *_,c in x["probes"]],p,12);a,b=map(int,s);v=x["terminal"]
for i in reversed(x["inputs"]):v=(v-b*i)*pow(a,-1,p)%p
if chk(str(v),x["answer_sha256"]):save(str(v))
