# Modular clock bank: fit each channel's gain and bias, then CRT over subsets that drop 5 channels until the value fits under 2^150.
from lib import *
import hashlib
o,e=note(6);c=e['channel-calibration.json']['channels'];d=e['captures.json'];cp={r['channel']:r['captured'] for r in d['records']};R=[]
for ch in c:
    p=ch['modulus'];b=(0,)
    for (x,t),(y,u) in itertools.combinations(ch['test_vectors'],2):
        if (x-y)%p==0: continue
        g=(t-u)*pow(x-y,-1,p)%p;h=(t-g*x)%p
        b=max(b,(sum((g*a+h-v)%p==0 for a,v in ch['test_vectors']),g,h))
    R.append((ch['channel'],p,(cp[ch['channel']]-b[2])*pow(b[1],-1,p)%p))
M=1
for r in R:M*=r[1]
T=[r*(M//p)*pow(M//p,-1,p) for _,p,r in R]
S=sum(T)%M
for B in itertools.combinations(range(24),5):
    m=M
    for i in B:m//=R[i][1]
    x=S%m
    if x<2**150: break
else: raise SystemExit('none')
bad=[n for n,p,r in R if x%p!=r];print(bad,hashlib.sha256(x.to_bytes(19,'big')).hexdigest()==d['sha256'])
commit(6,f"{x}|{','.join(bad)}")
