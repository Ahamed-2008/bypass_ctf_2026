---
title: "Obsidian Lattice"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy (Claude-assisted)"
---

# Obsidian Lattice

## Summary

A chain of 55 encrypted entries (`Obsidian_Lattice.json`). The opening layer yields a
"dispatch" seed; each of entries 1–54 holds two puzzles whose combined answers form the
key to the next entry, and entry 55 reveals the flag. A self-verifying puzzle chain,
solved with one solver per puzzle type.

## Solution

### Step 1: Recover the first key, then walk the chain

Peel the opening layer to get the first key — a dispatch string:

```
DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B
```

Each entry 1–54 contains two puzzles; the two answers concatenate into the key that
decrypts the next entry. Because a wrong answer breaks all downstream decryption, the
chain self-verifies — every entry decrypting cleanly confirms the path.

### Step 2: Handle the awkward puzzle types

The puzzle types vary per entry; the notable one is entry 29, a **map-ordering puzzle
with false distances** that needs a dedicated ordering solver (reject the planted bad
distances, then find the unique consistent ordering). With solvers for each type,
entry 55 decrypts to the flag.

> Original artifacts: per-type solvers + state file in the session scratch dir,
> operating on `Obsidian_Lattice.json`.

## Flag

```
BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}
```
