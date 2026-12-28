import json,hashlib,sys;sys.path.insert(0,'.')
from modlib import *
d=json.load(open('rec14_1/observations.json'));P=d['p'];X=[];Y=[]
for u,v,y in d['shares']:
    x=[x for x in range(1,101) if (x*x+17*x+9)%P==u and (x**3+3*x)%P==v];assert len(x)==1
    X.append([pow(x[0],i,P) for i in range(12)]);Y.append(y)
r=ransac(X,Y,P,31);a=','.join(map(str,r[1]));print(r,hashlib.sha256(a.encode()).hexdigest()==d['answer_sha256']);json.dump(a,open('a14b.json','w'))