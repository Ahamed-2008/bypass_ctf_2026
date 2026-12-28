"""Exponent Ledger"""
from lib import *
from collections import Counter,defaultdict
o=load()["observations.json"];p=o["p"];X=[]
for b,y in o["calibration"]:
    v=1;e=0
    while v!=y:v=v*b%p;e+=1
    X.append(e)
s="".join(chr(pow(t,pow(X[j%8],-1,65536),p)) for j,t in enumerate(o["target"]))
print(s,hashlib.sha256(s.encode()).hexdigest()==o["answer_sha256"]);save(s)
