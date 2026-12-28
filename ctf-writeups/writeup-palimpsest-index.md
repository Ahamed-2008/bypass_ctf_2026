---
title: "Palimpsest Index"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: forensics
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy (Claude-assisted)"
---

# Palimpsest Index

## Summary

A custom disk-image format (`Palimpsest_Index.img`) stores a hash-linked chain of
records across two time-skewed "media". Reconstruct the one valid chain using the
`prev` links (SHA-256 alone is ambiguous), XOR-decode the paired fragments, and zlib
the result to recover the dispatch string. Thousands of `PLX4` sectors and
marker-less sectors are decoys.

## Solution

### Step 1: Parse the sector format and separate real records

The image is a sequence of 512-byte sectors; the header documents three record types
and their layout. Each record is followed by its **CRC32**, which cleanly separates
intact records from corrupted ones. Clock records give fixed medium offsets (medium 0
= +7876 ticks, medium 1 = +3379), with a few planted outliers to ignore.

### Step 2: Walk the hash chain and decode payloads

There are 24 sequence numbers, each with 5 candidate index entries. All 120 pass
their SHA-256 check, so the hash does **not** disambiguate — the `prev` links do:
exactly one candidate per step continues the chain, giving a single path seq 0 → 22.
For each entry, take the two 16-byte fragments (one per medium) nearest its
clock-corrected time, XOR with the previous digest, and collect the 3 data records
(the 20 "notation" records are filler). Concatenate in order and `zlib`-decompress:

```
DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659
```

### Step 3: Wrap as the flag

The image carries no check value for the wrapper, but the `BYPASS_CTF{DISPATCH-…}`
form (matching the event's Palimpsest convention) was accepted. The 2,958 `PLX4`
sectors, 1,202 marker-less sectors, and 48 bad-CRC fragments are all decoys.

> Original scripts: `parse.py`, `chain.py`, `tree.py` in the session scratch dir.

## Flag

```
BYPASS_CTF{DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659}
```
