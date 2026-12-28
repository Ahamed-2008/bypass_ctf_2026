"""Fractional Press"""
from lib import *
from fractions import Fraction
from fractions import Fraction
x=load()["press.json"];W=sum(x["weights"]);t=Fraction(int(x["tag_hex"],16),2**x["denominator_power"]);s=""
for _ in range(x["length"]):
    v=t*W;c=0
    for a,w in zip(x["alphabet"],x["weights"]):
        if v<c+w:break
        c+=w
    s+=a;t=(v-c)/w
print(s,zlib.crc32(s.encode())==x["crc32"]);save(s)
