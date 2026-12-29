import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# shared by stages 10 and 17: recover two polynomials from unordered evaluation pairs
import random
from lib import solve_mod
def recover(rows,p,dg,nb):
    ev=lambda c,x:sum(a*pow(x,i,p) for i,a in enumerate(c))%p
    def robust(pts,deg):
        while True:
            S=random.sample(pts,deg+1);c=solve_mod([[pow(x,i,p) for i in range(deg+1)] for x,_ in S],[y for _,y in S],p)
            if c and sum(ev(c,x)!=y for x,y in pts)<=nb: return c
    s=robust([(x,(u+v)%p) for x,(u,v) in rows],dg);q=robust([(x,u*v%p) for x,(u,v) in rows],2*dg)
    h=[0]*(2*dg+1)
    for i in range(dg+1):
        for j in range(dg+1): h[i+j]=(h[i+j]+s[i]*s[j])%p
    h=[(h[i]-4*q[i])%p for i in range(2*dg+1)]          # (f-g)^2 = (f+g)^2 - 4fg
    lead=next(z for z in range(p) if z*z%p==h[2*dg]);r=[0]*(dg+1);r[dg]=lead
    for k in range(1,dg+1):                              # polynomial square root, top-down
        acc=sum(r[i]*r[2*dg-k-i] for i in range(dg-k+1,dg) if dg-k+1<=2*dg-k-i<=dg-1)
        r[dg-k]=(h[2*dg-k]-acc)*pow(2*lead,-1,p)%p
    i2=pow(2,-1,p);f=[(a+c)*i2%p for a,c in zip(s,r)];g=[(a-c)*i2%p for a,c in zip(s,r)]
    bad=sorted(x for x,(u,v) in rows if sorted([ev(f,x),ev(g,x)])!=sorted([u,v]))
    assert len(bad)==nb
    lo,hi=sorted([f,g]);return lo,hi,bad
