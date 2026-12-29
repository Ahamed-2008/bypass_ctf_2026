from sl import *
o=rec(33)['observations'];I=o['items'];p=o['p']
done(33,*[list(t) for t in itertools.combinations(range(len(I)),5) if all(sum(pow(I[i],k+1,p) for i in t)%p==m for k,m in enumerate(o['moments']))])
