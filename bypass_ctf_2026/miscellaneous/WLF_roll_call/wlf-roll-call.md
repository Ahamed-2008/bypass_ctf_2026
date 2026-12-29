---
title: "WLF Roll Call"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: misc
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# WLF Roll Call

## 1. Problem

**WLF Roll Call**

## 2. Logic — how to find the weakness

A `WLF_Roll_Call.csv` file is given. It wraps two consecutive hash-chained puzzle layers around a final compressed archive.

There is no broken cipher in either layer. In the outer CSV (`register 0`), `district 1` (`C01`) is unencrypted and starts a 35-puzzle chain (`sealed 2` through `36`):

```text
key          = SHA256(compact_ascii_json(previous_result))
stream_block = BLAKE2b(data=nonce || uint32be(counter), key=key, digest_size=32)
plaintext    = ciphertext XOR stream_blocks
```

Each outer record includes a `digest` field with the expected SHA-256 of the plaintext, so every answer is verified immediately before decrypting the next page. Page `36` decrypts to a 64-character ASCII archive token.

Using `archive 0`, the `archive_data` rows `0`–`6` are concatenated, base64-decoded, and restored with:

```text
key       = SHA256(ASCII(token))
keystream = HMAC-SHA256(key, nonce || uint32be(0)) || HMAC-SHA256(key, nonce || uint32be(1)) || ...
inner_csv = zlib_inflate(ciphertext XOR keystream)
```

That yields a 315,421-byte inner CSV (`WLF Roll Call.csv`, SHA-256 `1b62c5723efbe7348f21d23a2250474c903d23918d25b2bb03fe9fca263f24bf`). Its `control 0` row describes the second chain (`domain: "WC"`, `count: 19`), where an opening 9×9 Sudoku (`grid 0`–`8`) paired with 57 `glyph` lookups produces the initial dispatch string. From there, each sequence `1`–`18` contains two records whose canonical answers—joined by `\n` with no trailing newline—unlock sequence `n + 1`:

```text
keystream = SHAKE256("WC" || uint32be(sequence) || UTF-8(previous))
plaintext = zlib_inflate(base64_decode(archive_parts) XOR keystream)
```

As with the outer layer, there is zero slack: a single wrong tie-break, off-by-one coordinate, or rounding mismatch breaks the keystream and turns the next sequence into garbage. Solving sequence `18` decrypts sequence `19` directly to the flag.

## 3. Attack method

First, walk the outer chain (`C01`–`C35`) with a small helper (`chain.py`) that formats each result as compact ASCII JSON, hashes it with SHA-256, derives the BLAKE2b keystream, and checks the next page's SHA-256 digest:

- **Outer layer (`C01`–`C35`):** 35 classic logic and constraint-satisfaction puzzles—6×6 Skyscrapers (`C01`), 6×6 Futoshiki (`C02`), 8×8 Binairo (`C03`), 8×8 Star Battle (`C04`), 8×8 Shikaku (`C05`), 7×7 Minesweeper (`C06`), 7×7 Tents and Trees (`C07`), 18-person Knights and Knaves (`C08`), 9-digit mastermind permutation (`C09`), base-8 cryptarithmetic (`C10`), 6×6 cross-file identifier square (`C11`), 7×7 Battleships (`C12`), 4×4 Hashiwokakero (`C13`), 7×7 Mirror Survey (`C14`), 6×6 Kakuro (`C15`), 5×5 Slitherlink (`C16`), 11-Queens with blocked cells (`C17`), 6×7 Dominosa (`C18`), 5×5 Hidato (`C19`), 5×5 KenKen (`C20`), 7-person paired permutations (`C21`), mod-5 shift-color system (`C22`), 9×9 Diagonal Sudoku (`C23`), 8×8 Nonogram (`C24`), 5×5 Kropki (`C25`), 6×6 pair-sum Latin square (`C26`), interlocking attribute bijections (`C27`), 5×5 three-color mosaic (`C28`), 8-resident topological rank (`C29`), 5×5 Akari (`C30`), 5×5 Hitori (`C31`), 8-element subset-sum permutation (`C32`), 5×5 Fill-a-Pix (`C33`), 8-identity difference offsets (`C34`), and 7-bit parity equations (`C35`).

Page `36` decrypts to `f100ed2f81cdd4ee66b0ff44fa386ae2e4d5b94ae5de6074bc848ed94c0e2ba3`. Decrypting `archive_data` rows `0`–`6` with nonce `7cb3d697e41ee27af82521b82f991761` restores the inner CSV cleanly with matching size and SHA-256.

In the inner CSV, solving the opening 9×9 Sudoku and reading the 57 `glyph` mappings in numeric order recovers the initial dispatch string:

```text
DISPATCH-401A2A1E84018525306FDEF2CA79570BDF68DC09BB695500
```

<details>
<summary>All 36 puzzles, layer by layer</summary>

