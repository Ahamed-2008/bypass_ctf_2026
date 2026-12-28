import json,itertools,random,zlib,sys;sys.path.insert(0,'.')
from modlib import solve
P=65539;d=json.load(open('a.json'))
def aff(T):
    b=(0,)
    for (x,y),(u,v) in itertools.combinations(T,2):
        if x!=u:
            g=(y-v)*pow(x-u,-1,P)%P;h=(y-g*x)%P;b=max(b,(sum((g*s+h-t)%P==0 for s,t in T),g,h))
    return b
def ev(c,x):
    r=0
    for a in reversed(c):r=(r*x+a)%P
    return r
def bw(pts,k):
    n=len(pts)
    for e in range((n-k)//2,-1,-1):
        s=solve([[pow(x,i,P) for i in range(k+e)]+[-y*pow(x,i,P) for i in range(e)]+[y*pow(x,e,P)] for x,y in pts],P)
        if s:
            N=s[:k+e];E=s[k+e:]+[1];q=[0]*k;N=N[:]
            for i in range(k-1,-1,-1):
                q[i]=N[i+e]
                for j in range(e+1):N[i+j]=(N[i+j]-q[i]*E[j])%P
            if not any(N):return e,q
    return None
out=[]
for s in d['streams']:
    C=s['calibration'];t=aff([(c[0],c[1]) for c in C]);y=aff([(c[2],c[3]) for c in C]);print('cal',t,y)
    inv=lambda v,a:(v-a[2])*pow(a[1],-1,P)%P
    pts=[(inv(a,t),inv(b,y),inv(c,y)) for a,b,c in s['samples']]
    S=bw([(x,u) for x,u,_ in pts],10);Q=bw([(x,v) for x,_,v in pts],19);print('S',S and S[0],'Q',Q and Q[0])
    if not S or not Q:
        out.append((pts,S,Q));continue
    S,Q=S[1],Q[1]
    print(sum(ev(S,x)==u for x,u,_ in pts),sum(ev(Q,x)==v for x,_,v in pts))
    # disc = S^2-4Q = (f-g)^2; sqrt poly
    D=[0]*19
    for i in range(10):
        for j in range(10):D[i+j]=(D[i+j]+S[i]*S[j])%P
    D=[(a-4*b)%P for a,b in zip(D,Q)]
    r=[z for z in range(P) if z*z%P==D[18]];h=[0]*10;h[9]=r[0];iv=pow(2*h[9],-1,P)
    for i in range(8,-1,-1):
        h[i]=(D[9+i]-sum(h[a]*h[9+i-a] for a in range(i+1,9) if 0<=9+i-a<=9 and i<9+i-a))*iv%P
    ok=all(sum(h[a]*h[m-a] for a in range(10) if 0<=m-a<10)%P==D[m] for m in range(19));print('sq',ok)
    i2=pow(2,-1,P);f=[(a+b)*i2%P for a,b in zip(S,h)];g=[(a-b)*i2%P for a,b in zip(S,h)];out.append((f,g));print(f,g)
if all(len(o)==2 for o in out):
    for o1 in itertools.permutations(out):
      for fl in itertools.product((0,1),repeat=2):
        c=[z for o,k in zip(o1,fl) for z in (o if not k else o[::-1])]
        for w in (sum(c,[]),[z for t in zip(*c) for z in t],sum((x[::-1] for x in c),[])):
            if max(w)>65535:continue
            b=b''.join(z.to_bytes(2,'big') for z in w);L=int.from_bytes(b[:2],'big')
            if L<76 and zlib.crc32(b[2:2+L])==int.from_bytes(b[2+L:6+L],'big'):print('DISPATCH',b)