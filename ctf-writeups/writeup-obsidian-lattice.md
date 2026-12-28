---
title: "Obsidian Lattice"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Obsidian Lattice

## 1. Problem

**Obsidian Lattice**

## 2. Logic — how to find the weakness

An `Obsidian_Lattice.json` file is given. It holds a chain of 55 encrypted entries. The
outermost layer can be peeled to reveal a starting "dispatch" seed, and from there each
entry (1 through 54) contains two puzzles; the two answers concatenated form the key
that decrypts the next entry. Entry 55 holds the flag.

Like the other chain challenges in this event, it has no single break — it is a long
run of linked puzzles where each step gates the next, and a wrong answer simply makes
the following entry fail to decrypt. That failure mode is also the verifier: as long as
each entry decrypts into a sensible pair of puzzles, the keys so far are right. The real
effort is recognising the puzzle types and solving them in order.

## 3. Attack method

Peeling the opening layer gives the first key, a dispatch string:

```
DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B
```

From there it is a per-entry grind: solve the two puzzles in an entry, concatenate the
answers, derive the next key, decrypt the next entry, repeat. Most entries fall to
straightforward per-type solvers.

The entry worth calling out is number 29, a map-ordering puzzle seeded with **false
distances** — some of the distances between points are deliberately wrong, so a naive
ordering fails. The fix is to treat it as a robust fit: sample subsets of the distance
constraints, solve the linear system each subset implies, and keep the ordering that the
largest number of constraints agree with (a RANSAC-style consensus that rejects the
planted bad distances). With the right ordering, entry 29's key is correct and the chain
continues.

Entry 55 decrypts to the flag, and because every entry only opens when its predecessor's
answers are correct, a readable entry 55 confirms the whole chain.

## 4. Script

- **GitHub:** _(link to be added)_
- Path: `ctf-writeups/scripts/obsidian-lattice/` — `lib1.py` / `lib2.py` (chain core and
  puzzle framework), `r1.py`–`r19.py` (per-entry solvers), `modlib.py` (the RANSAC-style
  linear solver used for the false-distance ordering), plus the `go.py` / `op.py` driver.

## 5. Flag

```
BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}
```
