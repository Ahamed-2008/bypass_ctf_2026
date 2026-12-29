# Brute-force rule and export rotation on the calibration runs, then rewind the main process.
from lib import *
x=load()["loom.json"];w=x["width"];M=(1<<w)-1
rot=lambda v,k:((v>>k)|(v<<(w-k)))&M          # bit 0 is leftmost, so a left rotation shifts down
def F(rule,b):
    l=((b<<1)|(b>>(w-1)))&M;r=((b>>1)|(b<<(w-1)))&M;o=0
    for i in range(8):
        if rule>>i&1:o|=(l if i&4 else ~l)&(b if i&2 else ~b)&(r if i&1 else ~r)
    return o&M
fits=[]
for rule in range(256):
    R=[]
    for c in x["calibration"]:
        a,b=c["initial"]
        for _ in range(c["steps"]):a,b=b,a^F(rule,b)
        R.append((a,b,c["exported"]))
    fits+=[(rule,k) for k in range(w) if all([rot(a,k),rot(b,k)]==e for a,b,e in R)]
print(fits);assert len(fits)==1
rule,k=fits[0];p,q=(rot(v,(w-k)%w) for v in x["exported_terminal"])
for _ in range(x["main_steps"]):p,q=q^F(rule,p),p
for kk in ((w-k)%w,k):save(f"{rule},{kk},{p},{q}")
