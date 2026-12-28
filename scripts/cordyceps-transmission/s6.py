import json,hashlib,zlib,base64,struct
from collections import Counter,defaultdict
o=json.load(open('r6.json'))['cryptograms']
q=o[0]['observations'];card=q[0]['json'];cal=q[1]['json']
T=[None]*95
for w in cal['witnesses']:T[w['index']]=Counter(w['observations']).most_common(1)[0][0]
assert sorted(T)==cal['possible_characters']
B={}
for f in q[2:]:
    b=base64.b64decode(f['base64']);crc,n,tag=struct.unpack('>IHB',b[:7]);r=b[7:]
    if len(r)%2 or n>500:continue
    t=T[:];out=[];bad=0
    for c,i in zip(r[::2],r[1::2]):
        if c==0 or i>94:bad=1;break
        for _ in range(c):
            ch=t.pop(i);t.insert(0,ch);out.append(ch)
        if len(out)>n:break
    if bad or len(out)!=n:continue
    order=sorted(range(n),key=lambda i:out[i])
    for p in range(n):
        x=p;res=[]
        for _ in range(n):x=order[x];res.append(out[x])
        res=bytes(res)
        if zlib.crc32(res)==crc:B.setdefault(int(res[:2]),{})[(res,tag,crc)]=1
print({k:len(v) for k,v in B.items()})
prev=0;P=[]
for i in range(card['parts']):
    c=[k for k in B[i] if k[1]==prev];assert c,(i,prev,B[i]);P.append(c[0][0]);prev=c[0][2]&255;assert len(c)==1
print(zlib.crc32(P[-1])==card['terminal_crc32'],hashlib.sha256(b''.join(P)).hexdigest()==card['archive_sha256'])
A=b''.join(p[3:] for p in P).decode();print(A[:80],len(A))
q=o[1]['observations'];card=q[0]['json'];N=card['blocks'];C=set()
for f in q[1:]:
    b=base64.b64decode(f['base64'])
    for rev in 'AB':
        if rev=='A':tag,ordn,ln,crc=struct.unpack('<BBHI',b[:8])
        else:crc,ordn,tag,ln=struct.unpack('>IBBH',b[:8])
        w=(tag^(ordn*29))&255;y=bytes(v^w for v in b[8:])
        if len(y)%2:continue
        d=bytearray()
        for i in range(0,len(y),2):
            c,v=(y[i],y[i+1]) if rev=='A' else (y[i+1],y[i])
            if c==0:break
            d+=bytes([v])*c
        else:
            p=0;r=bytearray()
            for v in d:p^=v;r.append(p)
            if zlib.crc32(r)==crc:C.add((ordn,tag,crc,bytes(r),ln==len(y) or ln==len(r)))
print(len(q)-1,len(C),Counter(c[4] for c in C))
C=[c for c in C]
idx=defaultdict(list)
for c in C:idx[(c[0],c[2]&255)].append(c)
# backwards from the terminal
import sys
cnt=0;found=None
def back(pos,cur,chain):
    global cnt,found
    if found:return
    if pos==0:
        if cur[1]==0:
            cnt+=1;m=b''.join(c[3] for c in chain)
            if hashlib.sha256(m).hexdigest()==card['archive_sha256']:found=m
        return
    for c in idx[((pos-1)%8,cur[1])]:back(pos-1,c,[c]+chain)
for t in C:
    if t[2]==card['terminal_crc32'] and t[0]==(N-1)%8:back(N-1,t,[t])
print(cnt,found)
open('a6.txt','wb').write(A.encode()+b'\n'+found)
