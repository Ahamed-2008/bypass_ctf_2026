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

**Palimpsest Index** (single file: `Palimpsest_Index.img`, challenge author: jasuskixd)

> *A recovered FEDRA archive holds the last surviving account of a quarantine zone's mysterious collapse.*

## 2. Logic — how to find the weakness

The image is 2,354,688 bytes, exactly 4,599 sectors of 512 bytes. No tool recognises it as a
filesystem, but the first sector starts with `PALM2` and then explains itself in plain text:

```text
512-byte sectors; big endian; trailing CRC32
CLK2 medium:u8 reference:u32 local:u32
HIX2 seq:u16 tick:u32 id:8 prev:32 sha256:32
PLF2 medium:u8 local:u32 fragment:16
digest=SHA256(seq|tick|id|prev|payload); payload=(A|B) XOR prev
D,index:u8,size:u8,data; N=notation; stream=zlib
```

A palimpsest is a page that has been scraped and written over, and the image works the same way: the
real records sit among much more junk. Counting the four-byte markers shows how much:

| Marker | Sectors | Contents | Use |
|---|---|---|---|
| `CLK2` | 30 | A reference time and a medium's own time | Gives each medium's clock error |
| `HIX2` | 120 | Index entries, 5 for each of 24 sequence numbers | **The chain** |
| `PLF2` | 288 | 16-byte payload fragments; 48 fail their CRC32 | Half a payload each |
| `PLX4` | 2,958 | Not in the header's list | Decoy |
| none | about 1,200 | Random bytes | Noise |

So the record formats are not the problem. There are two real obstacles:

- **Five entries per step.** All 120 entries have a good CRC32, a payload that matches their SHA-256,
  and a `prev` that points at the right entry before them. Checking an entry on its own, or against
  the step before, never rules any of them out.
- **Two wrong clocks.** An entry's fragments are found by time, but each medium's clock is off by a
  different amount, and some clock records are false.

The weakness is that a chain also has to be linked **from the next step**. All five entries at step
`n + 1` name the same digest as `prev`, and only one of the five entries at step `n` has that digest.
Reading backwards from the end therefore leaves no choice at all.

## 3. Attack method

**Step 1 — Keep the intact records.** Split the image into sectors, keep the three documented
markers, and check the CRC32 that follows each record. This leaves 30 clock records, 120 index entries
and 240 fragments.

**Step 2 — Correct the clocks.** For each clock record compute `local - reference`. Honest records
agree to within a few ticks and the false ones are scattered, so take the middle of the largest group:

| Medium | Offset | Records that agree |
|---|---|---|
| 0 | +7876 | 12 of 15 |
| 1 | +3379 | 12 of 15 |

**Step 3 — Rebuild a payload.** An entry with time `tick` has one fragment on each medium, near
`tick + offset`. Join the two, XOR with `prev`, and accept the pair whose SHA-256 matches the entry.
The header does not say which medium holds the first half, so try both orders.

**Step 4 — Walk the chain backwards.** Take any entry at sequence 23 and follow `prev` to the entry
with that digest, until `prev` is 32 zero bytes at sequence 0. The path from 0 to 22 is unique.
Nothing follows sequence 23, so its five entries cannot be told apart, but none of them adds to the
answer.

**Step 5 — Read the message.** On the true path, 20 of the 23 payloads start with `N` (notation) and
are ignored. The other three start with `D` and hold numbered pieces of one stream:

| Sequence | Piece | Size |
|---|---|---|
| 3 | 0 | 25 bytes |
| 9 | 1 | 25 bytes |
| 17 | 2 | 12 bytes |

Joined in order, the 62 bytes inflate with zlib to:

```text
DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659
```

The challenge asks for the flag in the usual wrapper, and this string inside `BYPASS_CTF{...}` was
accepted.

**Where it can go wrong.** Walking forwards and taking the first entry whose `prev` matches picks a
wrong entry sooner or later, because all five match. The 48 damaged fragments are the other trap: they
are real fragments with altered times, so skipping the CRC32 check brings them back in.

## 4. Script

This does the whole solve with the standard library (`python3 solve.py Palimpsest_Index.img`):

```python
import collections, hashlib, statistics, struct, sys, zlib

img = open(sys.argv[1], "rb").read()
SIZE = {b"CLK2": 13, b"HIX2": 82, b"PLF2": 25}          # record length before its CRC32
clocks, index, frags = collections.defaultdict(list), [], []
for i in range(0, len(img), 512):
    s = img[i:i + 512]
    n = SIZE.get(s[:4])
    if n is None or zlib.crc32(s[:n]) != int.from_bytes(s[n:n + 4], "big"):
        continue                                        # decoy, noise or damaged record
    if s[:4] == b"CLK2":
        medium, ref, local = struct.unpack(">BII", s[4:13])
        clocks[medium].append(local - ref)
    elif s[:4] == b"HIX2":
        index.append(struct.unpack(">HI8s32s32s", s[4:82]))   # seq, tick, id, prev, sha256
    else:
        frags.append(struct.unpack(">BI16s", s[4:25]))        # medium, local, fragment

# clock offset = middle of the largest group of agreeing records
offset = {}
for medium, ds in clocks.items():
    group = max(([d for d in ds if abs(d - c) <= 8] for c in ds), key=len)
    offset[medium] = round(statistics.median(group))
print("offsets", offset)

def payload(seq, tick, ident, prev, digest):
    near = [[f for m, t, f in frags if m == k and abs(t - tick - offset[k]) <= 8] for k in (0, 1)]
    for a in near[0]:
        for b in near[1]:
            for pair in (a + b, b + a):
                p = bytes(x ^ y for x, y in zip(pair, prev))
                if hashlib.sha256(struct.pack(">HI", seq, tick) + ident + prev + p).digest() == digest:
                    return p

# Many entries link back correctly, but only one per step is linked to by the next step.
# Start from any entry at the end and follow prev backwards: that path is the chain.
by_digest = {e[4]: e for e in index}
entry = next(e for e in index if e[0] == 23)
stream = b""
while entry[3] != bytes(32):                            # sequence 0 links to 32 zero bytes
    entry = by_digest[entry[3]]
    p = payload(*entry)
    if p[:1] == b"D":                                   # D, index, size, data
        print("data record at seq", entry[0])
        stream = p[3:3 + p[2]] + stream
print(zlib.decompress(stream).decode())
```

```text
offsets {1: 3379, 0: 7876}
data record at seq 17
data record at seq 9
data record at seq 3
DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659
```

The original scripts, split by stage, are in the repo:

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
