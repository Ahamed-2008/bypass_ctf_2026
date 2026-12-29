# Quadratic assignment by branch and bound; the C++ search is cordyceps-census/qap.cpp.
import subprocess, tempfile
from lib import *
import lib
census=os.path.dirname(os.path.abspath(lib.__file__));src=open(os.path.join(census,"solvers","coupled_placement.py")).read()
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(["g++","-O3","-w","-o",f"{tmp}/qap",os.path.join(census,"qap.cpp")],check=True)
    exec(src.replace("./qap",f"{tmp}/qap"),globals())
