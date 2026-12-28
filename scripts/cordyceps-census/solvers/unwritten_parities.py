"""Unwritten Parities"""
from lib import *
x=load()["parity-card.json"];N=169;rows=[1<<int(k)|v<<N for k,v in x["known"].items()]
for p in x["parities"]:rows.append(sum(1<<c for c in p["cells"])|p["parity"]<<N)
s,rk=gf2(rows,N);a="".join(str(s>>i&1) for i in range(N));print(rk,zlib.crc32(a.encode())==x["checksum"]);save(a)
