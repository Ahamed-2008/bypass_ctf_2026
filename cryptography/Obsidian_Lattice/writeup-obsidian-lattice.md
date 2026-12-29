---
title: "Obsidian Lattice"
ctf: "BYPASS CTF 2026-27"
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

**Opening layer (`c0.py`).** Two instruments each evaluate a pair of secret degree-9 polynomials
`f` and `g` modulo 65539, but only export `f+g` and `f·g`, and some readings are wrong.

1. The calibration rows give the affine mask on each export, by taking the line most rows fit.
2. Berlekamp-Welch decoding recovers `S = f+g` and `Q = f·g` despite the wrong readings.
3. `S² - 4Q = (f-g)²`, so a polynomial square root gives `f-g`, and then `f` and `g`.
4. The coefficients, packed as 16-bit values, hold a length, the data and a CRC32. Only one
   ordering passes the CRC32.

That gives the first key, a dispatch string:

```
DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B
```

**The chain.** Entry `n` is

```
zlib( ciphertext XOR SHAKE256("OL" || uint32be(n) || previous answers joined by a newline) )
```

The first key is the dispatch, and after that it is the two answers from the entry before.
There are 94 different puzzle types across 54 entries, so most of the work is one short solver
per type.

The entry worth calling out is number 29 (Signed Road Register), a map-ordering puzzle seeded with **false
distances** — some of the distances between points are deliberately wrong, so a naive
ordering fails. The fix is to treat it as a robust fit: sample subsets of the distance
constraints, solve the linear system each subset implies, and keep the ordering that the
largest number of constraints agree with (a RANSAC-style consensus that rejects the
planted bad distances). With the right ordering, entry 29's key is correct and the chain
continues.

<details>
<summary>All 108 puzzles, layer by layer</summary>

| Layer | First puzzle | Second puzzle |
|---|---|---|
| 1 | Differential Stream | Residue Chronicle |
| 2 | State Bus | Network Projection |
| 3 | Split Codeword | Adjacent Powers |
| 4 | Black Pendulum: Phantom Clock | Stripe Morgue |
| 5 | Transposed Bitplanes | Reversible Loom |
| 6 | Serpentine Film | Ivory Mosaic: Missing Runs |
| 7 | Subset Transcript | Overlapping Export |
| 8 | Glass Orchard: False Plates | Matching Vault |
| 9 | Composite Register | Resonance Kernel |
| 10 | State Echo | Orphan Recurrence |
| 11 | Column Cipher | Threefold Budget |
| 12 | Erased Stripes | Parity Cathedral: Twin Choirs |
| 13 | Calibration Film | Reservoir Relay |
| 14 | Projection Calc | Unglossed Register |
| 15 | Interaction Ghost | Frozen Recurrence |
| 16 | Archive of Echoes: Broken Directory | Rational Refraction |
| 17 | Interference Spectrum | Binary Lattice |
| 18 | Clockwork Oracle: Scrambled Register Bus | Balanced Severance |
| 19 | Congruence Matrix | Packed Oracle |
| 20 | Triangular Function | Carry Cipher |
| 21 | Prism Matrix | Composite-Ring Cipher |
| 22 | Polyform Foundry | Perspective Survey |
| 23 | Circular Multiplication | Weighted Syntax |
| 24 | Trellis Echo | Locked Circuit: Clockwork Labyrinth |
| 25 | Integer Lifts | Textile Codec |
| 26 | Parity-Coupled Permutation | Twofold Inventory |
| 27 | Sable Grammar: Fractured Dialects | Field of Mirrors |
| 28 | Exponent Ledger | Mosaic of Salt: Damaged Tesserae |
| 29 | Signed Road Register | Unwritten Parities |
| 30 | Phase Mesh | Hidden Dendrite |
| 31 | Feedback Cell | Feedback Alphabet |
| 32 | Circular Bloom: Repeated Islands | Affine Transport |
| 33 | Lane Permutation | Nonlinear Parity |
| 34 | Sequence Alignment | Numbered Shares |
| 35 | Ghost Instrument: Coupled Sensors | Sheared Codebook |
| 36 | Rotated Bit Bus | Latent Channel |
| 37 | Causal Order | Mixed Radix |
| 38 | Residue Mirror | Two Half-Rounds |
| 39 | Reordered Alphabet | Sparse Quadratic Instrument |
| 40 | Scarred Inscription | Cipher Cages |
| 41 | Drifted Public Clocks | Mutual Preference |
| 42 | Postfix Scriptorium | Coupled Placement |
| 43 | Extension Field Bus | Broken Telegraph: Lost Codebook |
| 44 | Serial Operators | Projective Alphabet |
| 45 | Fragmented Seating | Fracture Plane |
| 46 | Quiet Carrier: Overlapping Frames | Fractional Press |
| 47 | Root Register | Sealed Cargo |
| 48 | State Bus | Locked Circuit: Clockwork Labyrinth |
| 49 | Affine Transport | Drifted Public Clocks |
| 50 | Sheared Codebook | Orphan Recurrence |
| 51 | Matching Vault | Serial Operators |
| 52 | Sequence Alignment | Residue Mirror |
| 53 | Packed Oracle | Extension Field Bus |
| 54 | Mosaic of Salt: Damaged Tesserae | Stripe Morgue |

</details>

Entry 55 decrypts to the flag, and because every entry only opens when its predecessor's
answers are correct, a readable entry 55 confirms the whole chain.

## 4. Script

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/obsidian-lattice

- **Full solver:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

```bash
python3 solve_obsidian.py Obsidian_Lattice.json      # in scripts/shared-chain-solver
```

It recovers the dispatch, solves all 108 puzzles and prints the flag in about two minutes. It
needs `numpy`, `z3-solver` and `g++`.

The `obsidian-lattice` folder has the original opening script and puzzle library (`lib1.py` to
`lib3.py`), which the full solver reuses. `go.py` there covers only part of the chain.

## 5. Flag

```
BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}
```
