---
title: "Winter Protocol"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy (Claude-assisted)"
---

# Winter Protocol

## Summary

A chain of 55 encrypted records (`Winter_Protocol.txt`); each record poses one or more
puzzles whose answers derive the key that decrypts the next record. Solve every record
in order and record 55 decrypts to the plaintext flag. The work is a per-puzzle-type
solver library driven over the chain.

## Solution

### Step 1: Build a solver per puzzle type and drive the chain

Each record introduces puzzle types (constraint/seating orderings, routing, small
combinatorial puzzles). A record only decrypts when the previous record's answers were
correct, so the chain self-verifies: one wrong answer stalls everything downstream.
Implement one solver per puzzle type, keep every answer in a state file, and replay:

```bash
# solvers.py: one solver per puzzle type
# state.json: every recovered answer
# driver.py: reproduces the full run from the challenge file
python3 -I driver.py ../winter/w.txt
```

### Step 2: Fix the one constraint that stalled the chain

Record 21 refused to decrypt at first: the record-20 seating answer had the "before"
constraint reversed. Flipping that constraint unblocked the chain; records 48–54 reuse
earlier puzzle types and needed no new code. Record 55 then decrypts to plaintext —
proof every prior answer is correct.

> Original artifacts: `solvers.py`, `state.json`, `driver.py` in the session scratch
> dir (`.../scratchpad/wwork`).

## Flag

```
BYPASS_CTF{winter_protocol_ab5a310c75cfd31b3c68c296e79018fb}
```
