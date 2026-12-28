---
title: "Winter Protocol"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Winter Protocol

## 1. Problem

**Winter Protocol**

## 2. Logic — how to find the weakness

A `Winter_Protocol.txt` file is given. It holds a chain of 55 encrypted records. Each
record, once decrypted, poses one or more small puzzles, and the answers to those
puzzles are combined into the key that decrypts the *next* record. So there is no single
vulnerability — the challenge is a long dependency chain where record N can only be read
after record N-1 has been solved correctly.

That structure is also what makes it tractable. Because a wrong answer makes the next
record decrypt to garbage, the chain is self-checking: if a record decrypts cleanly into
a well-formed puzzle, the previous answers were right. The work is to recognise each
puzzle type (ordering/seating constraints, routing, small combinatorial puzzles) and
write a solver for it, reusing solvers as the types repeat.

## 3. Attack method

The approach is one solver per puzzle type, driven over the chain with every answer kept
in a state file so the run can be replayed and resumed. Decrypt record 1, solve its
puzzles, derive the key, decrypt record 2, and so on.

The chain stalled once, at record 21, which refused to decrypt. The cause was upstream:
the record-20 seating puzzle had been solved with its "before" constraint applied the
wrong way round. Reversing that constraint fixed record 20's answer, and the key it
produced then decrypted record 21 and everything after it. Records 48-54 reuse puzzle
types already seen, so they needed no new code.

Record 55 decrypts to the flag in plain text. Since every record only decrypts when its
predecessor's answers are correct, reaching a readable record 55 is itself the proof that
the whole chain was solved correctly.

## 4. Script

- **GitHub:** _(link to be added)_
- Path: `ctf-writeups/scripts/winter-protocol/` — `solvers.py` (one solver per puzzle
  type), `driver.py` (walks the chain and reproduces the full run), plus `shape.py` /
  `show.py` helpers for inspecting record structure.

## 5. Flag

```
BYPASS_CTF{winter_protocol_ab5a310c75cfd31b3c68c296e79018fb}
```
