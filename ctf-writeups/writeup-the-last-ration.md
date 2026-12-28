---
title: "The Last Ration"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS{...}"
author: "epitaxy (Claude-assisted)"
---

# The Last Ration

## Summary

Three "dispatchers" each publish truncated random linear combinations of a shared
secret (64 two-byte ration values) plus private values, under per-dispatcher byte
orderings and a shuffled projective (Möbius) relabelling of ticket IDs. Recover the
shared values, rebuild the SHA-256 key and decrypt the flag. The core techniques are
**cross-ratio matching** to defeat the Möbius shuffle and a single **LLL** pass to
solve the truncated linear system.

## Solution

### Step 1: Match the shared tickets across dispatchers

Each dispatcher relabels its 64 shared ticket IDs with its own random projective
(Möbius) map mod 2³¹−1. A Möbius map preserves the **cross-ratio** of any four
points, so fix three reference tickets in dispatcher 0 and test every ordered triple
in another dispatcher; a triple is a true match only if it also carries two further
tickets onto real tickets. This recovers all 64 shared tickets in under 2 seconds.

### Step 2: Combine dispatchers and LLL the truncated system

A single dispatcher leaks too little. But dispatchers 0 and 1 read the same two bytes
in **different orders** (LE vs BE), so each shared value is two unknown bytes
`w0, w1`. The 26 receipts per dispatcher are random linear combinations mod a ~61-bit
prime with the low 16–20 bits truncated. That yields one system of 78 equations in
152 small unknowns. Build a lattice that scales every unknown (including the truncated
low bits) to roughly equal size; one LLL pass (fpylll, ~3.5 min) returns the short
vector holding all 128 secret bytes — no BKZ needed.

### Step 3: Rebuild the key and decrypt

Sort the shared values by their dispatcher-0 ticket ID (the generator's order),
rebuild the SHA-256 key, verify the transmission's HMAC seal, and decrypt the flag
with SHAKE-256. The recovered key reproduces the HMAC seal exactly, confirming the solve.

> Original scripts: `match.py` (cross-ratio matcher) and `solve.py` (lattice +
> decrypt), in the session scratch dir (`/tmp/claude-1000/s/409545495591/scratchpad/`,
> may be cleared on reboot). Dependencies: `fpylll`, `pycryptodome`/`cryptography`.

## Flag

```
BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}
```