| Layer | First puzzle | Second puzzle |
|---|---|---|
| 1 | State Bus | Scarred Inscription |
| 2 | Sealed Cargo | Cipher Cages |
| 3 | Fragmented Seating | Single-Pass Itinerary |
| 4 | Walking Survey | Blackout Timetable |
| 5 | Twofold Inventory | Alias Notebooks |
| 6 | Interference Spectrum | Balanced Severance |
| 7 | Factory Interlock | Matching Vault |
| 8 | Ivory Mosaic: Missing Runs | Mosaic of Salt: Damaged Tesserae |
| 9 | Copper Ledger: Split Settlement | Threefold Budget |
| 10 | Unglossed Register | Drift Register |
| 11 | Cold Constellation: Twin Plates | Sable Grammar: Fractured Dialects |
| 12 | Mutual Preference | Causal Order |
| 13 | Locked Circuit: Clockwork Labyrinth | Red Dispatch: Shared Rig |
| 14 | Hidden Dendrite | Meridian Ash: Broken Datum |
| 15 | Adjacent Powers | Anisotropic Survey |
| 16 | Reservoir Relay | Coupled Placement |
| 17 | Polyform Foundry | Weighted Syntax |
| 18 | Relative Datum | Sequence Alignment |

</details>

A second helper (`wc_chain.py`) handles the SHAKE256 XOR + zlib decompression for each sequence `1`–`19`. The 18 sequences (36 records total) group cleanly into three problem families:

- **Routing, scheduling & combinatorial optimization:** Sealed Cargo 15-item bin packing with incompatibilities (seq 2), Single-Pass Itinerary precedence-constrained Held-Karp DP (seq 3), Blackout Timetable gate-schedule inference and multi-budget Dijkstra (seq 4), Twofold Inventory 2-D meet-in-the-middle (seq 5), Interference Spectrum cost-minimizing 4-coloring and Balanced Severance 22-vertex bisection via NumPy (seq 6), Factory Interlock 5×3 job-shop scheduling (seq 7), Threefold Budget 3-D knapsack MITM (seq 9), Clockwork Labyrinth shortest path with keys/doors/switches and Red Dispatch 7-crew shared-rig scheduling (seq 13), Reservoir Relay min-cost flow and Coupled Placement 11-instrument QAP (seq 16), Mutual Preference stable matching (seq 12), and Polyform Foundry exact cover (seq 17).
- **Grid, image, parsing & sequence reconstruction:** Scarred Inscription edit-distance consensus with CRC32 (seq 1), Cipher Cages 8×8 killer Latin square (seq 2), Fragmented Seating CSP (seq 3), Ivory Mosaic 24×24 damaged Nonogram DP solver and Mosaic of Salt 7×7 rotated PPM tile edge-matching (seq 8), Unglossed Register prefix-free lexicon inference (seq 10), Sable Grammar morphological/word-order parser (seq 11), Causal Order 24-event moment chronology with CRC32 (seq 12), Hidden Dendrite noisy ultrametric clustering (seq 14), Weighted Syntax CYK parsing (seq 17), and Needleman-Wunsch Sequence Alignment with lexicographic tie-breaking (seq 18).
- **Inverse modeling, state recovery & noisy geometry:** State Bus Mealy machine inversion (seq 1), Walking Survey dihedral map alignment (seq 4), Alias Notebooks noisy signature matching (seq 5), Matching Vault 5-D signed-permutation recovery (seq 7), Copper Ledger clock-offset and split-settlement reconciliation (seq 9), Drift Register piecewise-linear clock calibration (seq 10), Cold Constellation 2-D astrometric plate solve (seq 11), Meridian Ash 2-D multi-frame datum and beacon trilateration (seq 14), Adjacent Powers single-cycle permutation inversion and Anisotropic Survey landmark matching (seq 15), and Relative Datum 3-D frame-graph and beacon trilateration (seq 18).

All 36 inner records solved cleanly in Python (with NumPy vectorization on the larger search spaces such as Balanced Severance, Threefold Budget, and Mosaic of Salt), and feeding sequence `18`'s canonical answers into sequence `19` inflated directly to the flag.

## 4. Script

The chain helpers and intermediate solvers used during the solve are organized as:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/wlf-roll-call

- **Inner chain:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

```bash
python3 solve_outer.py WLF_Roll_Call.csv      # in scripts/wlf-roll-call: C01-C35 and the token
python3 solve_wlf.py WLF_Roll_Call.csv        # in scripts/shared-chain-solver: the flag
```

`solve_outer.py` has one short function per puzzle and takes a few seconds. `solve_wlf.py`
restores the inner archive, recovers the dispatch and solves the 36 records in about two minutes.
Both need `z3-solver`; the second also needs `numpy` and `g++`.

The original per-puzzle solvers were run inline and not saved, so these were written again after
the event and checked against the challenge file.

## 5. Flag

```text
BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}
```
