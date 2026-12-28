# Per-channel exponentiation mod 65537: discrete logs from the calibration, invert odd exponents mod 65536.
from lib import *
import hashlib
o,e=note(20);d=e['observations.json'];p=65537;L={};v=1
for i in range(65536):L[v]=i;v=v*3%p
E=[L[y] for _,y in d['calibration']]
s=''.join(chr(pow(t,pow(E[j%8],-1,65536),p)) for j,t in enumerate(d['target']))
print(s,hashlib.sha256(s.encode()).hexdigest()==d['answer_sha256']);commit(20,s)
