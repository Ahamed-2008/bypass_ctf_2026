---
title: "Boston Ash Archive"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: forensics
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy (Claude-assisted)"
---

# Boston Ash Archive

## Summary

A deliberately damaged SQLite database (`Boston_Ash_Archive.sqlite`) with corrupted
storage layers and a damaged write-ahead journal. Repair the storage stripes, replay
the journal to surface a hidden evidence archive, and verify it against an embedded
SHA-256 to recover the flag.

## Solution

### Step 1: Repair the storage layers and replay the journal

The file's outer storage stripes are damaged. Repair the stripes in the original file
first, then replay the damaged journal (WAL) inside the repaired database. Replaying
the journal surfaces a hidden evidence archive embedded in the pages that the corrupted
outer layers were hiding.

### Step 2: Verify and read the flag

The extracted evidence archive's SHA-256 matches the value stored in the database,
confirming the recovery is exact. The flag reads as "cinders cannot bury truth" in
leetspeak, matching the challenge's fire/ash narrative.

> The method is disk/SQLite internals (page + WAL repair); the original repair scripts
> were in the session scratch dir and reference the challenge SQLite directly.

## Flag

```
BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}
```
