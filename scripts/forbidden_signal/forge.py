#!/usr/bin/env python3
# AES-GCM nonce-reuse (forbidden attack) tag forgery.
# Two messages under the same nonce, both empty AAD, single ct block.

def gf_mul(x, y):
    """Multiply in GF(2^128) using the GCM (reflected) convention.
    x, y are 128-bit ints interpreting the 16-byte block big-endian."""
    R = 0xe1 << 120
    z = 0
    v = x
    for i in range(128):
        if (y >> (127 - i)) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ R
        else:
            v >>= 1
    return z

def gf_pow(x, e):
    r = 1 << 127  # multiplicative identity in this representation is the block 0x80...00
    # Actually identity: the "1" in GCM field corresponds to polynomial 1 -> block 0x80000000...
    base = x
    while e:
        if e & 1:
            r = gf_mul(r, base)
        base = gf_mul(base, base)
        e >>= 1
    return r

def gf_inv(x):
    # x^(2^128 - 2)
    return gf_pow(x, (1 << 128) - 2)

def gf_sqrt(x):
    # squaring is a bijection; sqrt = x^(2^127)
    return gf_pow(x, 1 << 127)

def b2i(b):
    return int.from_bytes(b, 'big')

def i2b(i):
    return i.to_bytes(16, 'big')

def blocks(data):
    """split into 16-byte blocks, zero-padding the last."""
    out = []
    for i in range(0, len(data), 16):
        chunk = data[i:i+16]
        if len(chunk) < 16:
            chunk = chunk + b'\x00' * (16 - len(chunk))
        out.append(b2i(chunk))
    return out

def ghash(H, aad, ct):
    y = 0
    for blk in blocks(aad):
        y = gf_mul(y ^ blk, H)
    for blk in blocks(ct):
        y = gf_mul(y ^ blk, H)
    lenblock = (len(aad) * 8).to_bytes(8, 'big') + (len(ct) * 8).to_bytes(8, 'big')
    y = gf_mul(y ^ b2i(lenblock), H)
    return y

# ---- data from an EARLIER challenge instance, not the one in the writeup ----
# For the final instance run: python3 solve.py transmissions.json
ct1  = bytes.fromhex("e94feadebad6858d6021ea289c78b8d1")
tag1 = bytes.fromhex("6688317161ddf83f7c18638b6c7a7ac0")
ct2  = bytes.fromhex("e94feadebad6858d6021ea289c78bbd1")
tag2 = bytes.fromhex("dbe09172470f4bf7ad576578e49dc957")
target_aad = bytes.fromhex("636865636b706f696e742d636c6561722d7369676e616c")
target_ct  = bytes.fromhex("46697265666c6965732068656c6420746865206761746520746f6e69676874206e6f20636f6e7461637420666f722033")

print("target_aad :", target_aad)
print("target_ct  :", target_ct)
print("ct lens     :", len(ct1), len(ct2), "| target_ct len:", len(target_ct))

# Both msgs: empty AAD, one ct block (16 bytes) -> same length block L.
L = b2i((0).to_bytes(8, 'big') + (128).to_bytes(8, 'big'))

C1, C2 = b2i(ct1), b2i(ct2)
T1, T2 = b2i(tag1), b2i(tag2)

# T1 ^ T2 = (C1 ^ C2) * H^2
H2 = gf_mul(T1 ^ T2, gf_inv(C1 ^ C2))
H  = gf_sqrt(H2)
print("recovered H :", i2b(H).hex())

# S = E_K(J0) = T1 ^ C1*H^2 ^ L*H
S = T1 ^ gf_mul(C1, H2) ^ gf_mul(L, H)
print("recovered S :", i2b(S).hex())

# sanity: re-derive tag2 with recovered H,S
chk2 = gf_mul(C2, H2) ^ gf_mul(L, H) ^ S
assert i2b(chk2) == tag2, "self-check failed"
print("self-check  : tag2 reproduced OK")

# Forge tag for target
forged = ghash(H, target_aad, target_ct) ^ S
forged_hex = i2b(forged).hex()
print("\nFORGED TAG :", forged_hex)
print("(earlier instance: this is not the flag in the writeup)")
