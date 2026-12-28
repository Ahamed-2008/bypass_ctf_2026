import json,glob,zlib,hashlib,collections,struct
d=json.load(open('rec09_0/directory-card.json'));B=collections.defaultdict(set)
for f in glob.glob('rec09_0/*.bin'):
    b=open(f,'rb').read()
    for rev in 'AB':
        if rev=='A':pt,od,L,c=struct.unpack('<BBHI',b[:8])
        else:c,od,pt,L=struct.unpack('>IBBH',b[:8])
        z=b[8:]
        if L!=len(z) or L%2:continue
        z=bytes(v^((pt^(od*29))&255) for v in z);o=bytearray();ok=1
        for i in range(0,L,2):
            n,v=(z[i],z[i+1]) if rev=='A' else (z[i+1],z[i])
            if not n:ok=0;break
            o+=bytes([v])*n
        if not ok:continue
        p=0
        for i in range(len(o)):p^=o[i];o[i]=p
        if zlib.crc32(o)==c:B[c].add((od,pt,bytes(o)))
print(len(B));al=[(c,)+x for c,s in B.items() for x in s]
# layered DP forward by position then DFS
n=d['blocks'];lay=[[x for x in al if x[1]==0 and x[2]==0]]
for i in range(1,n):
    pr={x[0]&255 for x in lay[-1]};lay.append([x for x in al if x[1]==i%8 and x[2] in pr])
print([len(l) for l in lay]);R=[];cnt=0
def go(i,ch):
    global cnt
    if R:return
    if i<0:
        cnt+=1
        s=b''.join(x[3] for x in ch[::-1])
        if hashlib.sha256(s).hexdigest()==d['archive_sha256']:R.append(s)
        return
    for x in lay[i]:
        if (i==n-1 and x[0]==d['terminal_crc32']) or (i<n-1 and x[0]&255==ch[-1][2]) :go(i-1,ch+[x])
go(n-1,[]);print(cnt,R)
json.dump(R[0].decode(),open('a9a.json','w'))