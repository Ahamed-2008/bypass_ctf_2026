---
title: "Boston Ash Archive"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: forensics
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Boston Ash Archive

## 1. Problem

**Boston Ash Archive**

## 2. Logic — how to find the weakness

A `Boston_Ash_Archive.sqlite` file is given, but it will not open as a normal database —
it has been damaged on purpose. Two layers of damage are in play: the file's outer
storage stripes are corrupted, and the write-ahead log (WAL) journal attached to it is
damaged as well.

Opening it in a hex view rather than a SQLite client is what shows this. The page
structure is recognisable but broken, and there is a WAL with frames that a normal
`sqlite3` would refuse to replay. That is the hint: the real content is not in the main
pages as they stand, it is in the journal, and it only becomes reachable after the
storage layer is repaired enough for the journal replay to make sense. A SHA-256 value
stored in the archive gives a way to confirm the repair is correct once something is
extracted.

## 3. Attack method

The recovery runs in four stages, one script each. Each stage is checked against a stored
CRC32 or SHA-256 before the next one starts.

1. **Storage stripes (`s1.py`).** Drop sectors with a bad CRC32. Use the probe tables to
   recover the address map, the field value for each stripe, and the bus permutation and mask.
   Any eight good stripes then rebuild a block, and the stored hash picks the right set. The
   joined blocks inflate to an inner database.
2. **Damaged journal (`s2.py`).** Follow each page's XOR deltas back to its base version, keep
   the version whose hash matches the page map, and put the pages in order. This gives a second
   inner database.
3. **Fragment catalogue (`s3.py`).** Each catalogue object is damaged in its own way, such as
   torn bytes, missing stripes or scrambled sectors. Repair each one to a 192-byte record with
   a valid CRC32, follow the links between records, and XOR their shares into a token. The
   token decrypts the `sealed_evidence` blob from the original file.
4. **Record archive (`s4.py`).** The decrypted evidence is one more database. Its journal
   chain yields a dispatch that opens the first archive record. Each later record is keyed by
   the answers to the ones before it.

Records 1 to 19 each hold two puzzles, and record 20 is the flag. Record `n` is

```
zlib( ciphertext XOR SHAKE256("BI" || uint32be(n) || previous answers joined by a newline) )
```

so it only decompresses if both earlier answers are exactly right. Three that show the range:

- **Fragment Pool (1)** gives shuffled pieces of data frames. Drop pieces with a bad CRC32, rebuild
  the frames, then follow each frame's parent digest back from the trusted final one.
- **Scarred Inscription (3)** gives nine damaged copies of each text, every copy with one wrong
  character and one inserted or deleted. The original is the text within edit distance two of all
  nine that also matches the CRC32. This is the slow one, at about 90 s.
- **Drifted Public Clocks (12)** hides each clock's quadratic drift among false tie points. Fitting
  random subsets and keeping the curve that most points agree with rejects the false ones.

<details>
<summary>All 38 puzzles, layer by layer</summary>

| Layer | First puzzle | Second puzzle |
|---|---|---|
| 1 | Phase Mesh | Fragment Pool |
| 2 | Causal Order | Twofold Inventory |
| 3 | Scarred Inscription | Lane Permutation |
| 4 | Perspective Survey | Unglossed Register |
| 5 | Red Dispatch: Shared Rig | Trellis Echo |
| 6 | Fragmented Seating | Hidden Dendrite |
| 7 | Affine Transport | Composite Register |
| 8 | Sheared Codebook | Binary Lattice |
| 9 | Archive of Echoes: Broken Directory | Factory Interlock |
| 10 | Directory Rollback | Redundant Delta Log |
| 11 | Circular Bloom: Repeated Islands | Sequence Alignment |
| 12 | Drifted Public Clocks | Residue Chronicle |
| 13 | Differential Stream | Adjacent Powers |
| 14 | Sable Grammar: Fractured Dialects | Numbered Shares |
| 15 | Carved Record Trail | Anonymous Erasure Rows |
| 16 | Masked Parity Volume | Drift Register |
| 17 | Rational Refraction | Sealed Cargo |
| 18 | Unwritten Parities | Textile Codec |
| 19 | Fractional Press | Stripe Morgue |

</details>

Record 20 opens as the flag, "cinders cannot bury truth" in leetspeak, which fits the
challenge's fire-and-ash story.

## 4. Script

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/boston-ash-archive

- **Record solvers:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

Save the challenge file as `a.db` in the `boston-ash-archive` folder and run the four stages
there. `s3.py` writes `d.db`, which the record solver then takes to the flag:

```bash
python3 s1.py && python3 s2.py && python3 s3.py && python3 s4.py
cd ../shared-chain-solver && python3 solve_boston.py ../boston-ash-archive/d.db
```

This needs `numpy` and `z3-solver`, and takes about two minutes. The `records/` folder has the
original one-off scripts from the solve. Some of them are unfinished and are kept for reference.

## 5. Flag

```
BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}
```
