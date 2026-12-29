---
title: "Palimpsest Index"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: forensics
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Palimpsest Index

## 1. Problem

**Palimpsest Index**

## 2. Logic — how to find the weakness

A `Palimpsest_Index.img` file is given. It is not a normal filesystem image — it is a
custom format made of 512-byte sectors, and its own header documents three record types
(clock, index and payload-fragment records) and how they fit together. Each record is
followed by its CRC32, so intact records can be told apart from corrupted ones from the
start.

Reading the index records shows the structure: there are 24 sequence numbers, and each
one has five candidate entries. All 120 candidates pass their SHA-256 check, so the hash
alone cannot pick the real entry at each step — that is the trap. What does pick them is
the `prev` link each entry carries: only one candidate per step continues the chain, so
there is a single valid path from sequence 0 to sequence 22. At sequence 23 all five candidates
link back to that path, but they all give the same dispatch, so the choice does not matter.

The clock records matter because each payload is split across two "media" that run on
offset clocks (medium 0 is 7876 ticks ahead of reference, medium 1 is 3379 ahead, with a
few planted outlier clock entries to ignore). The fragments for an entry have to be found
at the clock-corrected times, not the raw ones.

## 3. Attack method

Parsing the image by its type markers (`CLK2`, `HIX2`, `PLF2`) and keeping only
records whose trailing CRC32 checks out separates the real data from the noise. Walking
the index entries by `prev` link, rather than by hash, reconstructs the one true chain,
seq 0 → 22, plus any of the five entries at seq 23.

For each entry on that chain, the two 16-byte fragments nearest its clock-corrected time
(one per medium) are taken and XORed with the previous entry's digest. Most of what comes
out is "notation" filler; three of them are data records. Concatenating those three in
chain order and decompressing the result with zlib yields the dispatch string:

```
DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659
```

The image is padded with decoys to pull attention away from the chain: ~2,958 `PLX4`
sectors that reassemble into high-entropy files decrypting to nothing, ~1,202
marker-less random sectors, and 48 bad-CRC fragments that are just real fragments with
altered timestamps. None of them carry the flag — the decoded dispatch string is the
answer, wrapped in the event's `BYPASS_CTF{DISPATCH-…}` convention (which the checker
accepted).

## 4. Script

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/palimpsest-index

```bash
python3 parse.py Palimpsest_Index.img records.pkl   # keep records with a valid CRC32
python3 clocks.py records.pkl                       # recover the two clock offsets
python3 tree.py chain.py records.pkl                # walk the chain and print the dispatch
```

`chain.py` holds the recovered offsets as constants (`OFF`).

## 5. Flag

```
BYPASS_CTF{DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659}
```
