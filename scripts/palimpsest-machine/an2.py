exec(open('walk.py').read().split("if __name__")[0])
import collections
# recover sign state per wheel (last known; + initially), contiguous within message only approx
sg=[];cur=None;last=None;prevmoves=[]
for r,d in zip(R,sgn):
    if r[1]==0: cur=[1]*10;cnt=[0]*10
    sg.append(cur[:]+cnt[:]);
    for i in range(10):
        if d[i]:cur[i]=d[i];cnt[i]+=1
sg=np.array(sg);dd=np.array(sgn)
print('source hist',collections.Counter(w[0][0] for w in D if len({x[0] for x in w})==1))
aft=(W+dd)%26;Ea=np.array([[int(a[i] in Es[i]) for i in range(10)] for a in aft])
feats={}
for i in range(10):
    feats[f'E{i}']=En[:,i];feats[f'Ea{i}']=Ea[:,i];feats[f'p{i}']=W[:,i]%2;feats[f'pa{i}']=aft[:,i]%2
    feats[f's{i}']=(sg[:,i]<0)*1;feats[f'hi{i}']=(W[:,i]>=13)*1;feats[f'c{i}']=sg[:,10+i]%2;feats[f'sa{i}']=(dd[:,i]<0)*1
    for j in range(i):feats[f'gt{i}{j}']=(W[:,i]>W[:,j])*1;feats[f'gta{i}{j}']=(aft[:,i]>aft[:,j])*1
feats['t']=T%2
feats['pw']=W.sum(1)%2;feats['pE']=En.sum(1)%2;feats['P']=P%2;feats['K']=K%2
names=list(feats);F=np.array([feats[n] for n in names]).T
for nd in range(4):
    ix=[];y=[]
    for i,w in enumerate(D):
        ch={dict(x[1]).get(nd) for x in w}
        if len(ch)==1 and None not in ch: ix.append(i);y.append(kids[nd].index(ch.pop()))
    y=np.array(y);X=F[ix];print('node',nd,len(y),y.mean())
    o=[]
    for a in range(len(names)):
        for b in range(a+1):
            v=X[:,a]^X[:,b] if a!=b else X[:,a]
            m=(v==y).mean();o.append((max(m,1-m),names[a],names[b] if a!=b else ''))
    o.sort(reverse=True);print(o[:7])
for i in range(10):
    ix=[k for k in range(len(R)) if dd[k,i] and True];y=(dd[ix,i]*sg[ix,i]<0)*1
    X=F[ix];o=[]
    for a in range(len(names)):
        if names[a].startswith('sa') : continue
        v=X[:,a];c=np.corrcoef(v,y)[0,1] if v.std() and y.std() else 0;o.append((abs(c),names[a]))
    o.sort(reverse=True);print('flip',i,len(y),y.sum(),o[:5])
    y=(dd[ix,i]<0)*1;o=[]
    for a in range(len(names)):
      if names[a].startswith('sa'): continue
      for b in range(a+1):
        if names[b].startswith('sa'): continue
        v=X[:,a]^X[:,b] if a!=b else X[:,a];m=(v==y).mean();o.append((max(m,1-m),names[a],names[b] if a!=b else ''))
    o.sort(reverse=True);print('sign',o[:3])