import json,numpy as np,itertools
m=json.load(open('x/machine.json'));Es=[set(e) for e in m['engage']];par=m['linkage']['parent'];kids=[m['linkage']['children'][str(i)] for i in range(10)]
def step(w,d,s):
    w=w[:];d=d[:];vis=[];n=s;fr=None
    while True:
        w[n]=(w[n]+d[n])%26;vis.append(n)
        if fr is not None and w[fr]>w[n]: d[n]=-d[n]
        if w[n] in Es[n]: x=par[n]
        else: x=-1 if not kids[n] else kids[n][0] if len(kids[n])==1 or d[n]==1 else kids[n][1]
        if x<0 or x in vis: return w,d,vis
        fr=n;n=x
if __name__=='__main__':
  S=json.load(open('x/samples.json'))['messages'];data=[]  # q,t,w,d,src set
  q=None
  for l in open('out4.txt'):
    if l.startswith('MSG'): q=int(l.split()[1]);d=[1]*10;w=S[q]['start_windows'];continue
    a=l.split();ww=list(map(int,a[2].strip(',').split(',')))
    if ww!=w or float(a[1])<.99: print('uncertain',q,a);
    if ww!=w: w=None
    if w is None: continue
    s=int(a[4]);data.append((q,int(a[0]),w,d,{s},S[q]['plaintext'][int(a[0])],S[q]['ciphertext'][int(a[0])],float(a[1])));w,d,_=step(w,d,s)
  for r in json.load(open('x/short_records.json'))['records']:
    st=[(r['start_windows'],[1]*10)]
    for t,nw in enumerate(r['windows_after_each_press']):
        ns=[];ss=set()
        for w,d in st:
            for s in range(10):
                a,b,_=step(w,d,s)
                if a==nw: ss.add(s);ns.append((a,b))
        if len(ss)!=1: print(r['id'],t,ss)
        if len(ns)!=1: 
            if not ns: break
        data.append((r['id'],t,st[0][0],st[0][1],ss,r['plaintext'][t],r['ciphertext'][t],1.0));st=ns
  json.dump([(a,b,c,d,sorted(e),f,g,h) for a,b,c,d,e,f,g,h in data],open('D.json','w'))
  print(len(data))