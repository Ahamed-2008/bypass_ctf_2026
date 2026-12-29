# usage: python3 aster_meridian.py map.png
# pip install numpy scipy ortools rapidfuzz pillow   (g++ is also needed)
import struct,zlib,hashlib,json,re,sys,os
import numpy as np, base64

data=open(sys.argv[1],'rb').read()
p=8;CH={}
while p<len(data):
  ln=struct.unpack('>I',data[p:p+4])[0];typ=data[p+4:p+8];body=data[p+8:p+8+ln]
  if typ==b'aSTr':
    seq=struct.unpack('>I',body[:4])[0];CH[seq]=body[4:]
  p+=12+ln
def dec(seq,prev,ct):
  ks=hashlib.shake_256(b"AM"+struct.pack(">I",seq)+prev).digest(len(ct))
  return zlib.decompress(bytes(a^b for a,b in zip(ct,ks)))

def parse_articles(html):
  # returns list of (title, list-of-json-objs)
  arts=[]
  for m in re.finditer(r'<h2>(.*?)</h2><pre>(.*?)</pre><script type="application/json">(.*?)</script>',html,re.S):
    title=m.group(1); jtxt=m.group(3)
    arts.append((title, json.loads(jtxt)))
  return arts

# ---------- solvers ----------
def s_spectrum(objs):
  from ortools.sat.python import cp_model
  j=objs[0]['json'];edges=j['edges'];costs=j['costs'];n=len(costs);K=len(costs[0])
  m=cp_model.CpModel();col=[m.NewIntVar(0,K-1,f'c{v}') for v in range(n)]
  cs=[]
  for v in range(n):
    cv=m.NewIntVar(0,max(costs[v]),f'k{v}');m.AddElement(col[v],costs[v],cv);cs.append(cv)
  for a,b in edges:m.Add(col[a]!=col[b])
  tot=m.NewIntVar(0,sum(max(r) for r in costs),'t');m.Add(tot==sum(cs));m.Minimize(tot)
  s=cp_model.CpSolver();s.Solve(m);opt=int(s.Value(tot));m.Add(tot==opt)
  for v in range(n):
    s2=cp_model.CpSolver();m.Minimize(col[v]);s2.Solve(m);val=int(s2.Value(col[v]));m.Add(col[v]==val)
  s3=cp_model.CpSolver();s3.Solve(m)
  return f"{opt}|"+''.join(str(int(s3.Value(col[v]))) for v in range(n))

def s_statebus(objs):
  j=objs[0]['json'];probes=j['probes'];target=j['target']
  out={};nxt={}
  for st,inp,o,ns in probes: out[(st,inp)]=o;nxt[(st,inp)]=ns
  inv={}
  for (st,inp),o in out.items(): inv[(st,o)]=inp
  st=0;res=[]
  for o in target:
    inp=inv[(st,o)];res.append(inp);st=nxt[(st,inp)]
  ans=''.join(map(str,res))
  if 'answer_sha256' in j: assert hashlib.sha256(ans.encode()).hexdigest()==j['answer_sha256']
  return ans

def s_polyform(objs):
  j=objs[0]['json'];W=j['width'];H=j['height']
  holes=set((x,y) for x,y in j['holes'])
  board=set((x,y) for x in range(W) for y in range(H) if (x,y) not in holes)
  pieces=j['pieces'];anchors=j['anchors']
  def orients(cells):
    res=[]
    pts=[tuple(c) for c in cells]
    for ref in (False,True):
      for k in range(4):
        cur=[]
        for (x,y) in pts:
          X,Y=(-x,y) if ref else (x,y)
          for _ in range(k): X,Y=-Y,X
          cur.append((X,Y))
        res.append(frozenset(cur))
    # dedupe
    uniq=[]
    for o in res:
      if o not in uniq: uniq.append(o)
    return uniq
  # build placements per piece covering anchor
  placements={}
  for pid,cells in pieces.items():
    ax,ay=anchors[pid]
    pls=[]
    for o in orients(cells):
      ol=list(o)
      for (cx,cy) in ol:
        # translate so that (cx,cy)->(ax,ay)
        dx,dy=ax-cx,ay-cy
        gc=set((x+dx,y+dy) for (x,y) in ol)
        if all(c in board for c in gc):
          if (ax,ay) in gc:
            pls.append(frozenset(gc))
    placements[pid]=list(set(pls))
  pids=list(pieces.keys())
  # exact cover backtracking
  cover={c:[] for c in board}
  for pid in pids:
    for pl in placements[pid]:
      for c in pl: cover[c].append((pid,pl))
  used=set();assign={};filled=set()
  order=pids
  sol={}
  import sys as _s;_s.setrecursionlimit(10000)
  # choose cell with fewest options
  def solve(filled,used,assign):
    if len(filled)==len(board): return dict(assign)
    # pick uncovered cell with min placements
    best=None;bestopts=None
    for c in board:
      if c in filled:continue
      opts=[(pid,pl) for (pid,pl) in cover[c] if pid not in used and pl.isdisjoint(filled)]
      if bestopts is None or len(opts)<len(bestopts):
        best=c;bestopts=opts
        if len(opts)==0: return None
    for (pid,pl) in bestopts:
      assign[pid]=pl;r=solve(filled|pl,used|{pid},assign)
      if r is not None: return r
      del assign[pid]
    return None
  res=solve(frozenset(),frozenset(),{})
  assert res is not None and len(res)==len(pids)
  parts=[]
  for pid in sorted(pids):
    cells=sorted(res[pid],key=lambda c:(c[1],c[0]))
    parts.append(pid+":"+",".join(f"{x}.{y}" for (x,y) in cells))
  return "|".join(parts)

def _ppm(b):
  # P6 24 24 255
  assert b[:2]==b'P6'
  idx=b.index(b'255\n')+4
  arr=np.frombuffer(b[idx:idx+24*24*3],dtype=np.uint8).reshape(24,24,3).astype(int)
  return arr
def _edges(img):
  # clockwise: top,right,bottom,left  each 22 RGB (exclude corners)
  top=img[0,1:23]; right=img[1:23,23]; bottom=img[23,1:23][::-1]; left=img[1:23,0][::-1]
  return [top,right,bottom,left]
def _rot_cw(img,k): return np.rot90(img,(-k)%4)
def s_mosaic(objs):
  card=None;tiles={}
  for o in objs:
    nm=o['name']
    if nm.endswith('mural-card.json'): card=o['json']
    elif nm.startswith('tiles/'):
      tid=nm.split('/')[1].split('.')[0]; tiles[tid]=_ppm(base64.b64decode(o['base64']))
  N=card['size'];anchor=card['anchor'];th=card['threshold']
  # precompute edges for each tile/rotation
  E={}  # (tid,rot)->[4 edges], rot = cw quarter turns applied
  dark={} # (tid,rot,side)->bool
  for tid,img in tiles.items():
    for k in range(4):
      ed=_edges(_rot_cw(img,k)); E[(tid,k)]=ed
      for sidx in range(4): dark[(tid,k,sidx)]=bool((np.array(ed[sidx])<=6).all())
  def dist(e1,e2): return int(np.abs(np.array(e1)-np.array(e2)[::-1]).sum())
  def match(tid1,k1,side1,tid2,k2,side2): 
    return (not dark[(tid1,k1,side1)]) and (not dark[(tid2,k2,side2)]) and dist(E[(tid1,k1)][side1],E[(tid2,k2)][side2])<=th
  # anchor orientation: top(0) and left(3) dark
  arot=None
  for k in range(4):
    if dark[(anchor,k,0)] and dark[(anchor,k,3)]: arot=k;break
  assert arot is not None
  # backtracking grid fill
  grid=[[None]*N for _ in range(N)]  # (tid,rot)
  used=set()
  TIDS=list(tiles.keys())
  def ok(r,c,tid,k):
    # border darkness
    if r==0 and not dark[(tid,k,0)]:return False
    if r==N-1 and not dark[(tid,k,2)]:return False
    if c==0 and not dark[(tid,k,3)]:return False
    if c==N-1 and not dark[(tid,k,1)]:return False
    # interior edges must be non-dark
    if r>0 and dark[(tid,k,0)]:return False
    if r<N-1 and dark[(tid,k,2)]:return False
    if c>0 and dark[(tid,k,3)]:return False
    if c<N-1 and dark[(tid,k,1)]:return False
    # match up neighbor: my top(0) vs above bottom(2)
    if r>0:
      a=grid[r-1][c]; 
      if not match(tid,k,0,a[0],a[1],2):return False
    if c>0:
      l=grid[r][c-1]
      if not match(tid,k,3,l[0],l[1],1):return False
    return True
  def solve(pos):
    if pos==N*N:return True
    r,c=divmod(pos,N)
    if r==0 and c==0:
      grid[0][0]=(anchor,arot);used.add(anchor)
      if solve(1):return True
      used.discard(anchor);grid[0][0]=None;return False
    for tid in TIDS:
      if tid in used:continue
      for k in range(4):
        if ok(r,c,tid,k):
          grid[r][c]=(tid,k);used.add(tid)
          if solve(pos+1):return True
          used.discard(tid);grid[r][c]=None
    return False
  assert solve(0)
  out=[]
  for r in range(N):
    for c in range(N):
      tid,k=grid[r][c];out.append(f"{tid}:{k}")
  return ",".join(out)

SOLVERS={
 'Interference Spectrum':s_spectrum,
 'State Bus':s_statebus,
 'Polyform Foundry':s_polyform,
 'Mosaic of Salt: Damaged Tesserae':s_mosaic,
}

import json,re,hashlib,sys,html as H,itertools,math,zlib,base64
from collections import Counter,defaultdict,deque
e=sys.modules[__name__]
PROMPT=['']
S=dict(e.SOLVERS)
def reg(t):
  def f(g):S[t]=g;return g
  return f
def chk(j,a):
  if 'answer_sha256' in j: assert hashlib.sha256(a.encode()).hexdigest()==j['answer_sha256'],('hash mismatch',a[:200])
  return a
def J(o,i=0):return o[i]['json']

@reg('Rotated Bit Bus')
def _(o):
  j=J(o);P=j['probes'];n=32;src=[]
  tot=0
  for b in range(n):
    best=sorted((sum(((x>>s)&1)^m!=((y>>b)&1) for x,y in P),s,m) for s in range(n) for m in(0,1))
    tot+=best[0][0];src.append(best[0][1:]);assert best[0][0]<best[1][0]
  assert len({s for s,m in src})==32,tot
  r=b''
  for t in j['target']:
    v=0
    for b,(s,m) in enumerate(src): v|=(((t>>b)&1)^m)<<s
    r+=v.to_bytes(4,'little')
  print('  errs',tot,r)
  for c in(r,r.rstrip(b'\0'),r.rstrip()):
    if hashlib.sha256(c).hexdigest()==j['answer_sha256']:return c.decode()
  raise Exception(r)

