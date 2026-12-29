# Backtracking placement; the solver itself lives in winter-protocol/solvers.py.
import importlib.util, os
from lib import *
path=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","winter-protocol","solvers.py")
spec=importlib.util.spec_from_file_location("winter_solvers",path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
save(m.mosaic(None,{f["name"]:f for f in FILES}))
