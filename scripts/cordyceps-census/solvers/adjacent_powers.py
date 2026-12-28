"""Adjacent Powers"""
from lib import *
import networkx as nx
import networkx as nx
x=load()["observations.json"];inv={c:b for a,b,c in x["probes"]}
a=",".join(str(inv[t]) for t in x["target"]);print(a)
if chk(a,x["answer_sha256"]):save(a)