@reg('Drift Register')
def _(o):
  j=J(o);C=defaultdict(list)
  for c in j['calibration']:C[c['device']].append((c['reference'],c['raw']))
  cal={}
  for d in sorted(C):
    c=[]
    for g in j['gain_options']:
      for p in range(j['step_period_bounds'][0],j['step_period_bounds'][1]+1):
        b,k=Counter(r-g*t-t//p for t,r in C[d]).most_common(1)[0];c.append((k,g,b,p))
    c.sort(reverse=True);print('  ',d,len(C[d]),c[:3]);assert c[0][0]==len(C[d])-j['bad_per_device'];cal[d]=c[0][1:]
  T=[]
  for ev in j['events']:
    g,b,p=cal[ev['device']];r=ev['raw'];t0=int((r-b)/(g+1/p))
    s=[t for t in range(t0-5,t0+6) if g*t+b+t//p==r];assert len(s)==1;T.append((s[0],ev['id']))
  assert len({t for t,_ in T})==len(T)
  T.sort();return ','.join(i for _,i in T)+'|'+';'.join(f'{d}:{g},{b},{p}' for d,(g,b,p) in cal.items())

def stage1(path):
  from PIL import Image
  im=np.array(Image.open(path).convert('RGB')).astype(int);ink=im.sum(-1)<250
  meta=json.loads(re.search(rb'field-record\0(\{.*?\]\],"faults".*?\})',data).group(1))
  X0,Y0,cw,n=meta['atlas']
  def glyph(x,y):
    k=0
    for v in ink[y:y+7,x:x+5].flat:k=k*2+int(v)
    return k
  G=[[glyph(X0+cw*c+2,Y0+cw*r+1) for c in range(n)] for r in range(n)]
  F=dict(zip(sorted({g for r in G for g in r}),'J462CGOQASLYXVUWHKNM3DPBR7ZTI5FE'));assert len(F)==32
  T=np.array([[F[g] for g in r] for r in G]);A=im[Y0:Y0+cw*n:cw,X0:X0+cw*n:cw]
  dg={g:ch for g,ch in F.items() if ch in '234567'}
  for ch,s in (('0','.###.#...##..###.#.###..##...#.###.'),('1','..#...##....#....#....#....#...###.'),('8','.###.#...##...#.###.#...##...#.###.'),('9','.###.#...##...#.####....#....#.###.')):dg[int(s.replace('#','1').replace('.','0'),2)]=ch
  cand=[]
  for x,y,s,k in meta['plates']:
    P=im[y:y+s*k:s,x:x+s*k:s];tags=[]
    for r in range(k):
      for c in range(k):
        if im[y+s*r+6,x+s*c+5].sum()>725:tags.append((int(dg[glyph(x+s*c+6,y+s*r+7)]+dg[glyph(x+s*c+12,y+s*r+7)]),r,c))
    tags.sort();assert [t[0] for t in tags]==list(range(1,len(tags)+1));ix=np.arange(k*k).reshape(k,k);hit=[]
    for f in(0,1):
      for q in range(4):
        W=lambda M:np.rot90(M[:,::-1] if f else M,q)
        Q=W(P);I=W(ix)
        for r in range(n-k+1):
          for c in range(n-k+1):
            if (A[r:r+k,c:c+k]==Q).all(-1).sum()>=k*k-3:
              S_={int(v):t for v,t in zip(I.flat,T[r:r+k,c:c+k].flat)};hit.append((r,c,(f,q),''.join(S_[a*k+b] for _,a,b in tags)))
    cand.append(hit)
  print('  candidates per plate',[len(h) for h in cand]);R=meta['range2'];best=[]
  def go(i,ch,bad):
    if bad>meta['faults']:return
    if i==len(cand):best.append((bad,ch));return
    for h in cand[i]:
      go(i+1,ch+[h],bad+sum((h[0]-ch[a][0])**2+(h[1]-ch[a][1])**2!=d for a,b,d in R if b==i))
  go(0,[],0);print('  placements within fault budget',len(best))
  for b,ch in best:
    s=''.join(h[3] for h in ch);print('  ',b,'bad range',[h[:3] for h in ch],s);s+='='*(-len(s)%8);out=base64.b32decode(s);print('  ',out)
    for a,q,d in R:
      e2=(ch[a][0]-ch[q][0])**2+(ch[a][1]-ch[q][1])**2
      if e2!=d:print('   false range','ABCDEF'[a]+'ABCDEF'[q],d,'true',e2)
  assert len(best)==1;return out.decode()
def arts(h):
  return [(H.unescape(t),H.unescape(p),json.loads(x)) for t,p,x in re.findall(r'<h2>(.*?)</h2><pre>(.*?)</pre><script type="application/json">(.*?)</script>',h,re.S)]
def main():
  seed=stage1(sys.argv[1]);print('seed',seed);prev={'1':seed};s=max(map(int,prev))
  while 1:
    h=e.dec(s,prev[str(s)].encode(),e.CH[s]).decode()
    if s==61: print('FLAG',h);return
    A=arts(h);assert len(A)==h.count('<article>'),('parse',s,len(A))
    un=[a for a in A if a[0] not in S]
    if un:
      print('=== chunk',s,[a[0] for a in A])
      for t,p,x in un: print('##',t);print(p);print(json.dumps(x)[:3000])
      return
    outs=[]
    for t,p,x in A:
      PROMPT[0]=p;r=S[t](x);assert r;outs.append(r if isinstance(r,list) else [r])
    for c in itertools.product(*outs):
      ans='\n'.join(c)
      try: e.dec(s+1,ans.encode(),e.CH[s+1]);break
      except zlib.error: pass
    else: print('WRONG at',s,[a[0] for a in A]);print([c[:1500] for c in outs]);return
    s+=1;prev[str(s)]=ans;json.dump(prev,open('answers.json','w'),indent=1);print('solved',s-1,[a[0] for a in A],len(ans),flush=True)
@reg('Overlapping Export')
def _(o):
  j=J(o);R=j['records'];n=101
  def go(sg):
    a={}
    for s,r,c in R:
      L=len(c);u=c[-r*sg%L:]+c[:-r*sg%L]
      for i,v in enumerate(u):
        if a.setdefault((s+i)%n,v)!=v:return
    return a
  for sg in(1,-1):
    a=go(sg)
    if a:return chk(j,','.join(str(a[i]) for i in j['indices']))
@reg('Fragmented Seating')
def _(o):
  j=J(o);N=j['names'];C=[(N.index(c['a']),N.index(c['b']),c['kind'],c['value']) for c in j['constraints']]
  n=len(N);pos=[None]*n;res=[]
  by=[[c for c in C if max(c[0],c[1])==i] for i in range(n)]
  def ok(a,b,k,v):
    d=abs(a-b)
    return {'distance':d==v,'before':a<b,'parity':d%2==v,'gap':d>=v}[k]
  def go(i,used):
    if i==n:res.append(pos[:]);return
    for p in range(n):
      if used>>p&1:continue
      pos[i]=p
      if all(ok(pos[a],pos[b],k,v) for a,b,k,v in by[i]):go(i+1,used|1<<p)
    pos[i]=None
  go(0,0);assert len(res)==1,len(res)
  return ','.join(N[res[0].index(s)] for s in range(n))
@reg('Sable Grammar: Fractured Dialects')
def _(o):
  j=J(o);N={};V={}
  def put(D,k,v):
    if D.setdefault(k,v)!=v:raise Exception((k,v,D[k]))
  for x in j['examples']:
    g=x['gloss']
    for w in x['utterance'].split():
      if w[:2]=='qu':
        if g[0]!='?':put(N,w[2:],(g[0],g[1]))
      elif w[:2]=='za':
        if g[3]!='?':put(N,w[2:],(g[3],g[4]))
      elif g[2]!='?':put(V,w,(g[2],g[5]))
  r=[]
  for q in j['queries']:
    for w in q.split():
      if w[:2]=='qu':s=N[w[2:]]
      elif w[:2]=='za':b=N[w[2:]]
      else:v=V[w]
    r.append('-'.join((*s,v[0],*b,v[1])))
  return '|'.join(r)
@reg('Drifted Public Clocks')
def _(o):
  j=J(o);C=defaultdict(list);Q={}
  for c,t,y in j['tie_points']:C[c].append((t,y))
  for c,P in C.items():
    best=(0,)
    for (a,ya),(b,yb),(d,yd) in itertools.combinations(sorted(P),3):
      if a==b or b==d:continue
      n=(yd-ya)*(b-a)-(yb-ya)*(d-a);m=(d-a)*(b-a)*(d-b)
      if n%m:continue
      A=n//m
      if A<=0 or (yb-ya)%(b-a):continue
      B=(yb-ya)//(b-a)-A*(a+b);K=ya-A*a*a-B*a
      s=sum(A*t*t+B*t+K==y for t,y in P)
      best=max(best,(s,A,B,K))
    print('  ',c,len(P),best);Q[c]=best[1:]
  r=[]
  for c,y in j['targets']:
    A,B,K=Q[c];s=[t for t in range(100000) if A*t*t+B*t+K==y];assert len(s)==1;r+=s
  return chk(j,','.join(map(str,r)))
import numpy as np
def ransac_int(X,Y,need,iters=200000,bound=None,seed=0):
  """X (n,k) int, Y; find int coef with >=need inliers"""
  rng=np.random.default_rng(seed);n,k=X.shape;B=4000
  for _ in range(iters//B):
    idx=np.argsort(rng.random((B,n)),1)[:,:k];M=X[idx].astype(float);y=Y[idx].astype(float)
    d=np.abs(np.linalg.det(M));g=d>.5
    c=np.linalg.solve(M[g],y[g][...,None])[...,0]
    r=np.rint(c);g2=np.abs(c-r).max(1)<1e-3;r=np.unique(r[g2],axis=0)
    if bound is not None:r=r[np.abs(r).max(1)<=bound] if len(r) else r
    if len(r):
      s=(np.abs(r@X.T-Y)<.5).sum(1);i=s.argmax()
      if s[i]>=need:return r[i].astype(int),int(s[i])
@reg('Interaction Ghost')
def _(o):
  j=J(o);R=j['rows'];F=np.array([r['features'] for r in R]);Y=np.array([r['output'] for r in R]);res=[]
  for a,b in itertools.combinations(range(j['features']),2):
    X=np.column_stack([np.ones(len(R),int),F,F[:,a]*F[:,b]])
    z=ransac_int(X,Y,len(R)-j['corrupt_rows'],80000,j['bound'])
    if z and z[0][-1]:
      bad=[r['id'] for r,p,y in zip(R,X@z[0],Y) if p!=y];res.append(f"{a},{b}|{','.join(map(str,z[0]))}|{','.join(sorted(bad))}");print('  ',res[-1])
  assert len(res)==1;return res[0]
def ppm(b64):
  b=base64.b64decode(b64);m=re.match(rb'P6\s+(\d+)\s+(\d+)\s+(\d+)\s',b);w,h=int(m[1]),int(m[2])
  return np.frombuffer(b[m.end():],np.uint8).reshape(h,w,3).astype(int)
@reg('Calibration Film')
def _(o):
  j=J(o);A=ppm(o[1]['base64'])[:,:,0];P={c['nibble']:c['samples'][1] for c in j['calibration']}
  ks=list(P);d=np.abs(A[...,None]-np.array([P[k] for k in ks]));assert d.min(-1).max()<=1
  N=np.array(ks)[d.argmin(-1)]
  for sg in(1,-1):
    v=np.concatenate([np.roll(r,sg*s) for r,s in zip(N,j['row_left_shifts'])])
    b=bytes((v[::2]*16+v[1::2]).tolist()[:j['size']])
    if hashlib.sha256(b).hexdigest()==j['archive_sha256']:
      print('  ',b[:20],b[256:304])
      s=b
      if not all(32<=c<127 for c in b[256:304]):
        import io,zipfile,gzip,lzma,bz2
        for f in(zlib.decompress,gzip.decompress,lzma.decompress,bz2.decompress):
          try:s=f(b);break
          except Exception:pass
        print('  ',s[256:304])
      return s[256:304].decode()
@reg('Single-Pass Itinerary')
def _(o):
  j=J(o);C=j['costs'];n=len(C);pre=[0]*n
  for a,b in j['precedence']:pre[b]|=1<<a
  from functools import lru_cache
  full=(1<<n)-1;sys.setrecursionlimit(10000)
  @lru_cache(None)
  def f(m,u):
    if m==full:return (0,()) if u==n-1 else (10**9,())
    if u==n-1:return(10**9,())
    b=(10**9,())
    for v in range(n):
      if m>>v&1 or C[u][v] is None or pre[v]&~m:continue
      c,p=f(m|1<<v,v)
      b=min(b,(c+C[u][v],(v,)+p))
    return b
  c,p=f(1,0);return f"{c}|{','.join(map(str,(0,)+p))}"
rc=lambda s:s[::-1].translate(str.maketrans('ACGT','TGCA'))
@reg('Circular Bloom: Repeated Islands')
def _(o):
  B=next(x['json'] for x in o if 'bridge' in str(x['json'].keys()))['bridges'];j=next(x['json'] for x in o if 'reads' in x['json'])
  k=j['k'];L=j['length'];ca=lambda s:min(s,rc(s))
  cnt=Counter(ca(r) for r in j['reads']);M={s:round(c/j['nominal_depth']) for s,c in cnt.items()};M={s:c for s,c in M.items() if c}
  print('  total',sum(M.values()),L,Counter(M.values()))
  a=j['anchor'];M[ca(a)]-=1;res=[];path=list(a);st=[[c for c in 'ACGT']];steps=0
  used=[]
  def okb(s):
    d=s+s
    for b in B:
      D=b['start_distance'];l,r=b['left'],b['right']
      if not any(d[i:i+len(x)]==x and d[(i+D)%L:(i+D)%L+len(y)]==y for x,y in((l,r),(rc(r),rc(l))) for i in range(L)):return False
    return True
  leaves=0
  while st:
    steps+=1
    if len(used)==L-1:
      leaves+=1
      s=''.join(path)
      if s[L:]==s[:k-1]and okb(s[:L]):res.append(s[:L])
      st[-1]=[]
    if st[-1]:
      c=st[-1].pop(0);x=ca(''.join(path[-k+1:])+c)
      if M.get(x,0)>0:M[x]-=1;path.append(c);used.append(x);st.append(list('ACGT'))
    else:
      st.pop()
      if used:M[used.pop()]+=1;path.pop()
    if steps>2e8:raise Exception(('steps',leaves))
  print('  leaves',leaves,'sols',len(set(res)),steps);assert len(set(res))==1;return res[0]
@reg('Factory Interlock')
def _(o):
  j=J(o);Jb=j['jobs'];n=len(Jb);m=j['machines'];tot=sum(map(len,Jb))
  lb=max(max(sum(d for _,d in x) for x in Jb),max(sum(d for x in Jb for q,d in x if q==k) for k in range(m)))
  for T in range(lb,10**6):
    dead=set();seq=[]
    def go(c,jr,mr):
      if len(seq)==tot:return True
      K=(c,jr,mr)
      if K in dead:return False
      rem=[0]*m
      for x in range(n):
        s=0
        for q,d in Jb[x][c[x]:]:rem[q]+=d;s+=d
        if jr[x]+s>T and s:dead.add(K);return False
      if any(rem[q] and mr[q]+rem[q]>T for q in range(m)):dead.add(K);return False
      for x in range(n):
        if c[x]<len(Jb[x]):
          q,d=Jb[x][c[x]];e_=max(jr[x],mr[q])+d;seq.append(x)
          if go(c[:x]+(c[x]+1,)+c[x+1:],jr[:x]+(e_,)+jr[x+1:],mr[:q]+(e_,)+mr[q+1:]):return True
          seq.pop()
      dead.add(K);return False
    if go((0,)*n,(0,)*n,(0,)*m):return f"{T}|{','.join(map(str,seq))}"
def solve_mod(A,b,p):
  n=len(A[0]);M=[list(r)+[y] for r,y in zip(A,b)];r=0
  for c in range(n):
    q=next((i for i in range(r,len(M)) if M[i][c]%p),None)
    if q is None:return None
    M[r],M[q]=M[q],M[r];iv=pow(M[r][c],-1,p);M[r]=[v*iv%p for v in M[r]]
    for i in range(len(M)):
      if i!=r and M[i][c]:
        f=M[i][c];M[i]=[(x-f*y)%p for x,y in zip(M[i],M[r])]
    r+=1
  return [M[i][n] for i in range(n)]
@reg('Congruence Matrix')
def _(o):
  j=J(o);sols=[]
  for t in j['tables']:
    p=t['p'];R=t['rows'];n=len(R[0])-1;f=None
    for c in itertools.combinations(R,n):
      s=solve_mod([r[:n] for r in c],[r[n] for r in c],p)
      if s and sum(sum(a*b for a,b in zip(r,s))%p==r[n] for r in R)>=len(R)-3:f=s;break
    assert f;sols.append((p,f))
  P=math.prod(p for p,_ in sols)
  x=[sum(s[i]*(P//p)*pow(P//p,-1,p) for p,s in sols)%P for i in range(len(sols[0][1]))]
  return chk(j,','.join(map(str,x)))
from scipy.optimize import linprog
import scipy.sparse as sp
def l1fit(X,Y,lo=None,hi=None):
  X=sp.csr_matrix(X);n,k=X.shape;I=sp.identity(n)
  r=linprog(np.r_[np.zeros(k),np.ones(2*n)],A_eq=sp.hstack([X,I,-I]),b_eq=Y,bounds=[(lo,hi)]*k+[(0,None)]*(2*n),method='highs')
  return r.x[:k]
@reg('Network Projection')
def _(o):
  j=J(o);N=j['nodes'];n=len(N);LC=j['label_calibration'];perm=[]
  for i in range(n):
    s=sorted(((sum(x[c]==y[i] for x,y in LC),c) for c in range(n)),reverse=True);assert s[0][0]>s[1][0];perm.append(s[0][1])
  print('  ',Counter(sum(y[i]==x[perm[i]] for i in range(n)) for x,y in LC));assert sorted(perm)==list(range(n))
  X=np.array([t['probe'] for t in j['probe_tests']]);Y=np.array([t['measured'] for t in j['probe_tests']]);A=np.zeros((n,n),int);bad=[]
  for i in range(n):
    a=np.rint(l1fit(X,Y[:,i],0,1)).astype(int);bad.append(int((X@a!=Y[:,i]).sum()));A[perm[i]]=a
  print('  bad',bad,(A==A.T).all(),A.trace());assert (A==A.T).all() and max(bad)<=j['max_corrupt_per_channel']
  return ','.join(f"{N[a]}>{N[b]}" for a in range(n) for b in range(a+1,n) if A[a,b])+'|'+','.join(map(str,perm))
@reg('Signed Road Register')
def _(o):
  j=J(o);C=j['constraints'];N=sorted({x for c in C for x in c[:2]});ix={x:i for i,x in enumerate(N)}
  X=np.zeros((len(C)+1,len(N)));Y=np.zeros(len(C)+1);X[-1,0]=1
  for i,(a,b,w) in enumerate(C):X[i,ix[b]]+=1;X[i,ix[a]]-=1;Y[i]=w
  p=np.rint(l1fit(X,Y));print('  bad',(np.abs(X@p-Y)>.5).sum(),len(N))
  s=[N[i] for i in np.argsort(p)]
  for q in(s,s[::-1]):
    if hashlib.sha256(','.join(q).encode()).hexdigest()==j['answer_sha256']:return ','.join(q)
@reg('Matching Vault')
def _(o):
  L=J(o)['records'];r=J(o,1);R=r['records'];C=r['calibration'];k=len(C[0][0]);T=[]
  for i in range(k):
    b=sorted(((*Counter(y[i]-s*x[c] for x,y in C).most_common(1)[0][::-1],c,s) for c in range(k) for s in(1,-1)),reverse=True)
    assert b[0][0]>b[1][0]+2;T.append(b[0][1:])
  print('  ',T);res=[]
  for l in L:
    v=[s*l['signature'][c]+f for f,c,s in T];m=[q['id'] for q in R if sum(a==b for a,b in zip(v,q['signature']))>=k-1];assert len(m)==1,m;res.append((l['id'],m[0]))
  assert len({b for _,b in res})==len(L)
  return ','.join(a+':'+b for a,b in sorted(res))
@reg('Column Cipher')
def _(o):
  j=J(o);P=j['probes'];k=7;B=[(x[i:i+k],y[i:i+k]) for x,y in P for i in range(0,len(x),k)];pm=[]
  def cons(i,c):
    d={};e_={}
    return all(d.setdefault(x[c],y[i])==y[i] and e_.setdefault(y[i],x[c])==x[c] for x,y in B)
  pm=[[c for c in range(k) if cons(i,c)] for i in range(k)];print('  ',pm);assert all(len(q)==1 for q in pm)
  pm=[q[0] for q in pm];inv={}
  for x,y in B:
    for i in range(k):assert inv.setdefault(y[i],x[pm[i]])==x[pm[i]]
  r=''
  for i in range(0,len(j['target']),k):
    b=j['target'][i:i+k];u=[None]*k
    for a,c in enumerate(b):u[pm[a]]=inv[c]
    r+=''.join(u)
  return chk(j,r[:j['length']])
@reg('Sequence Alignment')
def _(o):
  j=J(o);a,b,S_,D,I=j['first'],j['second'],j['substitution'],j['deletion'],j['insertion'];n,m=len(a),len(b)
  f=[[None]*(m+1) for _ in range(n+1)];f[n][m]=(0,'')
  for i in range(n,-1,-1):
    for k in range(m,-1,-1):
      if i==n and k==m:continue
      c=[]
      if i<n:x=f[i+1][k];c.append((x[0]+D[a[i]],'D'+x[1]))
      if k<m:x=f[i][k+1];c.append((x[0]+I[b[k]],'I'+x[1]))
      if i<n and k<m:x=f[i+1][k+1];c.append((x[0]+S_[a[i]][b[k]],'M'+x[1]))
      f[i][k]=min(c)
  return f"{f[0][0][0]}|{f[0][0][1]}"
@reg('Adjacent Powers')
def _(o):
  j=J(o);iv={c:b for a,b,c in j['probes']};return chk(j,','.join(str(iv[t]) for t in j['target']))
import subprocess,os
def crun(src,inp,name,args=()):
  os.makedirs('bin',exist_ok=True);f=f'bin/{name}';open(f+'.cpp','w').write(src)
  subprocess.check_call(['g++','-O3','-march=native','-o',f,f+'.cpp'])
  return subprocess.run([f,*map(str,args)],input=inp,capture_output=True,text=True,check=True).stdout
@reg('Coupled Placement')
def _(o):
  j=J(o);n=len(j['sites']);fl=lambda M:' '.join(str(-1 if v is None else v) for r in M for v in r)
  for a in range(n):
    for b in range(n):assert j['distance'][a][b]==sum(abs(x-y) for x,y in zip(j['sites'][a],j['sites'][b]))
  out=crun(r'''#include <bits/stdc++.h>
using namespace std;int n;int P[16][16],F[16][16],D[16][16],a[16],ba[16];long best=1e9;int cnt=0;
void go(int i,int used,long c,array<array<int,16>,16> L){
 if(i==n){if(c<best){best=c;cnt=1;memcpy(ba,a,sizeof a);}else if(c==best)cnt++;return;}
 long lb=c;for(int k=i;k<n;k++){int m=1e8;for(int s=0;s<n;s++)if(!(used>>s&1))m=min(m,L[k][s]);lb+=m;}
 if(lb>best)return;
 vector<pair<int,int>>o;for(int s=0;s<n;s++)if(!(used>>s&1)&&L[i][s]<1e8)o.push_back({L[i][s],s});sort(o.begin(),o.end());
 for(auto&q:o){int s=q.second;auto M=L;for(int k=i+1;k<n;k++)for(int t=0;t<n;t++)M[k][t]=min<long>(1e8,(long)M[k][t]+F[i][k]*D[s][t]);a[i]=s;go(i+1,used|1<<s,c+q.first,M);}
}
int main(){cin>>n;array<array<int,16>,16>L;for(int i=0;i<n;i++)for(int j=0;j<n;j++){cin>>P[i][j];L[i][j]=P[i][j]<0?100000000:P[i][j];}
for(int i=0;i<n;i++)for(int j=0;j<n;j++)cin>>F[i][j];for(int i=0;i<n;i++)for(int j=0;j<n;j++)cin>>D[i][j];go(0,0,0,L);
for(int i=0;i<n;i++)printf("%d%c",ba[i],i<n-1?',':'|');printf("%ld %d\n",best,cnt);}''',f"{n} {fl(j['placement'])} {fl(j['interaction'])} {fl(j['distance'])}",'qap')
  a,c=out.split();print('  ',out);assert c=='1';return a
@reg('Projective Alphabet')
def _(o):
  j=J(o);p=j['p'];P=j['probes']
  def ap(M,x):
    a,b,c,d=M
    n,m=(a,c) if x==p else ((a*x+b)%p,(c*x+d)%p)
    return p if m==0 else n*pow(m,-1,p)%p
  Q=[q for q in P if p not in q];best=(0,)
  for tr in itertools.combinations(Q,3):
    # a x + b - c x y - d y =0
    A=[(x,1,-x*y,-y) for x,y in tr]
    s=None
    for fix in range(4):
      r=solve_mod([[v for i,v in enumerate(w) if i!=fix] for w in A],[-w[fix]%p for w in A],p)
      if r:s=r[:fix]+[1]+r[fix:];break
    if not s or (s[0]*s[3]-s[1]*s[2])%p==0:continue
    k=sum(ap(s,x)==y for x,y in P);best=max(best,(k,s))
    if k>=len(P)-9:break
  print('  ',best,len(P));a,b,c,d=best[1];iv=(d,-b%p,-c%p,a)
  t=[ap(iv,y) for y in j['target']]
  try:return chk(j,''.join(map(chr,t)))
  except AssertionError:return chk(j,''.join(chr(ap(best[1],y)) for y in j['target']))
def polyfit_mod(xs,ys,p):
  return solve_mod([[pow(x,k,p) for k in range(len(xs))] for x in xs],ys,p)
@reg('Stripe Morgue')
def _(o):
  c=J(o);p=c['field'];d=c['degree']+1;tl=c['classification_tag_bytes'];vc=c['value_columns'];G=defaultdict(list)
  for s in o[1:]:
    b=base64.b64decode(s['base64']);v=[int.from_bytes(b[tl+1+2*i:tl+3+2*i],'big') for i in range(vc)];assert len(b)==tl+1+2*vc
    G[b[:tl]].append((b[tl],v,s['name'].split('/')[-1].split('.')[0]))
  bad=[];ch={}
  for g,Sh in G.items():
    ok=None
    for rm in itertools.combinations(range(len(Sh)),c['corrupt_per_group']):
      K=[s for i,s in enumerate(Sh) if i not in rm];xs=[s[0] for s in K[:d]]
      f=polyfit_mod(xs,[s[1][0] for s in K[:d]],p)
      if all(sum(a*pow(s[0],k,p) for k,a in enumerate(f))%p==s[1][0] for s in K):
        assert ok is None;ok=(K,[Sh[i][2] for i in rm])
    K,b=ok;bad+=b;xs=[s[0] for s in K[:d]];co=[]
    for q in range(vc):
      f=polyfit_mod(xs,[s[1][q] for s in K[:d]],p);assert all(sum(a*pow(s[0],k,p) for k,a in enumerate(f))%p==s[1][q] for s in K);co.append(f)
    fr=bytes(co[q][r] for r in range(d) for q in range(vc))
    for w in(1,2,4):
      L=fr[w];e_=w+1+L
      if zlib.crc32(fr[:e_]).to_bytes(4,'big')==fr[e_:e_+4]:ch[int.from_bytes(fr[:w],'big')]=fr[w+1:e_].decode();break
    else:raise Exception(fr)
  assert sorted(ch)==list(range(len(G)));print('  ',len(G),Counter(map(len,G.values())))
  return ''.join(ch[i] for i in sorted(ch))+'|'+','.join(sorted(bad))
@reg('Serpentine Film')
def _(o):
  j=J(o);w=j['width'];F={}
  for y,px,m in j['rows']:
    r=[v^m^17 for v in px]
    if y&1:r=r[::-1]
    for x,v in enumerate(r):F[y*w+x]=v
  return chk(j,''.join(j['alphabet'][F[i]] for i in j['indices']))
@reg('Last Logbook: Anonymous Media')
def _(o):
  P={x['name'].split('.')[0]:x['json'] for x in o};H_=P['headers'];fr={}
  for m in('amber','obsidian'):
    c=Counter(k['trusted']-k['raw'] for k in H_['clock_calibration'] if k['medium']==m).most_common(2);print('  ',m,c)
    fr[m]=[(f['raw_time']+c[0][0],f['fragment']) for f in P[m]['fragments']]
  ok=defaultdict(set)
  for h in H_['headers']:
    A,B=[{f for t,f in fr[m] if abs(t-h['time'])<=2} for m in('amber','obsidian')]
    for a in A:
      for b in B:
        if hashlib.sha256(f"{h['id']}|{h['sequence']}|{h['time']}|{a+b}|{h['parent']}".encode()).hexdigest()==h['digest']:ok[h['digest']].add((h['id'],h['sequence'],a+b,h['parent']))
  n=H_['records'];res=[]
  def go(d,s,p):
    if s<0:
      if d==H_['genesis']:res.append(p)
      return
    for i,q,pl,par in ok.get(d,()):
      if q==s:go(par,s-1,[(i,pl)]+p)
  go(H_['terminal'],n-1,[]);print('  valid',len(ok),len(res));assert len(res)==1
  return ','.join(i for i,_ in res[0])+'|'+hashlib.sha256(''.join(p for _,p in res[0]).encode()).hexdigest()
def gf2(rows,n):
  """rows: ints with bit n = rhs; unique solution"""
  piv={}
  for r in rows:
    for b,q in piv.items():
      if r>>b&1:r^=q
    lo=r&((1<<n)-1)
    if not lo:
      if r:raise Exception('inconsistent')
      continue
    b=lo.bit_length()-1
    for k in piv:
      if piv[k]>>b&1:piv[k]^=r
    piv[b]=r
  return piv
@reg('Unwritten Parities')
def _(o):
  j=J(o);n=j['width']**2;R=[(1<<int(k))|(v<<n) for k,v in j['known'].items()]+[sum(1<<c for c in p['cells'])|p['parity']<<n for p in j['parities']]
  P=gf2(R,n);assert len(P)==n;s=''.join(str(P[i]>>n&1) for i in range(n));assert zlib.crc32(s.encode())==j['checksum'];return s
import random
from ortools.sat.python import cp_model
def cps(m,obj=None,t=600):
  s=cp_model.CpSolver();s.parameters.num_workers=4;s.parameters.max_time_in_seconds=t;r=s.Solve(m);assert r in(cp_model.OPTIMAL,cp_model.FEASIBLE) or r==cp_model.INFEASIBLE,r
  return s if r!=cp_model.INFEASIBLE else None
@reg('Threefold Budget')
def _(o):
  j=J(o);I=sorted(j['items'],key=lambda x:x['id']);m=cp_model.CpModel();x=[m.NewBoolVar('') for _ in I]
  for k,b in enumerate(j['budgets']):m.Add(sum(i['costs'][k]*v for i,v in zip(I,x))<=b)
  ob=sum(i['value']*v for i,v in zip(I,x));m.Maximize(ob);s=cps(m);best=round(s.ObjectiveValue());m.ClearObjective();m.Add(ob==best);r=[]
  for i,v in zip(I,x):
    m.Maximize(v);s=cps(m);q=s.Value(v);m.Add(v==q)
    if q:r.append(i['id'])
  return f"{best}|{','.join(r)}"
@reg('Split Codeword')
def _(o):
  j=J(o);p=j['p'];O=j['observations'];d=9;rnd=random.Random(1);ne=5
  while 1:
    c=rnd.sample(O,d);f=polyfit_mod([x for x,_ in c],[(y-pow(x,d,p))%p for x,y in c],p)
    if not f:continue
    ev=lambda x:(pow(x,d,p)+sum(a*pow(x,k,p) for k,a in enumerate(f)))%p
    if sum(ev(x)==y for x,y in O)>=len(O)-ne:break
  r=[x for x in range(p) if ev(x)==0];assert len(r)==d;return chk(j,','.join(map(str,r)))
from rapidfuzz.distance import Levenshtein as Lv
@reg('Subset Transcript')
def _(o):
  j=J(o);W=j['weights'];n=len(W);h=n//2;k=int(re.search(r'exactly (\d+) set',PROMPT[0]).group(1))
  def en(ix):
    s=np.zeros(1,np.int64);c=s.copy();q=s.copy()
    for i in ix:s=np.r_[s,s+W[i]];c=np.r_[c,c+(i+1)**3];q=np.r_[q,q+1]
    return s,c,q
  a=en(range(h));b=en(range(h,n));D=defaultdict(list)
  for i,t in enumerate(zip(*map(np.ndarray.tolist,a))):D[t].append(i)
  r=[(i,z) for z,(s,c,q) in enumerate(zip(*map(np.ndarray.tolist,b))) for i in D.get((j['sum']-s,j['check']-c,k-q),())]
  assert len(r)==1;m=r[0][0]|r[0][1]<<h;return chk(j,','.join(str(i) for i in range(n) if m>>i&1))
@reg('Scarred Inscription')
def _(o):
  j=J(o);al=j['alphabet'];L=j['original_length'];out={}
  def nb(s):
    r={s}
    for i in range(len(s)+1):
      for c in al:
        r.add(s[:i]+c+s[i:])
        if i<len(s):r.add(s[:i]+c+s[i+1:])
      if i<len(s):r.add(s[:i]+s[i+1:])
    return r
  for rec in j['records']:
    C=rec['copies'];cost=lambda s:sum(Lv.distance(s,c) for c in C)
    good=lambda s:len(s)==L and zlib.crc32(s.encode())==rec['crc32'] and max(Lv.distance(s,c) for c in C)<=2
    fr={x:cost(x) for x in C};seen=set();f=None
    for it in range(200):
      s=min((x for x in fr if x not in seen),key=lambda x:fr[x]);seen.add(s)
      g=[x for x in nb(s) if good(x)]
      if g:assert len(g)==1;f=g[0];break
      for x in nb(s):
        if x not in fr and abs(len(x)-L)<=1:fr[x]=cost(x)
    assert f,rec['index'];out[rec['index']]=f
  return ''.join(out[i] for i in sorted(out))
def bus(LC,n):
  pm=[]
  for i in range(n):
    s=sorted(((sum(l['canonical'][c]==l['exported'][i] for l in LC),c) for c in range(n)),reverse=True);assert s[0][0]>s[1][0]+1;pm.append(s[0][1])
  assert sorted(pm)==list(range(n));return pm
@reg('Prism Matrix')
def _(o):
  c=next(x['json'] for x in o if 'samples' in x['json']);q=next(x['json'] for x in o if 'blocks' in x['json']);p=c['modulus'];n=len(q['initial_feedback'])
  pm=bus(c['channel_labels'],n)
  def un(v):
    u=[0]*n
    for i,x in enumerate(v):u[pm[i]]=x
    return u
  Sm=[(s['id'],s['stimulus']+[1],un(s['exported'])) for s in c['samples']];rnd=random.Random(0)
  while 1:
    t=rnd.sample(Sm,n+1);M=[solve_mod([s[1] for s in t],[s[2][i] for s in t],p) for i in range(n)]
    if M[0] is None:continue
    bad=[s[0] for s in Sm if [sum(a*b for a,b in zip(r,s[1]))%p for r in M]!=s[2]]
    if len(bad)<=c['sample_faults']:break
  prev=q['initial_feedback'];t=''
  for b in q['blocks']:
    y=un(b);x=solve_mod([r[:n] for r in M],[(v-r[n])%p for v,r in zip(y,M)],p);t+=''.join(q['alphabet'][(a-f)%p] for a,f in zip(x,prev));prev=y
  print('  ',t,len(bad));assert zlib.crc32(t.encode())==q['crc32'];return t+'|'+','.join(sorted(bad))
@reg('Sealed Cargo')
def _(o):
  j=J(o);W=j['weights'];n=len(W);C=j['capacity'];bad=[0]*n
  for a,b in j['incompatibilities']:bad[a]|=1<<b;bad[b]|=1<<a
  from functools import lru_cache
  def subs(m):
    f=(m&-m).bit_length()-1;out=[]
    def go(l,lm,w,bd):
      out.append((l,lm))
      for i in range(l[-1]+1,n):
        if m>>i&1 and w+W[i]<=C and not bd>>i&1:go(l+(i,),lm|1<<i,w+W[i],bd|bad[i])
    go((f,),1<<f,W[f],bad[f]);return out
  @lru_cache(None)
  def f(m):return 0 if not m else 1+min(f(m&~s) for _,s in subs(m))
  k=f((1<<n)-1);m=(1<<n)-1;r=[]
  while m:
    l,s=min((l,s) for l,s in subs(m) if 1+f(m&~s)==f(m));r.append(l);m&=~s
  return f"{k}|"+';'.join(','.join(map(str,l)) for l in r)
@reg('Circular Multiplication')
def _(o):
  j=J(o);p=j['p'];C=Counter()
  for x,y in j['probes']:
    n=len(x);k=solve_mod([[x[(i-t)%n] for t in range(n)] for i in range(n)],y,p)
    if k:C[tuple(k)]+=1
  print('  ',C.most_common(2)[0][1],len(j['probes']),len(C));K=C.most_common(1)[0][0];n=len(K);b=[]
  for y in j['target']:b+=solve_mod([[K[(i-t)%n] for t in range(n)] for i in range(n)],y,p)
  return chk(j,bytes(b).rstrip(b'\0').decode())
@reg('Archive of Echoes: Broken Directory')
def _(o):
  c=J(o);V=[]
  for f in o[1:]:
    b=base64.b64decode(f['base64'])
    for R in 'AB':
      if R=='A':t,q,l,cr=b[0],b[1],int.from_bytes(b[2:4],'little'),int.from_bytes(b[4:8],'little')
      else:cr,q,t,l=int.from_bytes(b[:4],'big'),b[4],b[5],int.from_bytes(b[6:8],'big')
      if l!=len(b)-8 or l%2:continue
      w=bytes(x^((t^(q*29))&255) for x in b[8:]);d=[];ok=1
      for i in range(0,l,2):
        n,v=(w[i],w[i+1]) if R=='A' else (w[i+1],w[i])
        if n==0:ok=0;break
        d+=[v]*n
      if not ok:continue
      p=0;r=bytearray()
      for x in d:p^=x;r.append(p)
      if zlib.crc32(r)==cr:V.append((t,q,cr,bytes(r)))
  n=c['blocks'];print('  valid',len(V),len(o)-1);V=list(set(V));res=set();cnt=[0]
  D=defaultdict(list)
  for v in V:D[(v[2]&255,v[1])].append(v)
  def go(v,i,tail):
    if i==0:
      cnt[0]+=1
      if v[0]==0:
        s=b''.join(tail)
        if hashlib.sha256(s).hexdigest()==c['archive_sha256']:res.add(s)
      return
    for u in D[(v[0],(i-1)%8)]:go(u,i-1,[u[3]]+tail)
  for v in V:
    if v[2]==c['terminal_crc32'] and v[1]==(n-1)%8:go(v,n-1,[v[3]])
  print('  chains',cnt,len(res));assert len(res)==1;return res.pop().decode()
@reg('Copper Ledger: Split Settlement')
def _(o):
  P={x['name'].split('.')[0]:x['json'] for x in o};B=P['balances'];C=P['clearing'];M=P['merchant']
  def dd(l):
    d={}
    for x in l:assert d.setdefault(x['id'],x)==x
    return d
  cr=dd(C['credits']);ev=dd(M['events']);rf=dd(M['refunds']);off={}
  for t in {c['terminal'] for c in C['clock_calibration']}:
    q=Counter(c['raw']-c['trusted'] for c in C['clock_calibration'] if c['terminal']==t).most_common(2);assert q[0][1]==5;off[t]=q[0][0]
  cv=lambda r,a:(2*C['rates'][r][0]*a+C['rates'][r][1])//(2*C['rates'][r][1])
  G=defaultdict(lambda:([],[]))
  for e_ in ev.values():G[e_['terminal'],e_['auth'],e_['rate'],cv(e_['rate'],e_['minor'])][0].append((e_['time'],e_['id']))
  for c in cr.values():G[c['terminal'],c['auth'],c['rate'],c['settled_minor']][1].append((c['raw_time']-off[c['terminal']],c['id']))
  bal=Counter(B['opening']);dst={};tie=0
  for k,(p,c) in G.items():
    p.sort();c.sort();assert len(p)==len(c),k
    for (tp,i),(tc,q) in zip(p,c):assert tc-tp in(0,1),(k,p,c);dst[i]=cr[q]['destination']
    tie+=len({t for t,_ in p})!=len(p)
  print('  ',len(ev),len(cr),len(rf),'ties',tie)
  for i,e_ in ev.items():bal[e_['source']]-=e_['minor'];bal[dst[i]]+=cv(e_['rate'],e_['minor'])
  for r in rf.values():e_=ev[r['payment']];bal[e_['source']]+=r['minor'];bal[dst[e_['id']]]-=cv(e_['rate'],r['minor'])
  d=[(a,v-bal[a]) for a,v in sorted(B['reported_close'].items()) if v!=bal[a]];print('  ',len(d));assert len(d)==11
  return ','.join(f'{a}:{v}' for a,v in d)
@reg('Trajectory Forge')
def _(o):
  j=J(o);x0,y0=j['anchored_position'];F=[(f['tick'],{tuple(p) for p in f['points']}) for f in j['frames']];vr=range(j['velocity_bounds'][0],j['velocity_bounds'][1]+1);ar=range(j['acceleration_bounds'][0],j['acceleration_bounds'][1]+1);r=[]
  for vx in vr:
    for ax in ar:
      if not all(any(p[0]==x0+vx*t+ax*t*(t-1)//2 for p in s) for t,s in F):continue
      for vy in vr:
        for ay in ar:
          q=[(x0+vx*t+ax*t*(t-1)//2,y0+vy*t+ay*t*(t-1)//2) for t,_ in F]
          if all(a in s for a,(t,s) in zip(q,F)):r.append(f"{x0},{y0},{vx},{vy},{ax},{ay}|"+';'.join(f'{a},{b}' for a,b in q))
  assert len(r)==1,len(r);return r[0]
@reg('Numbered Shares')
def _(o):
  j=J(o);p=j['p'];fA={(x*x+17*x+9)%p:x for x in range(1,101)};fB={(x**3+3*x)%p:x for x in range(1,101)};P=[]
  for a,b,y in j['shares']:
    assert fA.get(a)==fB.get(b)!=None,(a,b);P.append((fA[a],y))
  rnd=random.Random(1)
  while 1:
    c=rnd.sample(P,12);f=polyfit_mod([x for x,_ in c],[y for _,y in c],p)
    if f and sum(sum(a*pow(x,k,p) for k,a in enumerate(f))%p==y for x,y in P)>=len(P)-9:return chk(j,','.join(map(str,f)))
def rigid(P,scales,need):
  """P: list of (global, local); g = s*signedperm*l + off"""
  r=[]
  for s in scales:
    T=[]
    for i in range(3):
      b=max((*Counter(g[i]-s*q*l[c] for g,l in P).most_common(1)[0][::-1],c,q) for c in range(3) for q in(1,-1));T.append(b)
    if sorted(t[2] for t in T)!=[0,1,2]:continue
    f=lambda l,T=T,s=s:tuple(s*q*l[c]+off for _,off,c,q in T)
    n=sum(f(l)==tuple(g) for g,l in P)
    if n>=need:r.append((n,s,f))
  assert len(r)<=1,r;return r[0] if r else None
@reg('Relative Datum')
def _(o):
  R=next(x['json'] for x in o if 'stations' in x['json']);C=next(x['json'] for x in o if 'ties' in x['json'])
  F={C['global_frame']:lambda l:tuple(l)};pr=defaultdict(list)
  for t in C['ties']:pr[t['a'],t['b']].append(t)
  while len(F)<len(C['frames']):
    for (a,b),T in pr.items():
      for u,v,x,y in((a,b,'a_local','b_local'),(b,a,'b_local','a_local')):
        if u in F and v not in F:z=rigid([(F[u](t[x]),t[y]) for t in T],C['scales'],C['genuine_per_pair']);F[v]=z[2];print('  ',u,v,z[:2])
  bt=[t['id'] for t in C['ties'] if F[t['a']](t['a_local'])!=F[t['b']](t['b_local'])];print('  bad ties',len(bt),'pairs',len(pr))
  St=[(s['id'],F[s['frame']](s['local']),s['squared_range']) for s in R['stations']];c=Counter()
  for q in itertools.combinations(St,4):
    A=np.array([[2*(q[k][1][i]-q[0][1][i]) for i in range(3)] for k in(1,2,3)],float);d=np.linalg.det(A)
    if abs(d)<.5:continue
    n=[sum(v*v for v in s[1])-s[2] for s in q];z=np.linalg.solve(A,[n[k]-n[0] for k in(1,2,3)]);w=np.rint(z)
    if np.abs(z-w).max()<1e-5:c[tuple(int(v) for v in w)]+=1
  dist=lambda z,s:sum((a-b)**2 for a,b in zip(z,s[1]))==s[2]
  r=[(sum(dist(z,s) for s in St),z) for z,_ in c.most_common(20)];r.sort(reverse=True);print('  ',r[:3]);k,z=r[0]
  assert k==R['genuine_ranges'] and r[1][0]<k
  return ','.join(map(str,z))+'|'+','.join(sorted(bt))+'|'+','.join(sorted(s[0] for s in St if not dist(z,s)))
def crt(rs):
  x,m=0,1
  for r,p in rs:x+=m*((r-x)*pow(m,-1,p)%p);m*=p
  return x,m
def crt_enum(cands,lim,j):
  """cands list of (p,[residues])"""
  assert math.prod(len(c) for _,c in cands)<5e6,[len(c) for _,c in cands]
  g=[x for t in itertools.product(*[c for _,c in cands]) for x,m in [crt(list(zip(t,[p for p,_ in cands])))] if x<lim]
  print('  ',[len(c) for _,c in cands],len(g))
  for x in g:
    if hashlib.sha256(str(x).encode()).hexdigest()==j['answer_sha256']:return str(x)
@reg('Residue Mirror')
def _(o):
  j=J(o);return crt_enum([(p,[v for v in range(p) if (v*v-S_*v+Q)%p==0 and (a*v*v+b*v)%p==q and (v**3+3*v+5)%p==c]) for p,S_,Q,a,b,q,c in j['rows']],1<<105,j)
@reg('Erased Stripes')
def _(o):
  c=J(o);k=c['data_lanes'];n=c['block_bytes'];D=defaultdict(dict)
  for x in o[1:]:
    b=base64.b64decode(x['base64'])
    if len(b)==n+7 and zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'big'):D[int.from_bytes(b[:2],'big')][b[2]]=b[3:-4]
    else:print('  badshard',len(b))
  r=b''
  for s in range(c['stripes']):
    L=D[s];m=[i for i in range(k+1) if i not in L];assert len(m)<=1
    if m:L[m[0]]=bytes(np.bitwise_xor.reduce([np.frombuffer(v,np.uint8) for v in L.values()]).tolist())
    r+=b''.join(L[i] for i in range(k))
  r=r[:c['size']];assert hashlib.sha256(r).hexdigest()==c['archive_sha256'];print('  ',r[256:304]);return r[256:304].decode()
@reg('Projection Calc')
def _(o):
  j=J(o);w,h,mx=j['width'],j['height'],j['max_cell'];m=cp_model.CpModel();x=[m.NewIntVar(0,mx,'') for _ in range(w*h)];B=[]
  for r in range(h):m.Add(sum(x[r*w:r*w+w])==j['row_totals'][r])
  for c in range(w):m.Add(sum(x[c::w])==j['column_totals'][c])
  for q in j['measurements']:
    b=m.NewBoolVar('');B.append(b);m.Add(sum(a*v for a,v in zip(q['mask'],x) if a)==q['reading']).OnlyEnforceIf(b.Not())
  m.Add(sum(B)<=j['faults']);s=cps(m);g=[s.Value(v) for v in x]
  bad=[q['id'] for q in j['measurements'] if sum(a*v for a,v in zip(q['mask'],g))!=q['reading']];print('  ',len(bad));assert len(bad)==j['faults']
  return ''.join(map(str,g))+'|'+','.join(sorted(bad))
@reg('Weighted Syntax')
def _(o):
  j=J(o);T=j['terminals'];n=len(T);out=[]
  for md in(0,1):
    f={}
    for i in range(n):
      for A in j['symbols']:f[i,i+1,A]=(j['leaf_costs'][A][T[i]],f"{A}({i if md else T[i]})")
    for L in range(2,n+1):
      for i in range(n-L+1):
        for P,l,r,c in j['rules']:
          for k in range(i+1,i+L):
            a=f.get((i,k,l));b=f.get((k,i+L,r))
            if a and b:
              t=c+a[0]+b[0];q=f.get((i,i+L,P))
              if q is None or t<=q[0]:
                z=(t,f"{P}({a[1]},{b[1]})")
                if q is None or z<q:f[i,i+L,P]=z
    out.append('%d|%s'%f[0,n,j['root']])
  return out
def at256(r,c):
  r=r[:c['size']]
  if hashlib.sha256(r).hexdigest()==c['archive_sha256']:print('  ',r[256:304]);return r[256:304].decode()
def parts(o):
  c=next(x['json'] for x in o if x['name'].endswith('card.json'));return c,[(x['name'],base64.b64decode(x['base64'])) for x in o if 'base64' in x]
@reg('Differential Stream')
def _(o):
  c,F=parts(o);D=defaultdict(set)
  for _,b in F:
    s,pc,l,cr=int.from_bytes(b[:2],'big'),int.from_bytes(b[2:6],'big'),int.from_bytes(b[6:8],'big'),int.from_bytes(b[8:12],'big');d=b[12:]
    if len(d)!=l:continue
    k=(pc^(s*41))&255;p=0;r=bytearray()
    for x in d:p^=x^k;r.append(p)
    if zlib.crc32(r)==cr:D[s,pc].add((cr,bytes(r)))
  def go(s,pc,t):
    if pc==c['terminal_crc']:
      z=at256(t,c)
      if z:return z
    for cr,r in D.get((s,pc),()):
      z=go(s+1,cr,t+r)
      if z:return z
  return go(0,0,b'') or go(1,0,b'')
@reg('Transposed Bitplanes')
def _(o):
  c,F=parts(o);n=c['planes'];B=[]
  for i in range(n):
    b=next(b for a,b in F if a.endswith(f'/{i}.rle'));q=[]
    for k in range(0,len(b),5):q+=[b[k]]*int.from_bytes(b[k+1:k+5],'little')
    B.append(q)
  M=[]
  for i in range(n):
    s=sorted(((sum((a>>k&1)^m==(b>>i&1) for a,b in c['samples']),k,m) for k in range(n) for m in(0,1)),reverse=True);assert s[0][0]>s[1][0]+3;M.append(s[0][1:])
  print('  ',M,[len(q) for q in B])
  for rv in(0,1):
    r=bytearray(len(B[0]))
    for i,(k,m) in enumerate(M):
      for t,v in enumerate(B[n-1-i if rv else i]):r[t]|=(v^m)<<k
    z=at256(bytes(r),c)
    if z:return z
def rigidn(P,scales,need,dim):
  r=[]
  for s in scales:
    T=[max((*Counter(g[i]-s*q*l[c] for g,l in P).most_common(1)[0][::-1],c,q) for c in range(dim) for q in(1,-1)) for i in range(dim)]
    if sorted(t[2] for t in T)!=list(range(dim)):continue
    f=lambda l,T=T,s=s:tuple(s*q*l[c]+off for _,off,c,q in T)
    n=sum(f(l)==tuple(g) for g,l in P)
    if n>=need:r.append((n,s,f))
  assert len(r)==1,r;return r[0]
def beacon(St,dim):
  """St: (id,pos,d2) -> ranked list (count,pos)"""
  P=np.array([s[1] for s in St],float);D=np.array([s[2] for s in St],float);N=(P**2).sum(1)-D
  I=np.array(list(itertools.combinations(range(len(St)),dim+1)));A=2*(P[I[:,1:]]-P[I[:,:1]]);b=N[I[:,1:]]-N[I[:,:1]]
  d=np.abs(np.linalg.det(A))>.5;z=np.linalg.solve(A[d],b[d][...,None])[...,0];w=np.rint(z);z=w[np.abs(z-w).max(1)<1e-4]
  u,c=np.unique(z,axis=0,return_counts=True);r=[]
  for i in np.argsort(-c)[:300]:
    q=tuple(int(v) for v in u[i]);r.append((sum(sum((a-b)**2 for a,b in zip(q,s[1]))==s[2] for s in St),q))
  return sorted(r,reverse=True)
@reg('Meridian Ash: Broken Datum')
def _(o):
  C=J(o);R=J(o,1);F={}
  for f in sorted({t['frame'] for t in C['ties']}):
    z=rigidn([(t['global'],t['local']) for t in C['ties'] if t['frame']==f],C['scales'],C['valid_per_frame'],2);F[f]=z[2];print('  ',f,z[:2])
  bt=[t['id'] for t in C['ties'] if F[t['frame']](t['local'])!=tuple(t['global'])]
  St=[(s['id'],F[s['frame']](s['local']),s['square_range']) for s in R['stations']]
  r=[x for x in beacon(St,2) if max(map(abs,x[1]))<=R['limit']];print('  ',r[:3],len(bt))
  k,z=next(x for x in r if x[0]==R['valid_ranges'])
  return ','.join(map(str,z))+'|'+','.join(sorted(bt))+'|'+','.join(sorted(s[0] for s in St if sum((a-b)**2 for a,b in zip(z,s[1]))!=s[2]))
@reg('Latent Channel')
def _(o):
  j=J(o);n=len(j['states']);T,E_,O=j['transition_cost'],j['emission_cost'],j['observations'];f=[0 if s==j['terminal'] else 10**9 for s in range(n)];nx=[]
  for t in range(len(O)-1,-1,-1):
    g=[f[s]+E_[s][O[t]] for s in range(n)];q=[min((T[a][s]+g[s],s) for s in range(n)) for a in range(n)];f=[x[0] for x in q];nx.append([x[1] for x in q])
  s=j['start'];c=f[s];p=''
  for x in nx[::-1]:s=x[s];p+=j['states'][s]
  return f"{c}|{p}"
from fractions import Fraction as Fr
def solve_q(A,b):
  n=len(A[0]);M=[[Fr(v) for v in r]+[Fr(y)] for r,y in zip(A,b)]
  for c in range(n):
    q=next((i for i in range(c,len(M)) if M[i][c]),None)
    if q is None:return None
    M[c],M[q]=M[q],M[c];d=M[c][c];M[c]=[v/d for v in M[c]]
    for i in range(len(M)):
      if i!=c and M[i][c]:f=M[i][c];M[i]=[x-f*y for x,y in zip(M[i],M[c])]
  return [M[i][n] for i in range(n)]
@reg('Mutual Preference')
def _(o):
  j=J(o);L,R,C=j['left_preferences'],j['right_preferences'],j['costs'];n=len(L);rk=lambda P:[[r.index(k) for k in range(n)] for r in P];l=rk(L);r=rk(R);best=None;cnt=0
  for p in itertools.permutations(range(n)):
    q=[0]*n
    for i,x in enumerate(p):q[x]=i
    if all(l[i][y]>=l[i][p[i]] or r[y][i]>r[y][q[y]] for i in range(n) for y in range(n) if y!=p[i]):
      cnt+=1;z=(sum(C[i][x] for i,x in enumerate(p)),p);best=z if best is None else min(best,z)
  print('  stable',cnt);return f"{best[0]}|{','.join(map(str,best[1]))}"
@reg('Perspective Survey')
def _(o):
  j=J(o);C=[(x,y,Fr(u),Fr(v)) for x,y,u,v in j['control']];w=101;rnd=random.Random(0)
  def ap(h,x,y):
    d=h[6]*x+h[7]*y+w
    return ((h[0]*x+h[1]*y+h[2])/d,(h[3]*x+h[4]*y+h[5])/d) if d else None
  while 1:
    A=[];b=[]
    for x,y,u,v in rnd.sample(C,4):A+=[[x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]];b+=[u*w,v*w]
    h=solve_q(A,b)
    if h and sum(ap(h,x,y)==(u,v) for x,y,u,v in C)>=len(C)-5:break
  t=tuple(map(Fr,j['photograph']));r=[(x,y) for x in range(1,12) for y in range(1,12) if ap(h,x,y)==t];print('  ',h,r);return chk(j,'%d,%d'%r[0])
@reg('Phase Mesh')
def _(o):
  j=J(o);p=j['modulus'];N=j['nodes'];nb=defaultdict(list)
  for r in j['readings']:nb[r['b']].append((r['a'],r['delta']));nb[r['a']].append((r['b'],-r['delta']))
  a,v=j['anchor'];ph={a:v}
  for b,d in nb[a]:ph[b]=(v-d)%p
  while 1:
    q={a:v}
    for x in N:
      if x!=a:q[x]=Counter((ph[y]+d)%p for y,d in nb[x] if y in ph).most_common(1)[0][0]
    if q==ph:break
    ph=q
  bad=sorted(r['id'] for r in j['readings'] if (ph[r['b']]-ph[r['a']]-r['delta'])%p);print('  ',len(bad));assert len(bad)==j['faults']
  return ','.join(str(ph[x]) for x in N)+'|'+','.join(bad)
@reg('Root Register')
def _(o):
  j=J(o);p=j['p'];x=np.arange(p,dtype=np.int64)
  for c in(j['coefficients'],j['coefficients'][::-1]):
    if c[0]!=1:continue
    v=np.zeros(p,np.int64)
    for a in c:v=(v*x+a)%p
    r=np.nonzero(v==0)[0].tolist();print('  ',r);return chk(j,','.join(map(str,r)))
@reg('Twofold Inventory')
def _(o):
  j=J(o);I=j['items'];n=len(I);h=n//2
  def en(q):
    a=np.zeros((1,2),np.int64)
    for x in q:a=np.r_[a,a+np.array([x['mass'],x['flux']])]
    return a
  A=en(I[:h]);B=np.array([j['total_mass'],j['total_flux']])-en(I[h:]);ix=np.nonzero(np.isin(A[:,0],B[:,0]))[0];iy=np.nonzero(np.isin(B[:,0],A[:,0]))[0];r=[]
  for a in ix:
    for b in iy:
      if (A[a]==B[b]).all():
        S_=[x for i,x in enumerate(I) if (int(a)|int(b)<<h)>>i&1];cc=Counter(x['class'] for x in S_)
        if [cc[k] for k in range(len(j['class_counts']))]==j['class_counts']:r.append(','.join(sorted(x['id'] for x in S_)))
  assert len(r)==1,len(r);return r[0]
@reg('Cipher Cages')
def _(o):
  j=J(o);n=j['size'];m=cp_model.CpModel();x=[m.NewIntVar(1,n,'') for _ in range(n*n)]
  for i in range(n):m.AddAllDifferent(x[i*n:i*n+n]);m.AddAllDifferent(x[i::n])
  for c in j['cages']:m.Add(sum(x[i] for i in c['cells'])==c['sum'])
  for i,v in j['givens']:m.Add(x[i]==v)
  s=cps(m);return ''.join(str(s.Value(v)) for v in x)
@reg('Cold Constellation: Twin Plates')
def _(o):
  St=J(o)['stars'];P=J(o,1);Z={s[0]:complex(s[1],s[2]) for s in St};F=[complex(*f) for f in P['fiducials']];D=np.array([complex(*d) for d in P['detected_stars']]);C=P['possible_fiducial_ids'];lo,hi=P['scale_bounds'];tol=P['matching_tolerance']
  ids=[s[0] for s in St];al=np.array([Z[i] for i in ids]);cz=np.array([Z[i] for i in C]);n=len(F)
  u,v=max(itertools.combinations(range(n),2),key=lambda q:abs(F[q[0]]-F[q[1]]));res=[]
  def fit(z,w):
    A=np.c_[z,np.ones(len(z))];return np.linalg.lstsq(A,w,rcond=None)[0]
  for ref in(0,1):
    c=cz.conj() if ref else cz;A_=al.conj() if ref else al
    for i in range(len(C)):
      for k in range(len(C)):
        if i==k:continue
        a=(F[v]-F[u])/(c[k]-c[i])
        if not lo*.98<=abs(a)<=hi*1.02:continue
        b=F[u]-a*c[i];pr=a*c+b;d=np.abs(pr[:,None]-np.array(F));m=d.argmin(0)
        if d.min(0).max()>15 or len(set(m))<n:continue
        a,b=fit(c[m],np.array(F))
        if np.abs(a*c[m]+b-F).max()>tol:continue
        for _ in range(6):
          q=np.abs((a*A_+b)[:,None]-D);s=np.nonzero(q.min(1)<=tol)[0]
          z=np.r_[A_[s],c[m]];w=np.r_[D[q[s].argmin(1)],F];a,b=fit(z,w)
        q=np.abs((a*A_+b)[:,None]-D);s=[x for x in np.nonzero(q.min(1)<=tol)[0] if ids[x] not in {C[y] for y in m}];res.append((len(s),ref,round(abs(a),4),float(max(q[s].min(1),default=0)),','.join(sorted(ids[x] for x in s))+'|'+','.join(sorted(C[y] for y in m))))
  res=sorted(set(res),reverse=True);print('  ',[r[:4] for r in res[:5]]);assert res[0][0]==P['genuine_stars'];return [r[4] for r in res if r[0]==P['genuine_stars']]
@reg('Anonymous Scans')
def _(o):
  j=J(o);G=np.array(j['global']);out=[]
  for s in sorted(j['scans'],key=lambda s:s['id']):
    L=np.array(s['points']);r=[]
    for p in itertools.permutations(range(3)):
      for q in itertools.product((1,-1),repeat=3):
        d=(G[:,None]-L[:,p]*np.array(q)).reshape(-1,3);u,c=np.unique(d,axis=0,return_counts=True);i=c.argmax();r.append((int(c[i]),p,q,tuple(u[i].tolist())))
    r.sort(reverse=True);assert r[0][0]==j['matching_points'] and r[1][0]<r[0][0],r[:2];out.append(s['id']+':'+','.join(map(str,r[0][1]+r[0][2]+r[0][3])))
  return ';'.join(out)
@reg('Lane Permutation')
def _(o):
  c,F=parts(o);w=c['width'];S_=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in c['calibration']];L=[next(b for a,b in F if a.endswith(f'/{i}.bin')) for i in range(w)];r=bytearray(w*len(L[0]))
  for i in range(w):
    k,m,p=max((*Counter(a[p]^b[i] for a,b in S_).most_common(1)[0][::-1],p) for p in range(w));assert k>=len(S_)-c['faults']
    for t,v in enumerate(L[i]):r[t*w+p]=v^m
  return at256(bytes(r),c)
@reg('Mixed Radix')
def _(o):
  j=J(o);B=j['bases'];n=len(B)
  def dg(x):
    r=[]
    for b in B:r.append(x%b);x//=b
    return r
  P=[(dg(x),d) for x,d in j['probes']];x=0;pm=[]
  for i in range(n):
    s=sorted(((sum(a[c]==b[i] for a,b in P),c) for c in range(n)),reverse=True);assert s[0][0]>s[1][0]+3,s;pm.append(s[0][1])
  assert sorted(pm)==list(range(n));d=[0]*n
  for i,v in enumerate(j['target']):d[pm[i]]=v
  for b,v in zip(B[::-1],d[::-1]):x=x*b+v
  return chk(j,str(x))
@reg('Reordered Alphabet')
def _(o):
  c=J(o);R=next(x['json'] for x in o if isinstance(x.get('json'),list));V=defaultdict(Counter)
  for x in c['examples']:
    for a,b in zip(base64.b32encode(bytes.fromhex(x['raw'])).decode().rstrip('='),x['encoded']):V[b][a]+=1
  M={b:v.most_common(1)[0][0] for b,v in V.items()};print('  ',len(M),len(set(M.values())),max(len(v) for v in V.values()))
  G={r['order']:r['content'] for r in R if zlib.crc32(r['content'].encode())==r['crc32']};assert sorted(G)==list(range(len(G)))
  s=''.join(M[ch] for i in sorted(G) for ch in G[i]);return at256(base64.b32decode(s+'='*(-len(s)%8)),c)
@reg('Reservoir Relay')
def _(o):
  j=J(o);n=j['nodes'];E_=j['edges'];m=cp_model.CpModel();x=[m.NewIntVar(0,e_[3],'') for e_ in E_]
  for v in range(n):m.Add(sum(f for f,e_ in zip(x,E_) if e_[1]==v)-sum(f for f,e_ in zip(x,E_) if e_[2]==v)==(j['demand'] if v==0 else -j['demand'] if v==n-1 else 0))
  m.Minimize(sum(f*e_[4] for f,e_ in zip(x,E_)));s=cps(m);assert s.BestObjectiveBound()==s.ObjectiveValue()
  r=sorted((e_[0],s.Value(f)) for f,e_ in zip(x,E_) if s.Value(f));return f"{round(s.ObjectiveValue())}|"+','.join(f'{a}:{b}' for a,b in r)
def ransac_all(X,Y,need,iters,bound,seed=0):
  rng=np.random.default_rng(seed);n,k=X.shape;B=5000;out={}
  for _ in range(iters//B):
    idx=np.argpartition(rng.random((B,n)),k,1)[:,:k];M=X[idx].astype(float);y=Y[idx].astype(float)
    g=np.abs(np.linalg.det(M))>.5;c=np.linalg.solve(M[g],y[g][...,None])[...,0];r=np.rint(c);r=np.unique(r[(np.abs(c-r).max(1)<1e-3)&(np.abs(r).max(1)<=bound)],axis=0)
    if len(r):
      s=(np.abs(r@X.T-Y)<.5).sum(1)
      for i in np.nonzero(s>=need)[0]:out[tuple(int(v) for v in r[i])]=int(s[i])
  return out
@reg('Ghost Instrument: Coupled Sensors')
def _(o):
  c,A,B=J(o),J(o,1),J(o,2);n=len(c['feature_pairs'][0]['canonical']);pm=[]
  for i in range(n):
    s=sorted(((sum(p['canonical'][k]==p['sensor_b'][i] for p in c['feature_pairs']),k) for k in range(n)),reverse=True);assert s[0][0]>=len(c['feature_pairs'])-c['feature_pair_faults']>s[1][0];pm.append(s[0][1])
  assert sorted(pm)==list(range(n));Q=c['quantum'];rd=lambda g,b,x:(g*x+b)//Q*Q
  GB=[(g,b) for g in c['gain_options'] for b in range(c['bias_bounds'][0],c['bias_bounds'][1]+1) if sum(rd(g,b,x['level'])==x['reading'] for x in c['gain_calibration'])>=len(c['gain_calibration'])-c['gain_faults']];print('  ',pm,GB)
  X=np.array([[1]+r['features'] for r in A['rows']]);Y=np.array([r['reading'] for r in A['rows']]);ng=len(Y)-A['bad_count'];ms=ransac_all(X,Y,min(ng,18),400000,27);print('  ',ms);res=[]
  for m,k in ms.items():
    ba=[r['id'] for r,p,y in zip(A['rows'],X@np.array(m),Y) if p!=y]
    if len(ba)!=A['bad_count']:continue
    for g,b in GB:
      bb=[]
      for r in B['rows']:
        f=[0]*n
        for i,v in enumerate(r['features']):f[pm[i]]=v
        if rd(g,b,m[0]+sum(a*x for a,x in zip(m[1:],f)))!=r['reading']:bb.append(r['id'])
      print('  ',g,b,len(bb))
      if len(bb)==B['bad_count']:res.append(','.join(map(str,m))+'|'+','.join(map(str,pm))+f'|{g},{b}|'+','.join(sorted(ba+bb)))
  assert res;return res
@reg('Affine Transport')
def _(o):
  c,F=parts(o);d=F[0][1];k,m,b=max((*Counter((y-m*x)%256 for x,y in c['calibration']).most_common(1)[0][::-1],m) for m in range(1,256,2));b,m=m,b
  assert k==len(c['calibration'])-c['faults'];iv=pow(m,-1,256);p=c['initial_feedback'];r=bytearray()
  for y in d:r.append((iv*(y-b)%256)^p);p=y
  return at256(bytes(r),c)
@reg('Hidden Dendrite')
def _(o):
  j=J(o);D=defaultdict(list)
  for a,b,h in j['replicates']:D[min(a,b),max(a,b)].append(h)
  H_={}
  for k,v in D.items():h,c=Counter(v).most_common(1)[0];assert c>=5,(k,v);H_[k]=h
  cl={x:(x,) for x in j['leaves']};out=[]
  for h in sorted(set(H_.values())):
    S_={cl[x] for (a,b),v in H_.items() if v==h for x in(a,b)};assert len(S_)==2,h
    A,B=S_
    assert all(H_[min(a,b),max(a,b)]==h for a in A for b in B)
    m=tuple(sorted(A+B));out.append(f"{h}:{','.join(m)}")
    for x in m:cl[x]=m
  assert len(out)==len(j['leaves'])-1;return ';'.join(out)
@reg('Balanced Severance')
def _(o):
  j=J(o);n=j['vertices'];m=cp_model.CpModel();x=[m.NewBoolVar('') for _ in range(n)];m.Add(x[0]==1);m.Add(sum(x)==j['left_size']);C=[]
  for q in j['quotas']:m.Add(sum(x[v] for v in q['vertices'])==q['left_count'])
  for a,b,w in j['edges']:c=m.NewBoolVar('');m.Add(c>=x[a]-x[b]);m.Add(c>=x[b]-x[a]);C.append(c*w)
  ob=sum(C);m.Minimize(ob);s=cps(m);best=round(s.ObjectiveValue());m.ClearObjective();m.Add(ob<=best);L=[]
  for v in range(n):
    m.Maximize(x[v]);s=cps(m);q=s.Value(x[v]);m.Add(x[v]==q)
    if q:L.append(v)
  return f"{best}|{','.join(map(str,L))}"
import heapq
def curfew(j,gate,ordered=True):
  """gate(edge)->(period,phase,span)"""
  N=j['nodes'];adj=defaultdict(list);R=defaultdict(list);cols=sorted({e_[7] for e_ in j['edges']});ci={c:i for i,c in enumerate(cols)};full=(1<<len(cols))-1
  for e_ in j['edges']:adj[e_[1]].append((e_,gate(e_)));R[e_[2]].append(e_)
  end=N[-1];c1,c2=j['checkpoints']
  def back(k,tgt):
    d={tgt:0};h=[(0,tgt)]
    while h:
      x,u=heapq.heappop(h)
      if x>d[u]:continue
      for e_ in R[u]:
        y=x+e_[k]
        if y<d.get(e_[1],1e9):d[e_[1]]=y;heapq.heappush(h,(y,e_[1]))
    return d
  lb={}
  for k in(4,5,6):
    e0=back(k,end);t2=back(k,c2);t1=back(k,c1);inf=10**9
    lb[k,3]=e0;lb[k,1]={u:t2.get(u,inf)+e0.get(c2,inf) for u in N};lb[k,2]={u:t1.get(u,inf)+e0.get(c1,inf) for u in N}
    lb[k,0]={u:t1.get(u,inf)+min(t2.get(c1,inf)+e0.get(c2,inf),inf if ordered else 0) if ordered else min(t1.get(u,inf)+t2.get(c1,inf)+e0.get(c2,inf),t2.get(u,inf)+t1.get(c2,inf)+e0.get(c1,inf)) for u in N}
  h=[(0,0,(N[0],),'',N[0],0,0,None,0,0)];seen=defaultdict(list);cnt=0
  while h:
    c,t,p,v,u,en,ri,lc,cm,cp=heapq.heappop(h);cnt+=1
    if u==end and cp==3 and cm==full and v:print('  pops',cnt);return '>'.join(p)+f'|{v}|{c}|{t}'
    K=(u,lc,cm,cp,bool(v))
    if any(a[1]<=t and a[2]<=en and a[3]<=ri and (a[0]<c or a[4]<=p) for a in seen[K]):continue
    seen[K].append((c,t,en,ri,p))
    for e_,(P,ph,sp) in adj[u]:
      w=t
      while (w-ph)%P>=sp:w+=1
      nt=w+e_[4];ne=en+e_[5];nr=ri+e_[6];d=e_[2];nc=cp
      if d==c1:nc|=1
      if d==c2 and(not ordered or nc&1):nc|=2
      if nt+lb[4,nc].get(d,1e9)>j['deadline'] or ne+lb[5,nc].get(d,1e9)>j['energy'] or nr+lb[6,nc].get(d,1e9)>j['risk']:continue
      fee=j['change_fee'] if lc is not None and lc!=e_[7] else 0;cm2=cm|1<<ci[e_[7]]
      heapq.heappush(h,(c+fee+e_[3],nt,p+(d,),v,d,ne,nr,e_[7],cm2,nc))
      if cp&1 and not v and e_[7]==j['permit_color']:heapq.heappush(h,(c+fee+max(0,e_[3]-j['permit_discount']),nt,p+(d,),e_[0],d,ne,nr,e_[7],cm2,nc))
@reg('Violet Transit: Curfew Network')
def _(o):return curfew(J(o),lambda e_:e_[8:11])
@reg('Blackout Timetable')
def _(o):
  g=J(o);j=J(o,1);G={}
  for x in g['gates']:
    c=[(p,a,s) for p in range(g['period_range'][0],g['period_range'][1]+1) for a in range(p) for s in range(1,p) if sum(((t-a)%p<s)!=bool(b) for t,b in x['observations'])==x['faults']];assert len(c)==1,(x['gate'],c);G[x['gate']]=c[0]
  h=';'.join(f"{k}:{','.join(map(str,v))}" for k,v in sorted(G.items()))+'|'
  r=[curfew(j,lambda e_:G[e_[8]],q) for q in(True,False)];print('  ',r);return [h+x for x in dict.fromkeys(r) if x]
@reg('Red Dispatch: Shared Rig')
def _(o):
  j=J(o);Jb=j['jobs'];n=len(Jb);O=[]
  for c,cr in enumerate(j['crews']):
    for a in range(n):
      for b in range(n):
        if a==b or j['fees'][c][a] is None or j['fees'][c][b] is None or j['transfer_time'][a][b] is None:continue
        s=max(Jb[a]['earliest'],cr['ready']+j['initial_travel'][c][a]);f=s+Jb[a]['duration']
        if f>Jb[a]['latest_finish']:continue
        s2=max(Jb[b]['earliest'],f+j['transfer_time'][a][b]);f2=s2+Jb[b]['duration']
        if f2>Jb[b]['latest_finish']:continue
        T=set(range(s,f)) if Jb[a]['equipment'] else set()
        if Jb[b]['equipment']:T|=set(range(s2,f2))
        O.append((c,a,b,j['fees'][c][a]+j['fees'][c][b]+j['transfer_fee'][a][b]+j['initial_travel'][c][a]*j['travel_charge'],T))
  m=cp_model.CpModel();x=[m.NewBoolVar('') for _ in O]
  for c in range(len(j['crews'])):m.AddExactlyOne([v for v,q in zip(x,O) if q[0]==c])
  for a in range(n):m.AddExactlyOne([v for v,q in zip(x,O) if a in q[1:3]])
  for t in set().union(*(q[4] for q in O)):m.AddAtMostOne([v for v,q in zip(x,O) if t in q[4]])
  ob=sum(v*q[3] for v,q in zip(x,O));m.Minimize(ob);s=cps(m);best=round(s.ObjectiveValue());m.ClearObjective();m.Add(ob==best);r=[]
  for c,cr in enumerate(j['crews']):
    m.Minimize(sum(v*(q[1]*n+q[2]) for v,q in zip(x,O) if q[0]==c));s=cps(m);z=round(s.ObjectiveValue())
    for v,q in zip(x,O):
      if q[0]==c:m.Add(v==(q[1]*n+q[2]==z))
    r.append(f"{cr['id']}:{Jb[z//n]['id']}>{Jb[z%n]['id']}")
  return '|'.join(r)+f'|{best}'
def affine_mod(P,p,badrow,rnd):
  """rowwise robust fit y_i = r.x + c"""
  n=len(P[0][0]);M=[]
  for i in range(len(P[0][1])):
    while 1:
      t=rnd.sample(P,n+1);f=solve_mod([x+[1] for x,_ in t],[y[i] for _,y in t],p)
      if f and sum((sum(a*b for a,b in zip(f,x))+f[n]-y[i])%p!=0 for x,y in P)<=badrow:break
    M.append(f)
  return M
@reg('Composite Register')
def _(o):
  j=J(o);p=j['p'];P=j['probes'];M=affine_mod(P,p,5,random.Random(0));n=len(M);r=[]
  for y in j['target']:r+=solve_mod([m[:n] for m in M],[(v-m[n])%p for v,m in zip(y,M)],p)
  print('  ',r);return chk(j,bytes(r).rstrip(b'\0').decode())
@reg('Ivory Mosaic: Missing Runs')
def _(o):
  j=J(o);n=j['size'];m=cp_model.CpModel();x=[[m.NewBoolVar('') for _ in range(n)] for _ in range(n)]
  def line(c,L):
    k=len(c['runs']);m.Add(sum(L)==c['total']);prev=None;ex=[0]*n
    for r in c['runs']:
      s=m.NewIntVar(0,n-1,'');l=r if r else m.NewIntVar(1,n,'');e_=m.NewIntVar(1,n,'');m.Add(e_==s+l)
      if prev is not None:m.Add(s>=prev+1)
      prev=e_
      for i in range(n):
        a=m.NewBoolVar('');m.Add(s<=i).OnlyEnforceIf(a);m.Add(s>i).OnlyEnforceIf(a.Not());b=m.NewBoolVar('');m.Add(e_<=i).OnlyEnforceIf(b);m.Add(e_>i).OnlyEnforceIf(b.Not());ex[i]=ex[i]+a-b
    for i in range(n):m.Add(L[i]==ex[i])
  for i in range(n):line(j['rows'][i],x[i]);line(j['columns'][i],[x[r][i] for r in range(n)])
  h=n//2
  for q,(a,b) in zip(j['quadrants'],((0,0),(0,h),(h,0),(h,h))):m.Add(sum(x[a+r][b+c] for r in range(h) for c in range(h))==q)
  m.Add(sum(x[i][i] for i in range(n))==j['diagonals'][0]);m.Add(sum(x[i][n-1-i] for i in range(n))==j['diagonals'][1])
  s=cps(m);return ''.join(str(s.Value(v)) for r in x for v in r)
@reg('Causal Order')
def _(o):
  j=J(o);E_=j['events'];n=len(E_);m=cp_model.CpModel();x={v:m.NewIntVar(0,n-1,v) for v in E_};m.AddAllDifferent(list(x.values()))
  for a,b in j['precedence']:m.Add(x[a]<x[b])
  for g in j['groups']:m.Add(sum(x[v] for v in g['members'])==g['slot_sum']);m.Add(sum((i+1)*x[v] for i,v in enumerate(sorted(g['members'])))==g['weighted'])
  R=[]
  class C(cp_model.CpSolverSolutionCallback):
    k=0
    def on_solution_callback(self):
      self.k+=1;q=','.join(sorted(E_,key=lambda v:self.Value(x[v])))
      if zlib.crc32(q.encode())==j['order_crc32']:R.append(q);self.StopSearch()
  s=cp_model.CpSolver();s.parameters.enumerate_all_solutions=True;s.parameters.num_workers=1;c=C();s.Solve(m,c);print('  sols',c.k);return R[0]
@reg('Unglossed Register')
def _(o):
  j=next(x['json'] for x in o if 'examples' in x['json']);L=next(x['json'] for x in o if 'encoded' in x['json']);a,b=j['minimum_lexeme_length'],j['maximum_lexeme_length'];cand={}
  X=[(x['gloss'],x['encoded']) for x in j['examples']]
  while 1:
    ch=False
    for g,w in X:
      pos=[set() for _ in g]
      def go(i,p,t):
        if i==len(g):
          if p==len(w):
            for q,v in zip(pos,t):q.add(v)
          return
        for l in range(a,b+1):
          v=w[p:p+l]
          if len(v)==l and(g[i] not in cand or v in cand[g[i]]) and all(t[k]==v for k in range(i) if g[k]==g[i]) and not any(g[k]!=g[i] and (t[k].startswith(v) or v.startswith(t[k])) for k in range(i)):go(i+1,p+l,t+[v])
      go(0,0,[])
      for c in set(g):
        n=set.intersection(*[q for k,q in zip(g,pos) if k==c]);n&=cand.get(c,n)
        if n!=cand.get(c):cand[c]=n;ch=True
    for c in cand:
      if len(cand[c])==1:
        v=next(iter(cand[c]))
        for d in cand:
          if d!=c:
            n={u for u in cand[d] if not(u.startswith(v) or v.startswith(u))}
            if n!=cand[d]:cand[d]=n;ch=True
    if not ch:break
  print('  ',Counter(len(v) for v in cand.values()),len(cand),len(j['symbols']));res=[]
  amb=[c for c in cand if len(cand[c])>1]
  for t in itertools.product(*[sorted(cand[c]) for c in amb]):
    D={c:next(iter(v)) for c,v in cand.items()};D.update(zip(amb,t));I={v:k for k,v in D.items()};s=L['encoded'];r='';p=0
    while p<len(s):
      q=next((s[p:p+l] for l in range(a,b+1) if s[p:p+l] in I),None)
      if q is None:break
      r+=I[q];p+=len(q)
    if len(r)==L['symbol_count'] and zlib.crc32(r.encode())==L['crc32']:res.append(r+'|'+','.join(D[c] for c in j['symbols']))
  return res
@reg('Fracture Plane')
def _(o):
  j=J(o);n=j['vertices'];W=j['diagonal_cost'];f={(i,i+1):(0,()) for i in range(n-1)}
  for L in range(2,n):
    for i in range(n-L):
      k=i+L;w=(0,()) if (i,k)==(0,n-1) else (W[i][k],((i,k),));c=min(f[i,q][0]+f[q,k][0] for q in range(i+1,k))
      s=min(tuple(sorted(f[i,q][1]+f[q,k][1]+w[1])) for q in range(i+1,k) if f[i,q][0]+f[q,k][0]==c);f[i,k]=(c+w[0],s)
  c,s=f[0,n-1];assert len(s)==n-3;return f"{c}|"+','.join(f'{a}-{b}' for a,b in s)

if __name__=='__main__':main()
