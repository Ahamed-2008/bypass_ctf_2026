# Order-11 linear recurrence mod 65537 with one false value per trace: RANSAC fit of the coefficients, then forecast 32 terms.
from lib import *
o,e=note(2);d=e['recurrence.json'];p=65537;T=d['traces'];random.seed(1)
while 1:
    C=random.sample(T,11);c=solve([t[:11][::-1] for t in C],[t[11] for t in C],p)
    if c and sum(sum(a*b for a,b in zip(c,t[:11][::-1]))%p==t[11] for t in T)>40:break
def ev(s,n):
    s=s[:]
    for _ in range(n): s.append(sum(a*b for a,b in zip(c,s[::-1]))%p)
    return s[11:]
print({sum(a!=b for a,b in zip(ev(t[:11],7),t[11:])) for t in T})
commit(2,','.join(map(str,c))+'|'+','.join(map(str,ev(d['terminal_seed'],32))))
