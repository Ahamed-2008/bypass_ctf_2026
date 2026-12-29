"""Directory Rollback"""
from lib import *
x=raw()["observations.json"];J=sorted(x["journal"]);print(Counter((j[1],len(j)) for j in J),[j for j in J if j[1] not in("xor","rename")][:6],Counter(Counter(j[0] for j in J).values()),J[0][0],J[-1][0])
S={k:bytearray.fromhex(v) for k,v in x["initial"].items()};cp={};last=None
for j in J:
    o=j[1];a=j[2:]
    if o=="xor":
        b=bytes.fromhex(a[2]);
        for i,z in enumerate(b):S[a[0]][a[1]+i]^=z
    elif o=="rename":S[a[1]]=S.pop(a[0])
    elif o=="checkpoint":cp[a[0] if a else None]={k:v[:] for k,v in S.items()}
    elif o=="rollback":S={k:v[:] for k,v in cp[a[0] if a else None].items()}
    else:print("??",j)
put(S[x["target"]].hex(),x["answer_sha256"])
