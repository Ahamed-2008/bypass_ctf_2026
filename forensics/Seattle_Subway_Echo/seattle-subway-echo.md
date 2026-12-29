---
title: "Seattle Subway Echo"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: forensics
difficulty: hard
points: 150
flag_format: "BYPASS_CTF{...}"
author: "jasuskixd"
---

# Seattle Subway Echo

## 1. Problem

**Seattle Subway Echo** (single file: `Seattle_Subway_Echo.wav`)

> Beneath the ruined streets of Seattle, a recording device captured overlapping sounds from a deserted subway passage. The tunnel carried each sound along several paths, leaving echoes that obscure the sources of the original transmission. A few isolated sounds were recorded before the interference began. The message itself remains buried in the recording, waiting for someone to recover its original form.

## 2. Logic — how to find the weakness

The WAV looks like ordinary 16 kHz stereo PCM, but walking its RIFF chunks shows two non-standard chunks after `data`:

```text
fmt  (16)   data (6272)   bCFG (3145)   bDAT (415936)
```

`bCFG` is plain JSON that spells out the whole channel model. The story's hints map straight onto it:

- *"overlapping sounds"* — two sources, two microphones (stereo).
- *"carried each sound along several paths, leaving echoes"* — an unknown causal 2×2 impulse response `H[d]` with delays up to 13 frames: `y[t] = Σ H[d]·x[t−d]`, exact integers, zero history.
- *"A few isolated sounds were recorded before the interference began"* — each of the 14 segments starts with two **calibration impulses** of amplitude 100 (source 0 at frame 0, source 1 at frame 20). Their responses are complete before the next impulse, so they hand us `H` directly.
- *"recover its original form"* — once `H` is known, deconvolution is exact: `H[0]` is invertible in every segment (determinant 21 or 31), so back-substitution recovers the sources sample by sample.

The readout rule is also given: at frames `40 + 4k` (14 pairs per segment) both restored sources are multiples of 70; `value/70 + 8` gives two nibbles (source 0 high). Concatenating the 14 segments gives a lowercase hex token. `bDAT` is encrypted with it:

```text
key    = SHA256(token)
stream = HMAC-SHA256(key, nonce || u32be counter) ...
plain  = zlib_inflate(bDAT XOR stream)   -> sha256 9df08e89...a62 ✓
```

That plaintext is **another WAV**, and the real challenge starts there. It carries an `ecOR` JSON chunk and an `ecAR` chunk of 19 length-prefixed ciphertexts:

- **Transport:** mono 8 kHz, 384-sample blocks, one tone in bins 12–19 plus one in bins 32–39. The first 32 blocks are a pilot spelling `A–Z2–7`; the rest is Base32 → `DISPATCH-056C3A5BCCB80AF4F448202B60023B0B7C2BD61C4EA6D1E6` (CRC `2144538797` ✓).
- **Chain:** record *i* is `zlib(ct XOR SHAKE256("EC" || u32be i || previous))`. `previous` is the dispatch for record 1, then the canonical answers of the previous record's puzzles joined by `\n`.
- Records 1–18 each decode to an `LNP3` container holding **two puzzles**. Record 19 is the flag.

So the weakness is not one trick: the designer published every model in plain text, and every puzzle ships with its own integrity check (CRC32 / SHA-256 / terminal CRC). You can verify each answer locally before moving on, so there is no guessing.

## 3. Attack method

**Layer 1 — de-echo the tunnel.** For each segment, read `H[d]` from the two isolated impulses (`H[d][i][j] = y[t_j + d][i] / 100`), then solve `x[t] = H[0]⁻¹ (y[t] − Σ_{d≥1} H[d]·x[t−d])` with exact fractions. Every readout value came out as a multiple of 70 in range, which confirms the model. Decrypting `bDAT` gave the inner WAV, and its SHA-256 matched.

**Layer 2 — the dispatch.** Run an FFT on each 384-sample block, take the strongest bin in 12–19 and in 32–39, learn the symbol map from the pilot, and decode the Base32 dispatch.

**Layer 3 — the 18 records.** Each puzzle is a small, self-contained "recover the hidden parameters despite planted errors" task. The recurring tool is **random-subset consensus**: solve exactly from a minimal sample and accept when the residual count equals the stated fault count.

