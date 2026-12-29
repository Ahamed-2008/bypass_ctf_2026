# Line-solving DP plus branching; the solver itself is wlf-roll-call/solve_seq8_r0.py.
import os
from lib import *
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","wlf-roll-call","solve_seq8_r0.py")).read()
src=src[src.index("N = d0"):src.index('print(f"Solved!')]     # skip its file loading and saving
g={"d0":load()["damaged-clues.json"]};exec(src,g)
assert len(g["sols"])==1;save(g["sols"][0])
