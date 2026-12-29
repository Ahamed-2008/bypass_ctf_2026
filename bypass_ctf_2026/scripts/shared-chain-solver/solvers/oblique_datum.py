# Fit each frame's affine map by consensus, move the stations to global axes, then trilaterate.
from fractions import Fraction
from lib import *
d=load()["observations.json"];P=1000003;rng=random.Random(1);maps={};bad=[]
sg=lambda v:v-P if v>P//2 else v
for f in sorted({r[1] for r in d["calibration"]}):
    R=[r for r in d["calibration"] if r[1]==f];A=[[r[2],r[3],1] for r in R]
    m=[[sg(int(v)) for v in ransac(A,[r[k] for r in R],P,13)] for k in (4,5)]
    maps[f]=lambda x,y,m=m:tuple(a*x+b*y+c for a,b,c in m)
    miss=[r[0] for r in R if maps[f](r[2],r[3])!=(r[4],r[5])];assert len(miss)==6;bad+=miss
St=[(i,*maps[f](x,y),q) for i,f,x,y,q in d["ranges"]]
while True:
    (_,x0,y0,q0),(_,x1,y1,q1),(_,x2,y2,q2)=rng.sample(St,3)
    a,b,c=2*(x1-x0),2*(y1-y0),q0-q1+x1*x1-x0*x0+y1*y1-y0*y0
    e,g,h=2*(x2-x0),2*(y2-y0),q0-q2+x2*x2-x0*x0+y2*y2-y0*y0;D=a*g-b*e
    if not D or (c*g-b*h)%D or (a*h-c*e)%D:continue
    X,Y=(c*g-b*h)//D,(a*h-c*e)//D
    out=[i for i,x,y,q in St if (x-X)**2+(y-Y)**2!=q]
    if len(St)-len(out)==24:break
save(f"{X},{Y}|{','.join(sorted(bad))}|{','.join(sorted(out))}")
