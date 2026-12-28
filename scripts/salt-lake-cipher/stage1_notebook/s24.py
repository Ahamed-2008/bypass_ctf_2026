from sl import *
o=rec(24)['observations'];P=o['p'];R=o['rows']
A,b=ransac([(x,y) for x,y,_ in R],8,P,0);C,b2=ransac([(x,z) for x,_,z in R],8,P,6);print(len(b2))
i,v=o['B_anchor'];k=(C[i]-v)*pow(A[i],-1,P)%P;B=[(c-k*a)%P for a,c in zip(A,C)]
done(24,[k,A,B],[k]+A+B)
