---
title: "Boston Ash Archive"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: forensics
difficulty: medium
points: 150
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Boston Ash Archive

## 1. Problem

**Boston Ash Archive** (single file: `Boston_Ash_Archive.sqlite`)

We did not keep a copy of the prompt. The file states its own rules at every layer.

## 2. Logic — how to find the weakness

The file opens as a normal SQLite database, but its tables hold no readable data. They describe a
**damaged disk**:

| Table | Rows | Contents |
|---|---|---|
| `volume` | 1 | The rules, in JSON |
| `sectors` | 2,520 | 128-byte sectors, each with a CRC32 |
| `stripe_hash` | 234 | The SHA-256 of each stripe once it is repaired |
| `address_probe` | 27 | Known pairs of logical and physical address, six of them false |
| `field_probe` | 96 | Test values for each disk, ten of them false |
| `bus_probe` | 45 | Test words showing how bytes are shuffled on the way to the disk |
| `sealed_evidence` | 1 | An encrypted blob, used later |

The `volume` row says how the disk was built: every stripe is spread over 12 disks, and **any 8 of
them are enough** to rebuild it. That is the same idea as RAID or Reed-Solomon.

So nothing here is secret. Each layer publishes its rules, some worked examples and a hash of the
right result, and then adds a **counted number of false rows**. That is the weakness: the true rule is
the one that all but the stated number of rows agree on, and the hash confirms it.

Repairing this disk gives another damaged database, and that one gives another. There are four stages
before the puzzles start:

```text
damaged disk -> damaged journal -> damaged file catalogue -> encrypted records -> flag
```

## 3. Attack method

**Stage 1 — the disk (`s1.py`).**

1. Drop sectors with a bad CRC32. This removes 180 of the 2,520.
2. Recover the address rule `tag = a·stripe + b mod 65521`. Try the line through every pair of
   probes and keep the one most probes agree with: `a = 52780`, `b = 49756`, matching 21 of 27.
3. Recover each disk's evaluation point `x`. The probe with power `j` should be `x^j` in GF(256), so
   try all 255 values. The right one matches 5 to 8 of the 8 probes, and the next best only 2 or 3.
4. Recover the byte shuffle. For each output position, the right input position gives the same XOR mask
   in almost every example: at least 43 of 45, against 4 or fewer for a wrong position.
5. Rebuild each stripe from any 8 good disks by solving 8 equations in GF(256). Where a disk has two
   versions of a sector, try both and keep the one that matches `stripe_hash`.

All 234 stripes come back. Joined in order and inflated, they give a 286,720-byte database whose
SHA-256 matches the one in `volume`.

**Stage 2 — the journal (`s2.py`).** This database has 116 pages, saved as a history of edits: 580
journal rows, 116 of which fail their CRC32. The first version of a page is stored whole, and each
later one as an XOR with the version before. `page_map` gives the hash of the version to trust.

1. Recover the page address rule the same way as before: `a = 12588`, `b = 26115`, matching 19 of 25.
2. For each page, start from the trusted hash, follow `parent` back to the first version, then apply
   the XORs forwards again. Check the hash at every step.
3. Put the 116 pages in order, trim to 44,473 bytes and inflate. The 131,072-byte result matches the
   stored SHA-256.

**Stage 3 — the catalogue (`s3.py`).** This database holds 32 broken objects in 1,593 fragments, each
damaged differently: torn bytes, missing stripes, dictionary compression, scrambled words, and so on.
Each repaired object is a small record with a CRC32, a link to the next object and a share of a key.
Following the links through all 32 and XORing the shares gives a token:

```text
45d7a76f213668f23547840b8f8f473bd12a51839ba4e7f2dcfa395645d51eb0
```

The token decrypts the `sealed_evidence` blob from the original file into a 159,744-byte database.

**Stage 4 — the records (`s4.py`).** The last database has a 40-row journal and the encrypted records.
Start from the `terminal` digest in its rules, follow each `parent` back to zero, and join the ten
payloads. That gives the first password:

```text
DISPATCH-7F28A63F4593D42F905D8196743FA30CE3D93266E8DAFF88
```

Records 1 to 19 each hold two puzzles, and record 20 is the flag. Record `n` is

```
zlib( ciphertext XOR SHAKE256("BI" || uint32be(n) || previous answers joined by a newline) )
```

"Previous answers" is the dispatch for record 1, and after that the two answers from the record before.

so it only decompresses if both earlier answers are exactly right. Three that show the range:

- **Fragment Pool (1)** gives shuffled pieces of data frames. Drop pieces with a bad CRC32, rebuild
  the frames, then follow each frame's parent digest back from the trusted final one.
- **Scarred Inscription (3)** gives nine damaged copies of each text, every copy with one wrong
  character and one inserted or deleted. The original is the text within edit distance two of all
  nine that also matches the CRC32. This is the slow one, at about 90 s.
- **Drifted Public Clocks (12)** hides each clock's quadratic drift among false tie points. Fitting
  random subsets and keeping the curve that most points agree with rejects the false ones.

The answers are cut short here. They are for checking your own run against a known good one.

