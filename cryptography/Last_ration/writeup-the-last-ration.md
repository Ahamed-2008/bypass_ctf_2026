---
title: "The Last Ration"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS{...}"
author: "epitaxy"
---

# The Last Ration

## 1. Problem

**The Last Ration**

## 2. Logic — how to find the weakness

A JSON file is given describing three "dispatchers". Each dispatcher publishes a set of
tickets and 26 receipts, and the flag is encrypted under a key built from a shared
secret: 64 two-byte "ration values" that all three dispatchers hold in common, plus 8
private values each.

Two things stand out once the receipts are read carefully. First, every receipt is a
random linear combination of a dispatcher's 72 values modulo a ~61-bit prime, but only
the **top bits are published** — the low 16-20 bits are cut off. That is the shape of a
hidden-number / truncated-linear-system problem, which points straight at lattice
reduction. Second, each dispatcher reads the same two secret bytes in a different byte
order (dispatcher 0 little-endian, dispatcher 1 big-endian, dispatcher 2 a mixed form),
and relabels its ticket IDs with its own random projective (Möbius) map, so the "same"
shared value looks unrelated across dispatchers.

The relabelling is the thing that has to be defeated before anything else, because the
secret values are only recoverable once the shared tickets are matched up across
dispatchers. A Möbius map preserves the **cross-ratio** of any four points, and that
invariant is what makes the matching possible without knowing the maps.

## 3. Attack method

Matching the shared tickets comes first. Fixing three reference tickets in dispatcher 0
and trying every ordered triple of tickets in another dispatcher, a triple is a real
match only when it also carries two further tickets onto genuine tickets there (the
cross-ratio test applied to a fourth and fifth point). That pins all 64 shared tickets
in under two seconds.

One dispatcher on its own leaks too little to recover its values. The way around that is
to use the fact that dispatchers 0 and 1 encode the same two bytes in opposite orders:
each shared value becomes two unknown bytes `w0` and `w1`, and the two dispatchers' 26
receipts together form one system of 78 equations in 152 small unknowns.

That system is solved with a lattice. Building a basis from the equations and scaling
every unknown — including the truncated low bits — to roughly the same magnitude makes
the true solution the shortest vector. A single LLL pass (fpylll, about 3.5 minutes) is
enough to pull out all 128 secret bytes; no BKZ is needed.

With the shared values in hand, sorting them by their dispatcher-0 ticket ID (the order
the key generator uses), rebuilding the SHA-256 key, checking it against the
transmission's HMAC seal, and decrypting with SHAKE-256 gives the flag. The recovered
key reproduces the HMAC seal exactly, which confirms the recovery before the flag is
even read.

## 4. Script

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the-last-ration

Needs `fpylll`. `challenge.json` is the supplied JSON file.

```bash
python3 match.py challenge.json matches.json
python3 solve.py challenge.json matches.json
```

## 5. Flag

```
BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}
```
