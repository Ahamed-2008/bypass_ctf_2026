from sl import *
o=rec(15)['observations'];P=257;n=17;cols=[];a=o['A'][:]
for _ in range(n):
    cols.append(a);t=a[-1];a=[0]+a[:-1];a[0]=(a[0]+t)%P;a[1]=(a[1]+t)%P
done(15,[v[0] for v in msolve([list(r) for r in zip(*cols)],[[v] for v in o['B']],P)])
