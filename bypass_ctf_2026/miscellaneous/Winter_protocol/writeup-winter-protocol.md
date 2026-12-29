---
title: "Winter Protocol"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: misc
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

**Opening dispatch.** The file's first line describes a layered graph where every edge has a cost
and a reward. The dispatch is spelled by the best-reward path that stays within the budget, one
character per layer. A small dynamic program finds it:

```
DISPATCH-F9079D285EC075D731C6DBD159CC7C484DFD95E70E09F47C
```

**The chain.** Each later line is a base85 record, decrypted as

```
zlib( ciphertext XOR SHAKE256("WP" || uint32be(n) || previous answers joined by a newline) )
```

The approach is one solver per puzzle type, driven over the chain with every answer kept
in a state file so the run can be replayed and resumed. Decrypt record 1, solve its
puzzles, derive the key, decrypt record 2, and so on.

The chain stalled once, at record 21, which refused to decrypt. The cause was upstream:
the record-20 seating puzzle had been solved with its "before" constraint applied the
wrong way round. Reversing that constraint fixed record 20's answer, and the key it
produced then decrypted record 21 and everything after it. Records 48-54 reuse puzzle
types already seen, so they needed no new code.

Two examples of what the records ask for:

- **Road Time Audit (2)** gives 140 trip totals over 26 roads, 22 of them false. Each total is a
  linear equation in the road times, so solving random subsets and keeping the solution that
  exactly 118 totals agree with finds the times.
- **Projection Calc (49)** hides a 6×6 grid behind 60 signed sums, 7 of them replaced. The row and
  column totals are trusted, which leaves few enough unknowns for the same subset approach. A
  general constraint solver was far slower here.

<details>
<summary>All 108 puzzles, layer by layer</summary>

| Layer | First puzzle | Second puzzle |
|---|---|---|
| 1 | Carry Cipher | Mosaic of Salt: Damaged Tesserae |
| 2 | Road Time Audit | Network Projection |
| 3 | Quiet Carrier: Overlapping Frames | Factory Interlock |
| 4 | Adjacent Powers | Mixed Radix |
| 5 | Black Pendulum: Phantom Clock | State Echo |
| 6 | Sealed Cargo | Violet Transit: Curfew Network |
| 7 | Walking Survey | Differential Stream |
| 8 | Residue Chronicle | Interference Spectrum |
| 9 | Glass Orchard: False Plates | Weighted Syntax |
| 10 | Numbered Shares | Two Half-Rounds |
| 11 | Prism Matrix | Orphan Recurrence |
| 12 | Matching Vault | Oblique Datum |
| 13 | Projection Calc | Sequence Alignment |
| 14 | Unglossed Register | Phantom Choir: Detuned Pilot |
| 15 | Sable Grammar: Fractured Dialects | Twofold Inventory |
| 16 | Rotated Bit Bus | Causal Order |
| 17 | Reordered Alphabet | Reservoir Relay |
| 18 | Signed Road Register | Phase Mesh |
| 19 | Spectrum Card | Cold Constellation: Twin Plates |
| 20 | Fragmented Seating | Mutual Preference |
| 21 | Archive of Echoes: Broken Directory | Sparse Quadratic Instrument |
| 22 | Perspective Survey | Fracture Plane |
| 23 | Resonance Kernel | Balanced Severance |
| 24 | Ghost Instrument: Coupled Sensors | Line of Sight |
| 25 | Circular Bloom: Repeated Islands | Feedback Alphabet |
| 26 | Locked Circuit: Clockwork Labyrinth | Ivory Mosaic: Missing Runs |
| 27 | Erased Stripes | Projective Alphabet |
| 28 | Cipher Cages | Lane Permutation |
| 29 | Feedback Cell | Serpentine Film |
| 30 | Interaction Ghost | Congruence Matrix |
| 31 | Meridian Ash: Broken Datum | Blackout Timetable |
| 32 | Threefold Budget | Unwritten Parities |
| 33 | State Bus | Stripe Morgue |
| 34 | Trajectory Forge | Residue Mirror |
| 35 | Relative Datum | Polyform Foundry |
| 36 | Fractional Press | Root Register |
| 37 | Exponent Ledger | Drift Register |
| 38 | Split Codeword | Hidden Dendrite |
| 39 | Anonymous Scans | Scarred Inscription |
| 40 | Trellis Echo | Circular Multiplication |
| 41 | Drifted Public Clocks | Composite Register |
| 42 | Triangular Function | Serial Operators |
| 43 | Anisotropic Survey | Coupled Placement |
| 44 | Subset Transcript | Latent Channel |
| 45 | Overlapping Export | Single-Pass Itinerary |
| 46 | Red Dispatch: Shared Rig | Copper Ledger: Split Settlement |
| 47 | Column Cipher | Last Logbook: Anonymous Media |
| 48 | Road Time Audit | Subset Transcript |
| 49 | Unwritten Parities | Projection Calc |
| 50 | Cipher Cages | Feedback Cell |
| 51 | Prism Matrix | Violet Transit: Curfew Network |
| 52 | Weighted Syntax | State Bus |
| 53 | Triangular Function | Oblique Datum |
| 54 | Copper Ledger: Split Settlement | Blackout Timetable |

</details>

Record 55 decrypts to the flag in plain text. Since every record only decrypts when its
predecessor's answers are correct, reaching a readable record 55 is itself the proof that
the whole chain was solved correctly.

## 4. Script

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/winter-protocol

- **Full solver:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

```bash
python3 solve_winter.py Winter_Protocol.txt      # in scripts/shared-chain-solver
```

It solves all 108 puzzles and prints the flag in about two and a half minutes. It needs `numpy`,
`z3-solver` and `g++`.

The `winter-protocol` folder has the original chain driver from the solve, with solvers for two
puzzle types only.

## 5. Flag

```
BYPASS_CTF{winter_protocol_ab5a310c75cfd31b3c68c296e79018fb}
```
