"""Root Register"""
from lib import *
x=load()["observations.json"];p=x["p"];X=np.arange(p,dtype=np.int64);v=np.zeros(p,dtype=np.int64)
for c in reversed(x["coefficients"]):v=(v*X+c)%p
r=np.nonzero(v==0)[0];a=",".join(map(str,r));print(a)
if chk(a,x["answer_sha256"]):save(a)
