import json,functools
J=json.load(open('rec09_1/job-shop.json'))['jobs'];n=len(J)
@functools.lru_cache(None)
def f(c,j,m):
    if sum(c)==3*n:return (max(m),())
    b=None
    for i in range(n):
        if c[i]==3:continue
        k,d=J[i][c[i]];t=max(j[i],m[k])+d
        r=f(c[:i]+(c[i]+1,)+c[i+1:],j[:i]+(t,)+j[i+1:],m[:k]+(t,)+m[k+1:]);r=(r[0],(i,)+r[1])
        if b is None or r<b:b=r
    return b
r=f((0,)*n,(0,)*n,(0,0,0));print(r,f.cache_info().currsize)
json.dump([json.load(open('a9a.json')),f'{r[0]}|'+','.join(map(str,r[1]))],open('ans09.json','w'))