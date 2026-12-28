---
title: "Boston Ash Archive"
ctf: "BYPASS CTF 2025"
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

The repair is done at the raw page level. Fixing the corrupted storage stripes in the
file first makes the database structurally coherent again. Replaying the damaged WAL
journal against that repaired database then surfaces a hidden evidence archive that the
broken outer layers had been masking.

Extracting that evidence archive and hashing it gives a SHA-256 that matches the value
stored in the database, so the recovery is exact rather than a lucky partial read. The
recovered content holds the flag, which reads as "cinders cannot bury truth" in
leetspeak — fitting the challenge's fire-and-ash story.

## 4. Script

- **GitHub:** _(link to be added)_
- Path: `ctf-writeups/scripts/boston-ash-archive/` — `s1.py`–`s4.py` and `dump.py` do the
  page/stripe repair and WAL replay against the SQLite file, then extract and verify the
  hidden archive.

## 5. Flag

```
BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}
```
