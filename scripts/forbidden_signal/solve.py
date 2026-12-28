#!/usr/bin/env python3
import sys, json
MASK=(1<<128)-1
def mul_reflected(x,y):
    R=0xe1<<120; z,v=0,x
    for i in range(128):
        if (y>>(127-i))&1: z^=v
        v=(v>>1)^R if v&1 else v>>1
    return z
def mul_natural(a,b):
    R=0x87; p=0
    for i in range(128):
        if (b>>i)&1: p^=a
        hi=a&(1<<127); a=(a<<1)&MASK
        if hi: a^=R
    return p
def powx(mul,ident,x,e):
    r,base=ident,x
    while e:
        if e&1: r=mul(r,base)
        base=mul(base,base); e>>=1
    return r
def b2i(b): return int.from_bytes(b,'big')
def i2b(i): return i.to_bytes(16,'big')
def rev(b): return bytes(reversed(b))
def blocks(d):
    o=[]
    for i in range(0,len(d),16):
        c=d[i:i+16]
        if len(c)<16: c+=b'\x00'*(16-len(c))
        o.append(c)
    return o

j=json.load(open(sys.argv[1]))
ct1=bytes.fromhex(j['ct1']); tag1=bytes.fromhex(j['tag1'])
ct2=bytes.fromhex(j['ct2']); tag2=bytes.fromhex(j['tag2'])
t_aad=bytes.fromhex(j['target_aad']); t_ct=bytes.fromhex(j['target_ct'])
print("C1^C2 =", hex(b2i(ct1)^b2i(ct2)), " ct bytes:",len(ct1),len(ct2)," target_ct bytes:",len(t_ct))

def run(name,mul,ident,byterev,lenorder):
    load=(lambda blk:b2i(rev(blk))) if byterev else (lambda blk:b2i(blk))
    store=(lambda i:rev(i2b(i))) if byterev else (lambda i:i2b(i))
    def lenblk(aad,ct):
        a=(len(aad)*8).to_bytes(8,'big'); c=(len(ct)*8).to_bytes(8,'big')
        return a+c if lenorder=="AC" else c+a
    def ghash(H,aad,ct):
        y=0
        for blk in blocks(aad): y=mul(y^load(blk),H)
        for blk in blocks(ct):  y=mul(y^load(blk),H)
        y=mul(y^load(lenblk(aad,ct)),H)
        return y
    inv=lambda x:powx(mul,ident,x,(1<<128)-2)
    sqrt=lambda x:powx(mul,ident,x,1<<127)
    L=load(lenblk(b"",ct1))
    C1,C2,T1,T2=load(ct1),load(ct2),load(tag1),load(tag2)
    H2=mul(T1^T2,inv(C1^C2)); H=sqrt(H2); S=T1^mul(C1,H2)^mul(L,H)
    return store(ghash(H,t_aad,t_ct)^S).hex()

order=[("reflected big-endian A|C (standard)",mul_reflected,1<<127,False,"AC"),
       ("natural   big-endian A|C",           mul_natural,  1,       False,"AC"),
       ("natural   little-endian A|C",         mul_natural,  1,       True, "AC"),
       ("natural   big-endian C|A",            mul_natural,  1,       False,"CA"),
       ("reflected big-endian C|A",            mul_reflected,1<<127,  False,"CA"),
       ("reflected little-endian A|C",         mul_reflected,1<<127,  True, "AC"),
       ("natural   little-endian C|A",         mul_natural,  1,       True, "CA"),
       ("reflected little-endian C|A",         mul_reflected,1<<127,  True, "CA")]
for name,m,idf,br,lo in order:
    print(f"{name:40s} {run(name,m,idf,br,lo)}")
