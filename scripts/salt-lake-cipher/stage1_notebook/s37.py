from sl import *
o=rec(37)['observations'];P=257;S,T=o['S'],o['T'];A=[o['A0']]+[0]*5;iv=pow(2*A[0]-S[0],-1,P)
for k in range(1,6):
    A[k]=-(sum(A[i]*A[k-i] for i in range(k+1))-sum(S[i]*A[k-i] for i in range(k+1))+T[k])*iv%P
B=[(s-a)%P for s,a in zip(S,A)];print(pmul(A,B,P));done(37,[A,B])
