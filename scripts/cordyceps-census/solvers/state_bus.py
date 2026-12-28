"""State Bus"""
from lib import *
x=load()["observations.json"];m={(s,o):(i,n) for s,i,o,n in x["probes"]};s=0;a=""
for o in x["target"]:i,s=m[s,o];a+=str(i)
print(a)
if chk(a,x["answer_sha256"]):save(a)
