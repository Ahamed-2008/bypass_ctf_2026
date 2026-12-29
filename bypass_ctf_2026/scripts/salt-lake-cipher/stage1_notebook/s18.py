from sl import *
o=rec(18)['observations'];P=257;N=19;F_=o['F']
def comp(F,G):
    r=[0]
    for c in F[::-1]:
        r=(pmul(r,G,P) or [0])[:N];r[0]=(r[0]+c)%P
    return r+[0]*(N-len(r))
iv=pow(F_[1],-1,P);G=[0,iv]+[0]*(N-2)
for k in range(2,N):G[k]=-comp(F_,G)[k]*iv%P
print(comp(F_,G));done(18,G)