<details>
<summary>All 38 puzzles, layer by layer</summary>

| Layer | First puzzle | Answer starts with | Second puzzle | Answer starts with |
|---|---|---|---|---|
| 1 | Phase Mesh | `196,256,44,209,172,1…` | Fragment Pool | `MZCEAVNKB84GWPL3CHV4…` |
| 2 | Causal Order | `REEUX4AB,CMPZYUG4,4U…` | Twofold Inventory | `M01,M02,M03,M08,M10,…` |
| 3 | Scarred Inscription | `9HZE7K4HL4BZQCBUH8NH…` | Lane Permutation | `ISCHJBNR7P5QQCEHXHWH…` |
| 4 | Perspective Survey | `6,1` | Unglossed Register | `K4EWFALMJG6LXMFCDTYF…` |
| 5 | Red Dispatch: Shared Rig | `C00:J00>J07\|C01:J03>…` | Trellis Echo | `9CZMNECDDYX7U4E3LE22…` |
| 6 | Fragmented Seating | `U3M26J,E3V776,9YVE2D…` | Hidden Dendrite | `7:L08,L24;23:L06,L26…` |
| 7 | Affine Transport | `QFS36G7NXFPLTUBWW5R4…` | Composite Register | `J6UVBVZG8LSKWXQAJXYW…` |
| 8 | Sheared Codebook | `BDHCM4LKFNEPZ9LK8YKR…` | Binary Lattice | `b267d,283f3,aa225,85…` |
| 9 | Archive of Echoes: Broken Directory | `UWN5FZ7BKA5UWFACZRH2…` | Factory Interlock | `29\|0,0,1,2,3,1,3,4,2…` |
| 10 | Directory Rollback | `b051a7519e9fff918052…` | Redundant Delta Log | `VKP6B5B8LP44CM924SQB…` |
| 11 | Circular Bloom: Repeated Islands | `GTTGCCATCATCCCATGCAT…` | Sequence Alignment | `125\|MMMIMMMMIMMMMMMM…` |
| 12 | Drifted Public Clocks | `35413,69040,43023,66…` | Residue Chronicle | `64362239047625338375…` |
| 13 | Differential Stream | `LTGCMIYGRQSAEOT6TYDK…` | Adjacent Powers | `1,25,5,16,29,10,2,11…` |
| 14 | Sable Grammar: Fractured Dialects | `moon-many-guards-see…` | Numbered Shares | `50992,27170,5897,154…` |
| 15 | Carved Record Trail | `URXSWD7RCA63RX245V64…` | Anonymous Erasure Rows | `7TC2DS7XC7PVRYMWBLS5…` |
| 16 | Masked Parity Volume | `5HSEJKKY7EM4MXWT9TNQ…` | Drift Register | `ZTFQMWWM8,WFRHK73L6,…` |
| 17 | Rational Refraction | `25479,48468,3099,511…` | Sealed Cargo | `6\|0;1,2;3,4,7;5,13;6…` |
| 18 | Unwritten Parities | `00110111110101111100…` | Textile Codec | `3BWG443CPP4SU36T2JR9…` |
| 19 | Fractional Press | `FMBUHW8M9D2XS38XUM9Y…` | Stripe Morgue | `YNYCR2UEHTFE3U99FD5H…` |

</details>

Record 20 opens as the flag, "cinders cannot bury truth" in leetspeak, which fits the
challenge's fire-and-ash story.

**Where it can go wrong.** A sector can pass its CRC32 and still be a planted alternative, so a good
CRC32 is not enough in stage 1. Only the stripe hash settles it.

## 4. Script

This is the last stage up to the first record. It needs `d.db` from `s3.py`:

```python
import collections, hashlib, json, sqlite3, struct, sys, zlib

db = sqlite3.connect(sys.argv[1])                       # d.db, written by s3.py
rules = json.loads(db.execute("select value from configuration").fetchone()[0])

# the dispatch: follow parent digests back from the trusted last frame
frames = {}
for seq, rev, parent, digest, payload, crc, _ in db.execute("select * from journal"):
    body = struct.pack(">HH", seq, rev) + bytes.fromhex(parent) + payload
    if zlib.crc32(payload) == crc and hashlib.sha256(body).hexdigest()[:32] == digest:
        frames[digest] = parent, payload
at, dispatch = rules["terminal"], b""
while at in frames:
    at, payload = frames[at]
    dispatch = payload + dispatch
print(dispatch.decode())

parts = collections.defaultdict(dict)
for n, part, _, payload, crc in db.execute("select * from archive"):
    if zlib.crc32(payload) == crc:
        parts[n][part] = payload

def open_record(n, previous):
    """previous = the dispatch for record 1, then both answers of record n-1 joined by a newline"""
    ct = b"".join(parts[n][p] for p in sorted(parts[n]))
    stream = hashlib.shake_256(b"BI" + n.to_bytes(4, "big") + previous).digest(len(ct))
    return zlib.decompress(bytes(a ^ b for a, b in zip(ct, stream)))

print(open_record(1, dispatch)[12:36])
```

It prints the dispatch, then the start of record 1, `{"record": "Phase Mesh",`.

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
