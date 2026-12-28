"""Coupled Placement"""
from lib import *
import subprocess
import subprocess
x=load()["placement.json"]
i="11 "+" ".join(str(-1 if v is None else v) for M in(x["distance"],x["placement"],x["interaction"]) for r in M for v in r)
o=subprocess.run("./qap",input=i,capture_output=True,text=True).stdout.split();print(o);save(o[0])
