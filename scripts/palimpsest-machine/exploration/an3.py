exec(open('an2.py').read().split("print('source")[0])
def order(i,w):
    s,ch=w;ch=dict(ch);A=[int((W[i][j]+dd[i][j])%26 in Es[j]) for j in range(10)]
    n=s;o=[]
    while True:
        o.append(n)
        x=par[n] if A[n] else (ch.get(n) if len(kids[n])>1 else (kids[n][0] if kids[n] else None))
        if x is None or x<0 or x in o: return o,('root' if x is not None and x<0 else 'leaf' if x is None else 'bounce%d'%x)
        n=x
if __name__=='__main__':
  rows=collections.defaultdict(list)
  last={}
  for i,r in enumerate(R):
    if r[1]==0:last={}
    if i and (R[i-1][0]!=r[0] or R[i-1][1]+1!=r[1]): last={}
    os=[order(i,w) for w in D[i]]
    for n in range(10):
        if not dd[i,n]: continue
        def role(o,e):
            k=o.index(n);en='src' if k==0 else ('dn' if par[n]==o[k-1] else 'up');ex=e if k==len(o)-1 else ('up' if par[n]==o[k+1] else 'dn');return en+'>'+ex
        rl=role(*os[0]) if len({role(*o) for o in os})==1 else '?'
        if n in last: 
            pr,ps=last[n];rows['prev '+pr].append(int(ps!=dd[i,n]));rows['now '+rl].append(int(ps!=dd[i,n]))
        last[n]=(rl,dd[i,n])
  for k in sorted(rows):print(k,len(rows[k]),sum(rows[k]))