from lib import *
from fractions import Fraction
x=load(19,1)["press.json"];W=sum(x["weights"]);t=Fraction(int(x["tag_hex"],16),2**x["denominator_power"]);s=""
for _ in range(x["length"]):
    v=t*W;c=0
    for a,w in zip(x["alphabet"],x["weights"]):
        if v<c+w:break
        c+=w
    s+=a;t=(v-c)/w
print(s,zlib.crc32(s.encode())==x["crc32"]);save(19,1,s)
x=load(19,2)["inventory.json"];I=x["items"]
B=10**13;val=lambda i:i["mass"]+B*(i["flux"]+B*(100**i["class"]))
T=x["total_mass"]+B*(x["total_flux"]+B*sum(c*100**k for k,c in enumerate(x["class_counts"])))
def sums(l):
    s=[0]
    for i in l:s+=[v+val(i) for v in s]
    return s
a=sums(I[:18]);b={v:i for i,v in enumerate(sums(I[18:]))};S=[]
for i,v in enumerate(a):
    if T-v in b:S.append(",".join(sorted([I[k]["id"] for k in range(18) if i>>k&1]+[I[18+k]["id"] for k in range(18) if b[T-v]>>k&1])))
print(S);assert len(S)==1;save(19,2,S[0]);nxt(20)
