exec(open('an3.py').read().split("if __name__=='__main__'")[0])
ev=[]  # (a,b,i,flip, dirn)
for i,r in enumerate(R):
    os={tuple(order(i,w)[0]) for w in D[i]}
    if len(os)!=1: continue
    o=os.pop()
    for a,b in zip(o,o[1:]):
        # next move of b, contiguous
        j=i+1
        while j<len(R) and R[j][0]==r[0] and R[j][1]==R[j-1][1]+1 and not dd[j,b]: j+=1
        if j<len(R) and R[j][0]==r[0] and R[j][1]==R[j-1][1]+1: ev.append((a,b,i,int(dd[j,b]!=dd[i,b]),'dn' if par[b]==a else 'up'))
print(len(ev),sum(e[3] for e in ev))
y=np.array([e[3] for e in ev]);A=np.array([[W[i][a],aft[i][a],W[i][b],aft[i][b],dd[i,a],dd[i,b],En[i,a],Ea[i,a],En[i,b],Ea[i,b],T[i],P[i],K[i]] for a,b,i,f,dn in ev])
nm='wa aa wb ab da db Ea Eaa Eb Eab t P K'.split()
o=[]
for x in range(13):
    for z in range(13):
        for m in (2,3,4,5):
          for ca in range(1,m):
            v=(A[:,x]*ca+(A[:,z] if z!=x else 0))%m
            for k in range(m): 
                q=(v==k)*1;s=(q==y).mean();o.append((max(s,1-s),nm[x],ca,nm[z] if z!=x else '',m,k))
        if z!=x:
            s=((A[:,x]>A[:,z])==y).mean();o.append((max(s,1-s),nm[x],'>',nm[z]))
            for k in range(26):
                for g in (1,2,3,4,5,8,13):
                    s=(((A[:,x]-A[:,z]+k)%26<g)==y).mean();o.append((max(s,1-s),nm[x],'-',nm[z],k,g))
o.sort(key=lambda t:-t[0]);print(o[:12])
for e,a in sorted(zip(ev,A.tolist()),key=lambda q:(q[0][3],q[0][4])): print(e[:2],e[3],e[4],a[:10])