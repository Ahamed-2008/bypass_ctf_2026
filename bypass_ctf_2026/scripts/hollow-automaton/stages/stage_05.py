from lib import *
import networkx as nx
x=load(5,1)["observations.json"];inv={c:b for a,b,c in x["probes"]}
a=",".join(str(inv[t]) for t in x["target"]);print(a)
if chk(a,x["answer_sha256"]):save(5,1,a)
x=load(5,2)["reservoir.json"];G=nx.MultiDiGraph()
G.add_nodes_from(range(x["nodes"]));G.nodes[0]["demand"]=-x["demand"];G.nodes[x["nodes"]-1]["demand"]=x["demand"]
# split multiedges via mid nodes
D=nx.DiGraph();D.add_nodes_from(G.nodes(data=True))
for i,u,v,c,w in x["edges"]:D.add_edge(u,i,capacity=c,weight=w);D.add_edge(i,v,capacity=c,weight=0)
c,f=nx.network_simplex(D)
a=f"{c}|"+",".join(f"{e[0]}:{f[e[1]][e[0]]}" for e in sorted(x["edges"]) if f[e[1]][e[0]]);print(a);save(5,2,a);nxt(6)
