# Trusted totals plus random measurement subsets, solved mod a prime; accept the counted faults.
from lib import *
x=load()["projection.json"];w,h=x["width"],x["height"];n=w*h;P=1000003;rng=random.Random(1)
T=[[int(i//w==r) for i in range(n)] for r in range(h)]+[[int(i%w==c) for i in range(n)] for c in range(w)]
t=x["row_totals"]+x["column_totals"];Q=x["measurements"];A=np.array([q["mask"] for q in Q]);y=np.array([q["reading"] for q in Q])
while True:
    k=rng.sample(range(len(Q)),n-w-h+2);v=solve_mod(T+A[k].tolist(),t+y[k].tolist(),P)
    if v is None or v.max()>x["max_cell"]:continue
    bad=np.nonzero(A@v!=y)[0]
    if len(bad)==x["faults"] and (np.array(T)@v==t).all():break
save("".join(map(str,v))+"|"+",".join(sorted(Q[i]["id"] for i in bad)))
