from sl import *
o=rec(21)['observations'];P=o['p'];A,B=o['A'],o['B'];X=mmul(mmul(minv(A,P),o['U'],P),minv(B,P),P)
print(mmul(mmul(B,X,P),A,P)==o['V']);done(21,[v for r in X for v in r],X)
