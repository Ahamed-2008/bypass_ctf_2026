from sl import *
o=rec(12)['observations'];P=o['p'];n=len(o['left'][0])
r=rref(nullsp(nullsp(o['left'],n,P)+nullsp(o['right'],n,P),n,P),P)[0];print(len(r));done(12,r)