| # | Puzzle A | Technique | Puzzle B | Technique |
|---|---|---|---|---|
| 1 | Rational Refraction | rational interpolation mod 65537, 12 bad points | Rotated Bit Bus | per-bit permutation + mask by vote |
| 2 | Prism Matrix | port permutation by vote, robust affine fit over GF(31), CBC-style unchain | Broken Telegraph | canonical Huffman, brute 4 lengths × 2 bursts, lane de-interleave |
| 3 | Resonance Kernel | robust 9-tap FIR fit, find rotation, invert filter | Fractional Press | exact arithmetic decoding with `Fraction` |
| 4 | Differential Phase | DFT phase per block, learn increment → dibit map | Unwritten Parities | GF(2) elimination for 63 unknown cells |
| 5 | Numbered Shares | recover x from position fields, robust deg-11 interpolation | State Echo | Mealy table from first emissions + next-state voting |
| 6 | Chirp Alphabet | chirp templates using actual length (79 samples) | Reordered Alphabet | permuted Base32 from examples, keep CRC-valid records |
| 7 | Lane Permutation | per-lane position + XOR mask by vote | Black Pendulum | vectorised brute force of x0/v0/d, then shift/gain/bias vote |
| 8 | Binary Lattice | robust GF(2) affine fit per output bit, invert | Textile Codec | MTF table from witnesses, RLE → MTF⁻¹ → BWT⁻¹ over all rows, CRC chain |
| 9 | Eight-Lane Stegogram | bit permutation by vote + Hamming(7,4) | Circular Multiplication | solve kernel over F257, deconvolve |
| 10 | Residue Chronicle | per-channel affine calib, CRT over C(24,5) exclusions | Field of Mirrors | find prime, robust sum/product polynomials, polynomial square root |
| 11 | Differential Stream | XOR-delta frames, parent-CRC chain | Quadrature Watermark | top-1/top-2 bin detection, pilot map |
| 12 | Frozen Recurrence | robust order-11 LFSR over GF(65537), forecast 32 | Phase Mesh | two-hop majority voting from the anchor, then refine |
| 13 | Column Cipher | position permutation by consistency, substitution | Quiet Carrier | pilot timing (3 samples/chip, +1 every 19th), sync search over offset × code, Hamming |
| 14 | Unglossed Register | constraint propagation over 2–4-letter splits | Trellis Echo | masks by agreement, hard-decision Viterbi |
| 15 | Carry Cipher | linear in (a, b, S₀), solve mod 257 | Sheared Codebook | serializer permutation/polarity by vote, plane tags → actual plane |
| 16 | Nonlinear Parity | degree-2 ANF (37 monomials) per bit over GF(2) | Interaction Ghost | 15 feature pairs × robust integer least-squares |
| 17 | Archive of Echoes | parse both header revisions, DFS genuine chain → SHA-256 | Parity Cathedral | same sum/product + polynomial square root as stage 10 |
| 18 | Scarred Inscription | median-string local search + CRC | Spectrum Card | clock factor 0.975, short 624 / long 702 samples, Goertzel pair detection |

A few traps worth naming:

- **Stage 6 (chirp):** the slope is normalised to the symbol's *actual* length, not the nominal 80. With N = 80 several slopes collide; with N = 79 all 32 are distinct.
- **Stage 8 (textile):** the archive SHA-256 is over the joined 66-character messages, not over the full blocks with their `NN|` prefix.
- **Stage 10/17 (mirrors):** an unordered pair `{f(x), g(x)}` gives you `f+g` and `f·g` cleanly. Fit those robustly, then `f−g = √((f+g)² − 4fg)` as a polynomial square root over the field.
- **Stage 13 (carrier):** only one of the two overlapping frames passes its CRC. That frame is the genuine one, so ignore the other.
- **Stage 15 (codebook):** the capture's plane order comes from `plane_tags`, not from the order in the list or a sorted order.

Feeding the stage-18 answers into record 19 decrypts straight to the flag.

## 4. Script

This is layer 1 in full: it removes the echoes, reads the token and writes the inner WAV
(`python3 deecho.py Seattle_Subway_Echo.wav`). It uses exact fractions, so there is no rounding:

```python
import hashlib, hmac, json, struct, sys, zlib
from fractions import Fraction as F

wav, chunks, pos = open(sys.argv[1], "rb").read(), {}, 12
while pos + 8 <= len(wav):
    size = struct.unpack("<I", wav[pos + 4:pos + 8])[0]
    chunks[wav[pos:pos + 4]] = wav[pos + 8:pos + 8 + size]
    pos += 8 + size + size % 2
rules = json.loads(chunks[b"bCFG"].rstrip(b"\0"))
heard = list(struct.iter_unpack("<hh", chunks[b"data"]))

token = b""
for seg in sorted(rules["capture"]["segments"], key=lambda s: s["segment"]):
    y = heard[seg["start_frame"]:seg["start_frame"] + seg["frames"]]
    shot = {src: (t, amp) for t, src, amp in seg["calibration_impulses"]}
    # H[d][i][j]: how loud source j is at microphone i after d frames
    H = [[[F(y[shot[j][0] + d][i], shot[j][1]) for j in (0, 1)] for i in (0, 1)] for d in range(14)]
    (a, b), (c, e) = H[0]
    det, x = a * e - b * c, []
    for t in range(len(y)):                             # remove known echoes, then undo H[0]
        r = [y[t][i] - sum(H[d][i][j] * x[t - d][j] for d in range(1, min(13, t) + 1) for j in (0, 1))
             for i in (0, 1)]
        x.append(((e * r[0] - b * r[1]) / det, (a * r[1] - c * r[0]) / det))
    for k in range(seg["symbol_pairs"]):
        hi, lo = (int(v / 70 + 8) for v in x[seg["readout_start"] + k * seg["symbol_stride"]])
        token += bytes([hi << 4 | lo])
token = token.hex().encode()

ct, info = chunks[b"bDAT"], rules["archive"]
key, nonce = hashlib.sha256(token).digest(), bytes.fromhex(info["nonce"])
stream = b"".join(hmac.digest(key, nonce + i.to_bytes(4, "big"), "sha256") for i in range(len(ct) // 32 + 1))
inner = zlib.decompress(bytes(p ^ q for p, q in zip(ct, stream)))
print("inner WAV matches:", hashlib.sha256(inner).hexdigest() == info["sha256"])
open("inner.wav", "wb").write(inner)
```

All solvers are Python 3 (stdlib + `numpy`), one file per stage:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/seattle-subway-echo

```bash
./solve_all.sh Seattle_Subway_Echo.wav
```

## 5. Flag

```text
BYPASS_CTF{7h3_w4ll5_wh15p3r_84ck}
```
