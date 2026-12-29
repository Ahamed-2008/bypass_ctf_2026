# Firefly Archive - BYPASS CTF
# pip install python-flint
# usage: python3 firefly_archive.py [folder with jet_spec.py and instance.json]
import sys,json,math,itertools,hashlib,hmac
DIR=sys.argv[1] if len(sys.argv)>1 else '.'
sys.path.insert(0,DIR)
from jet_spec import *
from flint import nmod_mat,nmod_poly
D=json.load(open(DIR+'/instance.json'))
def ksqrt(n): # sqrt of n in F_p, inside K (p=3 mod 4)
    r=pow(n,(P+1)//4,P)
    return K(r) if r*r%P==n%P else K(0,pow(-n%P,(P+1)//4,P))
def jets(co):
    m={(a,b):c*pow(math.comb(25,a)*math.comb(25-a,b),-1,P)%P for a,b,c in co}
    mon=[(a,d-a) for d in range(13) for a in range(d+1)]
    H=nmod_mat(len(mon),len(mon),[m[a+c,b+d] for a,b in mon for c,d in mon],P)
    R,r=H.rref(); print('rank',r)
    piv=[next(j for j in range(len(mon)) if int(R[i,j])) for i in range(r)]
    B=[mon[j] for j in piv]
    G=lambda s,t:nmod_mat(r,r,[m[a+c+s,b+d+t] for a,b in B for c,d in B],P)
    Hi=G(0,0).inv(); X=Hi*G(1,0)
    one=Hi*nmod_mat(r,1,[m[a,b] for a,b in B],P); yv=Hi*nmod_mat(r,1,[m[a,b+1] for a,b in B],P)
    cols=[one]
    for _ in range(r): cols.append(X*cols[-1])
    V=nmod_mat(r,r,[int(cols[j][i,0]) for i in range(r) for j in range(r)],P)
    Vi=V.inv(); h=[int((Vi*yv)[i,0]) for i in range(r)]
    c=Vi*cols[r]; chi=nmod_poly([-int(c[i,0])%P for i in range(r)]+[1],P)
    roots=[]
    fac=chi.factor()[1]; print('factors',[(f.degree(),e) for f,e in fac])
    for f,e in fac:
        assert e==3
        c=[int(z) for z in f.coeffs()]
        if len(c)==2: roots.append(K(-c[0]))
        else:
            s=ksqrt((c[1]**2-4*c[0])%P); roots+=[(s-c[1])/2,(-s-c[1])/2]
    def ev(p,x):
        v=K(0)
        for q in reversed(p): v=v*x+q
        return v
    h1=[i*q for i,q in enumerate(h)][1:]; h2=[math.comb(i,2)*q for i,q in enumerate(h)][2:]
    return [(x,ev(h,x),ev(h1,x),ev(h2,x)) for x in roots]
A=jets(D['vellum']); Bj=jets(D['glass'])
def null(M):
    M=[list(r) for r in M]; n=len(M[0]); piv=[]; r=0
    for c in range(n):
        k=next((i for i in range(r,len(M)) if M[i][c]),None)
        if k is None: continue
        M[r],M[k]=M[k],M[r]; q=M[r][c].inverse(); M[r]=[z*q for z in M[r]]
        for i in range(len(M)):
            if i!=r and M[i][c]:
                f=M[i][c]; M[i]=[u-f*v for u,v in zip(M[i],M[r])]
        piv.append(c); r+=1
    out=[]
    for c in range(n):
        if c in piv: continue
        v=[K(0)]*n; v[c]=K(1)
        for i,q in enumerate(piv): v[q]=-M[i][c]
        out.append(v)
    return out
def curves(J,k,row,through):
    n=len(J); R=[row(j[0],j[1]) for j in J]; found={}
    for s in itertools.combinations(range(n),k):
        if any(set(s)<=f for f in found): continue
        N=null([R[i] for i in s])
        if len(N)!=1: continue
        on=frozenset(i for i in range(n) if not sum((a*b for a,b in zip(N[0],R[i])),K(0)))
        if len(on)>=through: found[on]=N[0]
    return found
LA=curves(A,2,lambda x,y:(x,y,K(1)),6); print('lines',len(LA),[len(s) for s in LA])
qr=lambda x,y:(x*x,x*y,y*y,x,y,K(1))
CB=curves(Bj,5,qr,6); print('conics',len(CB),[len(s) for s in CB])
# net of conics
la=list(LA); cb=list(CB)
ann=null(list(CB.values())); print('conic span codim',len(ann))
net=null(ann); print('net dim',len(net))
def sp(a,b): return (a[0]*b[0],a[0]*b[1]+a[1]*b[0],a[0]*b[2]+a[1]*b[1]+a[2]*b[0])
def push(j):
    x,y,s,c=j;u=(x,K(1),K(0));v=(y,s,c);t=(sp(u,u),sp(u,v),sp(v,v),u,v,(K(1),K(0),K(0)))
    return [tuple(sum((a*q[d] for a,q in zip(n,t)),K(0)) for d in range(3)) for n in net]
PB=[push(j) for j in Bj]
def pt(sets,a,b):
    s=sets[a]&sets[b]; assert len(s)==1; return next(iter(s))
def div(n,d):
    a=n[0]/d[0]; b=(n[1]-a*d[1])/d[0]; return a,b,(n[2]-a*d[2]-b*d[1])/d[0]
pairs=list(itertools.combinations(range(7),2))
for tried,perm in enumerate(itertools.permutations(range(7)),1):
    # line i <-> conic perm[i]
    rows=[]
    for a,b in ((0,1),(2,3),(4,5),(0,6),(1,3)):
        x,y=A[pt(la,a,b)][:2]; q=[t[0] for t in PB[pt(cb,perm[a],perm[b])]]; z=[K(0)]*3
        rows+=[q+z+[-x*w for w in q],z+q+[-y*w for w in q]]
    N=null(rows)
    if len(N)!=1: continue
    M=[N[0][:3],N[0][3:6],N[0][6:]]
    rec=[];ok=0
    for a,b in pairs:
        j=A[pt(la,a,b)]; S=PB[pt(cb,perm[a],perm[b])]
        u,v,w=[tuple(sum((m*S[i][d] for i,m in enumerate(r)),K(0)) for d in range(3)) for r in M]
        if not w[0]: break
        X=div(u,w);Y=div(v,w)
        if (X[0],Y[0])!=j[:2]: break
        s=Y[1]/X[1]; ok+= s==j[2]
        rec.append((j[0],j[1],(Y[2]-s*X[2])/(X[1]*X[1])-j[3]))
    if len(rec)<21: continue
    print('match',perm,'pairing no.',tried,'slopes ok',ok,'curvatures changed',sum(bool(q[2]) for q in rec))
    key=key_for(rec); ct=bytes.fromhex(D['seal']['ciphertext'])
    if hmac.digest(key,b'jet-switch/v1/mac/'+ct,'sha256').hex()==D['seal']['mac']:
        print('MAC OK'); print(bytes(a^b for a,b in zip(ct,hashlib.shake_256(b'jet-switch/v1/pad/'+key).digest(len(ct)))).decode())
        break
