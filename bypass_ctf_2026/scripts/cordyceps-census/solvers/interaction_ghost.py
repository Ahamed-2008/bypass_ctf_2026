"""Interaction Ghost"""
from lib import *
import wave,io
x=load()["samples.json"];P=65537;Y=[w["output"] for w in x["rows"]];H=[]
for i,j in itertools.combinations(range(6),2):
    X=np.array([[1]+w["features"]+[w["features"][i]*w["features"][j]] for w in x["rows"]])
    s=ransac(X,Y,P,30,tries=3000)
    if s is not None:
        s=[int(v)-P if v>P//2 else int(v) for v in s];bad=sorted(w["id"] for w,p,y in zip(x["rows"],X@np.array(s),Y) if p!=y);H.append((i,j,s,bad))
print(H);i,j,s,bad=H[0];assert len(H)==1 and len(bad)==14
save(f"{i},{j}|"+",".join(map(str,s))+"|"+",".join(bad))
