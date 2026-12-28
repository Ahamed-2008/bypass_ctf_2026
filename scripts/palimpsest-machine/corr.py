exec(open('fam.py').read().split('def score')[0])
par=[-1,0,0,1,1,2,2,3,3,4]
Y={f'mv{i}':popc[:,i] for i in range(10)}
top=np.array([next(i for i in range(10) if p[i] and (i==0 or not p[par[i]])) for p in popc])
Y|={f'top{i}':(top==i)*1 for i in range(10)}
Y['size']=popc.sum(1)
X={f'E{i}':En[:,i] for i in range(10)}|{f'par{i}':W[:,i]%2 for i in range(10)}|{f'hi{i}':(W[:,i]>=13)*1 for i in range(10)}
En2=np.array([[int((w[i]+1)%26 in Es[i]) for i in range(10)] for w in W]);X|={f'E+{i}':En2[:,i] for i in range(10)}
X|={f'E{i}^E{j}':En[:,i]^En[:,j] for i in range(10) for j in range(i)}
X['parE']=En.sum(1)%2;X['parW']=W.sum(1)%2;X['t2']=T%2;X['t3']=(T%3==0)*1
sg=np.array([[{'+':1,'-':-1,'.':0}[c] for c in r[3]] for r in R])
for i in range(1,10):
    p=par[i]
    Y[f'edge{p}-{i}|p']=np.where(popc[:,p]==1,popc[:,i],np.nan);Y[f'edge{p}-{i}|c']=np.where(popc[:,i]==1,popc[:,p],np.nan)
    Y[f'sg{p}{i}']=np.where(popc[:,p]*popc[:,i]==1,sg[:,p]*sg[:,i],np.nan)
o=[]
for a,y in Y.items():
    g=~np.isnan(y.astype(float))
    for b,x in X.items():
        yy=y[g].astype(float);xx=x[g].astype(float)
        if len(yy)<15 or yy.std()==0 or xx.std()==0: continue
        r=np.corrcoef(yy,xx)[0,1];o.append((abs(r)*len(yy)**.5,round(r,2),len(yy),a,b))
o.sort(reverse=True)
for x in o[:45]:print(x)