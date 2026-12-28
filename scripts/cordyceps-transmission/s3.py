import json,hashlib,base64,random
par=lambda x:bin(x).count('1')&1
o=json.load(open('r3.json'))['cryptograms']
d=o[0]['observations'][0]['json'];W=20;tr=d['traces'];random.seed(1)
def gs(rows): # rows (mask, rhs) 21 vars
    pv={}
    for m,b in rows:
        for p,(pm,pb) in pv.items():
            if m>>p&1:m^=pm;b^=pb
        if m:
            q=m.bit_length()-1
            for p in pv:
                if pv[p][0]>>q&1:pv[p]=(pv[p][0]^m,pv[p][1]^b)
            pv[q]=(m,b)
        elif b:return None
        if len(pv)==21:return sum(v[1]<<p for p,v in pv.items())
R=[]
for k in range(W):
    rows=[(x|1<<20,y>>k&1) for x,y in tr]
    while 1:
        s=gs(random.sample(rows,40)[:40]) if 0 else gs(random.sample(rows,26))
        if s is None:continue
        e=sum(par(m&s)!=b for m,b in rows)
        if e<=9:break
    R.append(s)
# invert
out=[]
def solve(y):
    pv={}
    for k in range(W):
        m=R[k]&0xfffff;b=(y>>k&1)^(R[k]>>20)
        for p,(pm,pb) in pv.items():
            if m>>p&1:m^=pm;b^=pb
        assert m
        q=m.bit_length()-1
        for p in pv:
            if pv[p][0]>>q&1:pv[p]=(pv[p][0]^m,pv[p][1]^b)
        pv[q]=(m,b)
    return sum(v[1]<<p for p,v in pv.items())
A=','.join('%05x'%solve(y) for y in d['capture']);print(A)
c=base64.b64decode(o[1]['observations'][0]['base64']);j=o[1]['observations'][1]['json']
a,b=max(((a,b) for a in range(1,256,2) for b in range(256)),key=lambda t:sum((t[0]*x+t[1])%256==y for x,y in j['calibration']))
print(sum((a*x+b)%256==y for x,y in j['calibration']),len(j['calibration']))
iv=pow(a,-1,256);f=j['initial_feedback'];p=[]
for y in c:p.append((iv*(y-b)%256)^f);f=y
p=bytes(p);print(hashlib.sha256(p).hexdigest()==j['archive_sha256'],p[256:304])
open('a3.txt','w').write(A+'\n'+p[256:304].decode())
