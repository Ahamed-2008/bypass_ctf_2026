---
title: "The Reservoir Crossing"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: misc
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# The Reservoir Crossing

## 1. Problem

**The Reservoir Crossing**

## 2. Logic — how to find the weakness

A `The_Reservoir_Crossing.txt` JSON file is given. Inside are three parts: an unencrypted `register` with three route/scheduling problems, a `token` specification, and a `notebook` containing 21 sealed field notes (`pages`, numbered 1–21) along with a `salt` and the exact decryption rule.

There is no broken cipher here — the notebook is a straight sequential hash chain where every page locks the next one behind its exact canonical answer:

```text
key       = SHA256(UTF-8(previous_answer) || salt)
keystream = HMAC-SHA256(key, uint16be(n) || uint32be(0)) || HMAC-SHA256(key, uint16be(n) || uint32be(1)) || ...
plaintext = zlib_inflate(base64_decode(body) XOR keystream)
```

Each decrypted note also carries an expected `sha256` digest of its inflated plaintext, so you know immediately whether your answer is exact before moving on. The catch is that there is zero slack: a single wrong tie-break, off-by-one rounding, or misordered output string changes the SHA-256 key completely and turns the next page into garbage.

The initial `previous_answer` is the lowercase hex SHA-256 of the compact ASCII JSON array solving the three opening `register` tasks (`Fuel route`, `Dispatch jobs`, and `Relief assignment`). After that, each of the 20 decrypted notes (`1` through `20`) presents one self-contained optimization, inference, or reconstruction problem whose exact canonical answer unlocks note `n + 1`, until note `21` inflates directly to the literal flag.

## 3. Attack method

First, recover the initial token from the three opening `register` problems:

1. **Fuel route** (14 nodes, 57 directed edges, 4 portals, fuel budget 40): shortest path from node `0` to `13` allowing at most one free-fuel portal hop of time `4`, minimizing `[time, fuel, portal-used bit]`.
2. **Dispatch jobs** (12 nonpreemptive jobs): single-worker deadline scheduling maximizing profit, then minimizing finish time, then smallest integer job mask `[profit, finish, mask]`.
3. **Relief assignment** (8 missions × 8 couriers, group-0 quota 2): minimum-cost bipartite matching with exact group quota and lexicographically smallest assignment vector `[cost, assignment]`.

Hashing the compact JSON list of those three results yields the token that unlocks note `1`. From there, a small helper (`nb_util.py`) handles key derivation, HMAC-SHA256 counter-mode XOR, zlib decompression, and SHA-256 verification for every page so each solver can be checked immediately as you go.

The 20 sealed notes span standard combinatorial optimization, inverse modeling, and systems-reconstruction tasks:

- **Routing & scheduling (notes 1, 4, 7, 10, 11, 15, 20):** resource-constrained directed routing with curfew windows/vouchers (1), 7-crew / 14-task dispatch with a shared non-overlapping rig (4), exact integral min-cost flow through a pipe network (7), 11-instrument quadratic assignment via branch-and-bound (10), 15-item bin packing with incompatibility constraints (11), 3-cost subset selection (15), and 5-job / 3-operation job-shop scheduling (20).
- **Grid, graph & parsing (notes 3, 5, 6, 12, 13, 14):** 24×24 nonogram reconstruction (3), 8×8 Latin-square cage puzzle (5), ultrametric binary tree recovery from noisy pairwise distances (6), balanced graph bisection of 22 vertices (12), convex 56-gon minimum-cost triangulation (13), and weighted CYK binary parse tree recovery (14).
- **Inverse physics, algebra & noisy matching (notes 2, 8, 9, 16, 17, 18, 19):** fixed-point oscillator dynamics recovery (2), 2-D integer measurement classification (8), anonymous bipartite registry matching across 23 objects (9), mixed-radix digit recovery under an unknown export permutation (16), 20-register reversible VM opcode recovery (17), 9-tap discrete filter identification with constant bias (18), and 2-D constant-velocity object tracking from anonymous detections (19).

**A worked example: note 17.** A small machine has 20 one-byte registers and seven instructions
with unknown numbers. Each test run gives the registers before, the instructions, and the
registers after, with the output positions shuffled.

1. Find the shuffle first. In runs that never touch register `c`, its value is unchanged, so the
   one output position that always equals it is where `c` ends up.
2. Runs that use a single instruction type rule out most meanings for that number.
3. Try the remaining assignments against every run. Exactly one fits them all.
4. Run the main program backwards from its final state, inverting each instruction. `MUL` can be
   undone because its factor is always odd.

Where Python backtracking got slow on the harder combinatorial notes (notes 10, 12, 15, and 20), dropping into small `g++ -O3` branch-and-bound/DP helpers cleared them in a fraction of a second. Every note's answer validated cleanly against the next note's `sha256` digest, and solving note `20` decrypted note `21` directly to the flag.

## 4. Script

The chain helper and individual note solvers live in the repo rather than inline here:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the_reservoir_crossing_scripts

`run_all.sh` solves the register and all 20 notes and prints the flag in about 4 seconds. It needs
only Python 3 and `g++`.

```bash
RESERVOIR=The_Reservoir_Crossing.txt ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{c4rry_7h3_w319h7_70937h3r}
```
