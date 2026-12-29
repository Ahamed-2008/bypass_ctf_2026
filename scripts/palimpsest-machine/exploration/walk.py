exec(open('fam.py').read().split('def score')[0])
par=[-1,0,0,1,1,2,2,3,3,4];kids=[[1,2],[3,4],[5,6],[7,8],[9],[],[],[],[],[]]
sgn=[[{'+':1,'-':-1,'.':0}[c] for c in r[3]] for r in R]
def walks(A,M):
    out=[]
    def go(n,vis,ch):
        vis=vis|{n}
        if A[n]:
            nx=[par[n]] if par[n]>=0 else [None]
        else: nx=kids[n] or [None]
        for x in nx:
            c=ch+((n,x),) if (not A[n] and len(kids[n])>1) else ch
            if x is None or x in vis:
                if vis==M: out.append((c))
            elif x in M: go(x,vis,c)
    for s in M:
        k=len(out);go(s,frozenset(),())
        out[k:]=[(s,c) for c in out[k:]]
    return out
bad=0;D=[]
for r,d in zip(R,sgn):
    A=[int((r[2][i]+d[i])%26 in Es[i]) for i in range(10)]
    M=frozenset(i for i in range(10) if d[i]);ws=walks(A,M);D.append(ws)
    if not ws: bad+=1;print('BAD',r[0],r[1],sorted(M),[i for i in M if A[i]])
print(bad,len(R),'unique',sum(len(w)==1 for w in D))
if __name__=='__main__':
  for r,d,w in zip(R,sgn,D):
    if r[0][0]=='R':print(r[0],r[1],r[2],r[3],w)