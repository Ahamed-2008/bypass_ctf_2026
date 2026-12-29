# Same puzzle as Hollow Automaton stage 33, part 2; run that half of the script on this record.
import os
from lib import *
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","hollow-automaton","stages","stage_33.py")).read()
src=src[src.index("r=raw(33,2)"):].replace("nxt(34)","pass")
here=raw
exec(src,{**globals(),"raw":lambda *_:{k:json.loads(v) if isinstance(v,bytes) else v for k,v in here().items()},"save":lambda i,n,a:save(a)})
