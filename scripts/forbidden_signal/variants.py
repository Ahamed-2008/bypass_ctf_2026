#!/usr/bin/env python3
# Enumerate common GHASH convention variants; forge target tag under each.
MASK = (1 << 128) - 1

def mul_reflected(x, y):
    R = 0xe1 << 120; z, v = 0, x
    for i in range(128):
        if (y >> (127 - i)) & 1: z ^= v
        v = (v >> 1) ^ R if v & 1 else v >> 1
    return z

def mul_natural(a, b):
    R = 0x87; p = 0
    for i in range(128):
        if (b >> i) & 1: p ^= a
        hi = a & (1 << 127); a = (a << 1) & MASK
        if hi: a ^= R
    return p

def powx(mul, ident, x, e):
    r, base = ident, x
    while e:
        if e & 1: r = mul(r, base)
        base = mul(base, base); e >>= 1
    return r

def b2i(b): return int.from_bytes(b, 'big')
def i2b(i): return i.to_bytes(16, 'big')
def rev(b): return bytes(reversed(b))   # byte-reversal of a 16-byte block

def blocks(data):
    out = []
    for i in range(0, len(data), 16):
        c = data[i:i+16]
        if len(c) < 16: c += b'\x00'*(16-len(c))
        out.append(c)
    return out

# data from an EARLIER challenge instance, not the one in the writeup
ct1  = bytes.fromhex("e94feadebad6858d6021ea289c78b8d1")
tag1 = bytes.fromhex("6688317161ddf83f7c18638b6c7a7ac0")
ct2  = bytes.fromhex("e94feadebad6858d6021ea289c78bbd1")
tag2 = bytes.fromhex("dbe09172470f4bf7ad576578e49dc957")
t_aad= bytes.fromhex("636865636b706f696e742d636c6561722d7369676e616c")
t_ct = bytes.fromhex("46697265666c6965732068656c6420746865206761746520746f6e69676874206e6f20636f6e7461637420666f722033")

def run(mulname, mul, ident, byterev, lenorder):
    load = (lambda blk: b2i(rev(blk))) if byterev else (lambda blk: b2i(blk))
    store= (lambda i: rev(i2b(i))) if byterev else (lambda i: i2b(i))
    def lenblock(aad, ct):
        a=(len(aad)*8).to_bytes(8,'big'); c=(len(ct)*8).to_bytes(8,'big')
        return a+c if lenorder=="AC" else c+a
    def ghash(H, aad, ct):
        y=0
        for blk in blocks(aad): y=mul(y^load(blk),H)
        for blk in blocks(ct):  y=mul(y^load(blk),H)
        y=mul(y^load(lenblock(aad,ct)),H)
        return y
    inv=lambda x:powx(mul,ident,x,(1<<128)-2)
    sqrt=lambda x:powx(mul,ident,x,1<<127)
    L=load(lenblock(b"",ct1))
    C1,C2,T1,T2=load(ct1),load(ct2),load(tag1),load(tag2)
    H2=mul(T1^T2,inv(C1^C2)); H=sqrt(H2)
    S=T1^mul(C1,H2)^mul(L,H)
    forged=ghash(H,t_aad,t_ct)^S
    tag=store(forged).hex()
    print(f"{mulname:10s} byterev={byterev!s:5s} len={lenorder}  ->  {tag}")

for byterev in (False, True):
    for lenorder in ("AC","CA"):
        run("reflected", mul_reflected, 1<<127, byterev, lenorder)
        run("natural",   mul_natural,   1,        byterev, lenorder)
