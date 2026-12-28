---
title: "AES-GCM Nonce Reuse Forgery"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# AES-GCM Nonce Reuse Forgery

## 1. Problem

**AES-GCM Nonce Reuse Forgery**

## 2. Logic — how to find the weakness

A `transmissions.json` file is given. Inside are two intercepted patrol logs — each
with a nonce, a ciphertext and a 16-byte tag — and a target message that needs a valid
tag. The authenticator signs everything with AES-GCM, and the goal is a forged tag for
the target.

The first thing to check with any GCM challenge is the nonce, and here both messages
carry the same one. That is the entire bug. AES-GCM only stays secure while a nonce is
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

The full solver — recover `H`, recover `S`, forge, across all conventions — lives in the
repo rather than inline here:

- **GitHub:** _(link to be added)_
- Path: `ctf-writeups/scripts/aes-gcm-nonce-reuse/` — `solve.py` (forgery + ranked
  conventions), `forge.py`, `variants.py`, `validate.py` (sanity-checks the math against
  a real library and the NIST GCM test vector).

## 5. Flag

```
BYPASS_CTF{053407e2800721e405e47803e978b8a6}
```
