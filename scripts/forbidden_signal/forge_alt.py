#!/usr/bin/env python3
# Forge under alternative GF(2^128) conventions, in case the "GCM" was hand-rolled.
MASK = (1 << 128) - 1

# ---------- convention A: NIST reflected (standard, validated) ----------
def mulA(x, y):
    R = 0xe1 << 120
    z, v = 0, x
    for i in range(128):
        if (y >> (127 - i)) & 1: z ^= v
        if v & 1: v = (v >> 1) ^ R
        else:     v >>= 1
    return z
idA = 1 << 127

# ---------- convention B: natural/left-shift basis, reduction 0x87 ----------
def mulB(a, b):
    R = 0x87
    p = 0
    for i in range(128):
        if (b >> i) & 1: p ^= a
        hi = a & (1 << 127)
        a = (a << 1) & MASK
        if hi: a ^= R
    return p
idB = 1

def make(mul, ident):
    def powx(x, e):
        r, base = ident, x
        while e:
            if e & 1: r = mul(r, base)
            base = mul(base, base); e >>= 1
        return r
    inv  = lambda x: powx(x, (1 << 128) - 2)
    sqrt = lambda x: powx(x, 1 << 127)
    return mul, inv, sqrt

def b2i(b): return int.from_bytes(b, 'big')
def i2b(i): return i.to_bytes(16, 'big')

def blocks(data):
    out = []
    for i in range(0, len(data), 16):
        c = data[i:i+16]
        if len(c) < 16: c += b'\x00' * (16 - len(c))
        out.append(b2i(c))
    return out

def ghash(mul, H, aad, ct):
    y = 0
    for blk in blocks(aad): y = mul(y ^ blk, H)
    for blk in blocks(ct):  y = mul(y ^ blk, H)
    lb = (len(aad)*8).to_bytes(8,'big') + (len(ct)*8).to_bytes(8,'big')
    return mul(y ^ b2i(lb), H)

# data from an EARLIER challenge instance, not the one in the writeup
ct1  = bytes.fromhex("e94feadebad6858d6021ea289c78b8d1")
tag1 = bytes.fromhex("6688317161ddf83f7c18638b6c7a7ac0")
ct2  = bytes.fromhex("e94feadebad6858d6021ea289c78bbd1")
tag2 = bytes.fromhex("dbe09172470f4bf7ad576578e49dc957")
t_aad = bytes.fromhex("636865636b706f696e742d636c6561722d7369676e616c")
t_ct  = bytes.fromhex("46697265666c6965732068656c6420746865206761746520746f6e69676874206e6f20636f6e7461637420666f722033")

L = b2i((0).to_bytes(8,'big') + (128).to_bytes(8,'big'))
C1,C2,T1,T2 = b2i(ct1),b2i(ct2),b2i(tag1),b2i(tag2)

for name,(mulf,ident) in {"A reflected(standard)":(mulA,idA),"B natural 0x87":(mulB,idB)}.items():
    mul,inv,sqrt = make(mulf, ident)
    H2 = mul(T1 ^ T2, inv(C1 ^ C2))
    H  = sqrt(H2)
    S  = T1 ^ mul(C1, H2) ^ mul(L, H)
    # consistency (vacuous but confirms no crash)
    forged = ghash(mul, H, t_aad, t_ct) ^ S
    print(f"[{name}]  H={i2b(H).hex()}  tag={i2b(forged).hex()}")
