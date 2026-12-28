"""Split Codeword"""
from lib import *
x=load()["observations.json"];p=257
s=ransac([[pow(a,i,p) for i in range(9)] for a,_ in x["observations"]],[(b-pow(a,9,p))%p for a,b in x["observations"]],p,22)
rt=[v for v in range(p) if (sum(int(c)*pow(v,i,p) for i,c in enumerate(s))+pow(v,9,p))%p==0];a=",".join(map(str,rt));print(a)
if chk(a,x["answer_sha256"]):save(a)
