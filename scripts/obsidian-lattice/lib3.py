from lib2 import *
def view(D):
    for f in sorted(os.listdir(D)):print(f,os.path.getsize(D+'/'+f))
@rec('State Bus')
def _(D):
    d=J(D);T={(s,o):(i,n) for s,i,o,n in d['probes']};s=0;r=''
    for o in d['target']:i,s=T[s,o];r+=str(i)
    return r
@rec('Network Projection')
def _(D):
    d=J(D,'network.json');N=d['nodes'];n=len(N);L=d['label_calibration']
    pm=[C(a.index(b[j]) for a,b in L if b[j] in a).most_common(1)[0] for j in range(n)];perm=[p for p,_ in pm]
    need(sorted(perm)==list(range(n)),'perm');T=d['probe_tests'];P=1000003;A={}
    X=[t['probe'] for t in T]
    for j in range(n):
        g,h=ransac(X,[t['measured'][j] for t in T],P,len(T)-d['max_corrupt_per_channel']);need(g>=len(T)-d['max_corrupt_per_channel'] and set(h)<={0,1});A[perm[j]]=h
    need(all(A[i][k]==A[k][i] and not A[i][i] for i in range(n) for k in range(n)),'sym')
    return ','.join(f'{N[i]}>{N[k]}' for i in range(n) for k in range(i+1,n) if A[i][k])+'|'+','.join(map(str,perm))