---
title: "Forbidden Signal"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: crypto
difficulty: medium
points: 150
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Forbidden Signal

## 1. Problem

**Forbidden Signal** (single file: `transmissions.json`)

> *The checkpoint's radio authenticator signs every patrol log with AES-GCM so nobody can fake an "all clear". Whoever built it was in a hurry: every transmission from this post uses the exact same nonce.*
>
> *You intercepted two signed patrol logs sent under that nonce. You do not have the key, and you are not going to get it. You do not need it.*
>
> *Forge a valid authentication tag for the transmission in target_aad / target_ct (given in the handout), the one the checkpoint has not seen yet but will accept the moment a correct tag arrives.*
>
> *Flag format: BYPASS_CTF{<the forged tag, lowercase hex, no spaces>}*

The file was replaced once during the event. This writeup uses the final version.

## 2. Logic — how to find the weakness

A `transmissions.json` file is given. Inside are two intercepted patrol logs — each
with a nonce, a ciphertext and a 16-byte tag — and a target message that needs a valid
tag. The authenticator signs everything with AES-GCM, and the goal is a forged tag for
the target.

The prompt gives the bug away: *"every transmission from this post uses the exact same nonce"*, and the
name points to the attack that exploits it. The file confirms it, with one nonce for both messages. That is the entire bug. AES-GCM only stays secure while a nonce is
never repeated under the same key; once it repeats, the construction falls apart in a
known way (Joux's "forbidden attack"). So the block cipher itself is not the target —
the single reused nonce is.

The reason it matters comes from how GCM builds its tag:

```
T = GHASH_H(AAD, C) ⊕ E_K(J0)
```

`H = E_K(0^128)` is a fixed secret hash key, and `E_K(J0)` is a keystream block that
depends only on the nonce. GHASH is just a polynomial in `H` over GF(2^128) with the
ciphertext and length blocks as coefficients. Because the nonce repeats, that keystream
block is the *same* unknown constant — call it `S` — in both tags. Two unknowns, `H`
and `S`; each message is one equation; two messages are enough to solve.

The intercepted logs are single-block with empty AAD, which keeps the algebra small:

```
T = C·H^2 ⊕ L·H ⊕ S      (over GF(2^128), L = length block)
```

and subtracting the two tags cancels `S`.

## 3. Attack method

Recovering `H` comes first. Subtracting the two tag equations leaves

```
(C1 ⊕ C2)·H^2 = T1 ⊕ T2
```

so `H^2` is just `(T1⊕T2)` times the field inverse of `(C1⊕C2)`. Squaring is linear in
characteristic 2, so the square root is unique — `H = (H^2)^(2^127)` — no brute force
needed.

With `H` known, `S` drops out of either message:

```
S = T1 ⊕ C1·H^2 ⊕ L1·H
```

and that is both secret pieces for this nonce. The target tag is then GHASH over the
target's blocks with the blind added back:

```
T_target = GHASH_H(AAD_t, C_t) ⊕ S
```

which verifies without ever knowing the key.

The only messy part is the field convention. Two single-block messages give exactly two
equations for two unknowns under *any* GF(2^128) convention, so each convention yields a
different but self-consistent tag, and nothing in the file says which one the checker
uses. The natural polynomial basis (reduction `0x87`), NIST's bit-reflected form, and
the byte-order and length-half swaps all produce different candidates. The practical fix
is to compute the tag under every convention and rank them. On this instance the
standard NIST convention was the one that verified. (On an earlier instance the checker
rejected the stock-library tag outright, which was itself the hint that the author had
rolled a non-standard field.)

## 4. Script

For the standard convention, the whole attack fits in a few lines:

```python
import json, sys
R = 0xE1 << 120                                  # NIST bit order: x^0 is the top bit
def mul(a, b):
    z = 0
    for i in range(127, -1, -1):
        if a >> i & 1: z ^= b
        b = b >> 1 ^ (R if b & 1 else 0)
    return z
def power(a, n):
    r = 1 << 127                                 # the field's 1
    while n:
        if n & 1: r = mul(r, a)
        a = mul(a, a); n >>= 1
    return r
def ghash(h, aad, ct):
    pad = lambda b: b + bytes(-len(b) % 16)
    data, y = pad(aad) + pad(ct) + (8 * len(aad)).to_bytes(8, "big") + (8 * len(ct)).to_bytes(8, "big"), 0
    for i in range(0, len(data), 16): y = mul(y ^ int.from_bytes(data[i:i+16], "big"), h)
    return y

d = {k: bytes.fromhex(v) for k, v in json.load(open(sys.argv[1])).items()}
n = lambda k: int.from_bytes(d[k], "big")
h2 = mul(n("tag1") ^ n("tag2"), power(n("ct1") ^ n("ct2"), 2**128 - 2))   # H^2 = dT / dC
h = power(h2, 2**127)                                                     # unique square root
s = n("tag1") ^ ghash(h, d["aad1"], d["ct1"])
assert s == n("tag2") ^ ghash(h, d["aad2"], d["ct2"])
print(f"{ghash(h, d['target_aad'], d['target_ct']) ^ s:032x}")
```

Run on this instance's `transmissions.json`, it prints the flag's tag:

```json
{
  "nonce": "9b923edfaf5abc4ebfcdbe5e",
  "aad1": "",
  "ct1": "627085b9e9348f46961cdae50e158384",
  "tag1": "1108326fbadd057297973b50563d8022",
  "aad2": "",
  "ct2": "627085b9e9348f46961cdae50e158084",
  "tag2": "9c5b20f3569e9896681a71f9685f8eb7",
  "target_aad": "636865636b706f696e742d636c6561722d7369676e616c",
  "target_ct": "a5a5f1c8f55daa17399f96b8f5e349e54afc20a0ec9090631b5c33da54660601e7ad60cf7a06b16e9dfe455c9a6629fb"
}
```

The full solver, which covers every convention, is in the repo:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/forbidden_signal

```bash
python3 solve.py transmissions.json
```

`solve.py` prints one candidate tag per convention; the standard one is listed first.
`forge.py`, `forge_alt.py` and `variants.py` hold data from the earlier instance, so their
output does not match the flag below.

## 5. Flag

```
BYPASS_CTF{053407e2800721e405e47803e978b8a6}
```
