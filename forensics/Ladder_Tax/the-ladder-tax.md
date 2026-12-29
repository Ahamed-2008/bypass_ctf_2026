---
title: "The Ladder Tax"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: forensics
difficulty: TBD
points: TBD
flag_format: "BYPASS_CTF{...}"
author: "Jack Sparrow"
---

# The Ladder Tax

## 1. Problem

**The Ladder Tax** (single file: `The_Ladder_Tax.png`)

> Two exhausted survivors documented the least glamorous part of crossing a ruined city. A Firefly survey team kept the same image as a stack of faulty exposures, with a final route somewhere in the recording.

## 2. Logic — how to find the weakness

The file looks like an ordinary 960x960 meme, but it is 9.6 MB. The prompt explains why:

- *"kept the same image as a stack of faulty exposures"* — the PNG is an **animated PNG** with 129 frames. Each extra frame is a patch of the same picture with tiny red/blue shifts, so nothing shows by eye.
- *"with a final route somewhere in the recording"* — the frames rebuild a 43x43 grid, and the cheapest valid path across it is the decryption key.

The frame delays are labels, not timing:

| Frames | Patch size | Delay numerator | Role |
|---|---|---|---|
| 0 | 960x960 | 100 | Baseline image |
| 1–8 | 576x176 | 201–208, once each | Mixed exposures holding the instructions |
| 9–128 | 72x264 | 40 labels from 1–44, three copies each | Damaged views of the grid |

Labels `17`, `21`, `32` and `37` never appear. Those are the four lost views.

One trap: work on the original PNG. A re-encoded copy (such as a WebP made by a chat upload) keeps only the picture and loses every frame.

## 3. Attack method

First, confirm the APNG and list its frames:

```bash
file The_Ladder_Tax.png
exiftool The_Ladder_Tax.png
```

```text
Animated PNG image data, 960 x 960, 8-bit/color RGB, non-interlaced, 129 frames
```

**Step 1 — Read the instructions.** Subtract the baseline from frames 1–8. The red residuals are a Walsh-Hadamard mix of eight bit-planes, so only eight sign combinations give a clean two-level result. One of them is readable text:

```text
FIREFLY SURVEY / REGISTER 43
EIGHT ORTHOGONAL EXPOSURES / UNORDERED
XOR FOUR PLANES FOR EACH LDR0 AND LDR1
...
FOUR LOST VIEWS. ANCHORS IN FILTER LOG.
```

XOR four planes for each shard, then check the SHA-256 stored after it. `LDR0` and `LDR1` join into a JSON file with the full rules and an encrypted blob.

**Step 2 — Repair the views.** Each small frame is a 12x44 grid of bits: a header `a,b`, then 43 sums of 12 bits. Together the views are a discrete Radon transform mod 43.

- A majority vote over the three copies fixes most bins.
- Two bins per shuffled view disagree in all three copies, which leaves nine candidates per view.
- The m-th moment of a view is a polynomial of degree m in its slope. Labels 1–7 and 44 are trusted, so they fix those polynomials. Only one candidate and one slope then fit each remaining view.

```text
Missing slopes: 9, 17, 25, 36
```

**Step 3 — Rebuild the grid.** The "filter log" is the PNG scanline filter type (0–4) of every row in the baseline and frames 201–208. Read as base-5 digits, it gives 250 known cells. With those added, the linear system has full rank (1849), so the 43x43 grid is unique.

**Step 4 — Find the route.** Go from `[0,0]` to `[42,42]` moving right or down. Bit 4 or 5 of a cell allows a 3-cell ladder move. The route needs exactly 4 right ladders, 6 down ladders, 22 turns and a stamp sum of 5 mod 11. Dynamic programming over that state finds one optimum:

```text
Primary cost   : 237
Secondary cost : 31603
Optimal routes : 1
```

The SHA-256 of the route, written as compact JSON, keys an HMAC-SHA256 stream. The decrypted text matches its stored hash.

**Step 5 — Break the last lock.** The plaintext is one more puzzle, not the flag. It is a hidden number problem: 6 unknowns mod `2^61-1`, 36 samples with the low 37 bits cut off, and 2 false samples. The multipliers come from hashing `[i,[row,column,ladder],j]` for the first 36 route cells after the origin.

Written out, sample `i` says that `t_i0·z0 + ... + t_i5·z5 mod p` equals `q_i·2^37` plus an unknown
part below `2^37`. The left side always lies in a lattice, and the known part `q_i·2^37` is a point very
near it. Finding the closest lattice point gives back the lost bits.

Pick 20 random samples, reduce the lattice with LLL and round with Babai. If the subset avoids both false samples, the answer falls out. The second subset worked and matched 34 of 36 samples, exactly as expected with two outliers. That vector decrypts the flag, and its SHA-256 matches too.

## 4. Script

The same envelope is used three times: hash the last answer, build an HMAC-SHA256 stream, XOR, and check
the stored SHA-256. This is step 4, opening the text with the route:

```python
import hashlib, hmac, json

sealed = json.load(open("work/j.json"))["sealed"]
route = open("work/path.json", "rb").read()             # [[0,0,0],[1,0,0],...] with no spaces
key = hashlib.sha256(route).digest()
ct = bytes.fromhex(sealed["ciphertext"])
stream = b"".join(hmac.digest(key, i.to_bytes(4, "big"), "sha256") for i in range(len(ct) // 32 + 1))
plain = bytes(a ^ b for a, b in zip(ct, stream))
assert hashlib.sha256(plain).hexdigest() == sealed["sha256"]
print(plain.decode())
```

The solve is split into one script per stage.

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the-ladder-tax

Put `The_Ladder_Tax.png` next to the scripts. Needs `numpy`, `Pillow` and `g++`.

```bash
./run.sh
```

## 5. Flag

```text
BYPASS_CTF{gr4v17y_h45_n0_jur15d1c710n}
```
