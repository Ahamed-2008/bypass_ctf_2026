from sl import *
o=rec(6)['observations'];M=1
for p,_ in o['rows']:M*=p
rs=[]
for p,a in o['rows']:
    s=sqrtmod(a,p);u=(M//p)*pow(M//p,-1,p);rs.append([s*u%M,(p-s)*u%M])
done(6,*[N for t in itertools.product(*rs) for N in [sum(t)%M] if N%o['check_modulus']==o['check']])
