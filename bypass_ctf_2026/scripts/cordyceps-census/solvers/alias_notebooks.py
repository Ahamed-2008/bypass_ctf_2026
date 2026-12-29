"""Alias Notebooks"""
from lib import *
import networkx as nx
x=raw()["observations.json"];G=nx.Graph()
for a,u in x["aliases"]:
    for l,v in x["locations"]:
        if sum(p!=q for p,q in zip(u,v))==11:G.add_edge("a"+a,"l"+l)
print(sorted(Counter(G.degree("a"+a) for a,_ in x["aliases"]).items()));m=nx.bipartite.maximum_matching(G,["a"+a for a,_ in x["aliases"]])
put(",".join(m["a"+a][1:] for a,_ in x["aliases"]),x["answer_sha256"])
