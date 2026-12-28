"""Violet Transit: Curfew Network"""
from lib import *
W=raw()["network.json"];nodes=W["nodes"];cp=W["checkpoints"];E=defaultdict(list)
for e in W["edges"]:E[e[1]].append(e)
print("fwd",all(nodes.index(e[1])<nodes.index(e[2]) for e in W["edges"]));cols=sorted({e[7] for e in W["edges"]});ci={c:i for i,c in enumerate(cols)};full=(1<<len(cols))-1;print(cols)
cur=defaultdict(dict);cur[nodes[0]][0,0,0,0,None,0,0]=(0,(nodes[0],),"");fin=[]
for n in nodes:
    for (t,en,rk,mask,last,vis,vs),(c,path,vid) in cur.pop(n,{}).items():
        if n==nodes[-1]:
            if vis==2 and mask==full and vs==2:fin.append((c,t,path,vid))
            continue
        for e in E[n]:
            d=t
            while (d-e[9])%e[8]>=e[10]:d+=1
            ar=d+e[4];e2=en+e[5];r2=rk+e[6]
            if ar>W["deadline"] or e2>W["energy"] or r2>W["risk"]:continue
            ch=W["change_fee"] if last is not None and last!=e[7] else 0
            v2=vis+(vis<2 and e[2]==cp[vis])
            if nodes.index(e[2])>nodes.index(cp[1]) and v2<2:continue
            o=[(e[3],vs,vid)]
            if vs==1 and e[7]==W["permit_color"]:o.append((max(0,e[3]-W["permit_discount"]),2,e[0]))
            for tl,vv,vd in o:
                if v2>=1 and vv==0:vv=1
                k=(ar,e2,r2,mask|1<<ci[e[7]],e[7],v2,vv);v=(c+tl+ch,path+(e[2],),vd);D=cur[e[2]]
                if k not in D or v<D[k]:D[k]=v
fin.sort();print(len(fin),fin[:2]);c,t,p,v=fin[0];put(">".join(p)+f"|{v}|{c}|{t}")
