---
title: "AES-GCM Nonce Reuse Forgery (Patrol Logs)"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy (Claude-assisted)"
---

# AES-GCM Nonce Reuse Forgery

## Summary

A radio authenticator signs every patrol log with AES-GCM but reuses one nonce for
every message. Two intercepted single-block, empty-AAD messages under the same nonce
leak the GHASH key `H` (the "forbidden attack"), which lets you forge a valid tag for a
target message without the key. This is the classic Joux nonce-reuse forgery.

## Solution

### Step 1: Recover H and forge the target tag

For GCM with empty AAD and one ciphertext block, the tag is
`T = C·H² ⊕ len_block·H ⊕ S`, where `S = E_K(nonce‖counter0)` is fixed when the nonce
is reused. Two messages under the same nonce give two equations; subtracting cancels
`S`:

`(C1 ⊕ C2)·H² = T1 ⊕ T2`  ⇒  solve for `H` in GF(2¹²⁸). Then recover `S` and forge the
tag for the target `(aad, ct)`.

```python
# forbidden attack on AES-GCM nonce reuse -> forged tag for target message
import json
P = 0  # GF(2^128) modulus x^128+x^7+x^2+x+1  (standard/NIST reflected basis)
R = (1 << 128) | (1 << 7) | (1 << 2) | (1 << 1) | 1

def bytes2gf(b):  # 16 bytes, NIST bit-reflected element
    x = int.from_bytes(b, "big"); r = 0
    for i in range(128):
        if (x >> (127 - i)) & 1: r |= 1 << i
    return r

def gf2bytes(x):
    r = 0
    for i in range(128):
        if (x >> i) & 1: r |= 1 << (127 - i)
    return r.to_bytes(16, "big")

def gmul(a, b):
    z = 0
    while b:
        if b & 1: z ^= a
        b >>= 1; a <<= 1
        if a >> 128: a ^= R
    return z

def gpow(a, e):
    r = 1
    while e:
        if e & 1: r = gmul(r, a)
        a = gmul(a, a); e >>= 1
    return r

def ginv(a): return gpow(a, (1 << 128) - 2)

def ghash_len(aad_len, ct_len):
    return bytes2gf((aad_len * 8).to_bytes(8, "big") + (ct_len * 8).to_bytes(8, "big"))

# --- load the two intercepted messages + the target from transmissions.json ---
d = json.load(open("transmissions.json"))
c1, t1 = bytes.fromhex(d["msg1"]["ct"]), bytes.fromhex(d["msg1"]["tag"])
c2, t2 = bytes.fromhex(d["msg2"]["ct"]), bytes.fromhex(d["msg2"]["tag"])
tct    = bytes.fromhex(d["target"]["ct"])

C1, C2, T1, T2 = map(bytes2gf, (c1, c2, t1, t2))
# single-block, empty AAD: H^2 term dominates; cancel S by subtracting the two eqs
H2 = gmul(T1 ^ T2, ginv(C1 ^ C2))           # (C1^C2)*H^2 = T1^T2
# recover S from msg1:  T1 = C1*H^2 ^ L1*H ^ S  ->  need H as well
# H = sqrt(H2) in GF(2^128):  squaring is linear, sqrt = H2^(2^127)
H = gpow(H2, 1 << 127)
L1 = ghash_len(0, len(c1))
S  = T1 ^ gmul(C1, gmul(H, H)) ^ gmul(L1, H)
# forge tag for target (empty AAD, one block)
Lt = ghash_len(0, len(tct))
Tt = gmul(bytes2gf(tct), gmul(H, H)) ^ gmul(Lt, H) ^ S
print("BYPASS_CTF{" + gf2bytes(Tt).hex() + "}")
```

### Step 2: Match the verifier's field convention

Two messages give exactly 2 equations for 2 unknowns under *any* GF(2¹²⁸) convention,
so each convention yields a self-consistent but different tag. For the instance solved,
**standard (NIST-reflected) AES-GCM** produced the accepted tag. If a hand-rolled GHASH
rejects it, the natural polynomial-basis field (`0x87`) is the usual fallback; the
script above is for the standard field.

## Flag

```
BYPASS_CTF{053407e2800721e405e47803e978b8a6}
```
