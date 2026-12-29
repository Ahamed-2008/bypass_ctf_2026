---
title: "Cordyceps Transmission"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: crypto
difficulty: insane
points: 150
flag_format: "BYPASS_CTF{...}"
author: "jasuskixd"
---

# Cordyceps Transmission

## 1. Problem

**Cordyceps Transmission** (single file: `Cordyceps_Transmission.dat`)

> *A terminal recovered from an abandoned Cordyceps research site contains fragments of a Firefly dispatch that never reached its destination. The communication channel suffered repeated failures, leaving damaged symbols and incomplete records throughout the transmission. The sender anticipated some of these failures and built protective measures into the dispatch. Enough of the original information may still survive to recover the report.*

## 2. Logic — how to find the weakness

The `.dat` is not one cipher but a **stack of three nested layers**, each wrapped in the next. Nothing is hidden by obscurity—every rule needed to decode and decrypt is printed in the file itself, including the SHA-256 or CRC32 that the next layer must match. The prompt maps onto the structure exactly:

- *"damaged symbols and incomplete records"* — the outer layer is a set of **error-correcting records**, and almost every stage below it carries a fixed, counted number of **deliberately corrupted rows**. The task is never "parse the data"; it is "decode the data while rejecting the lies."
- *"The sender anticipated some of these failures and built protective measures."* — the protective measures are the codes themselves plus the published hashes: every layer is **self-verifying**, so a wrong guess simply fails to inflate or fails its checksum.
- *"a Firefly dispatch that never reached its destination"* — the dispatch is the password to the innermost layer, which is a **key chain**. Each page is encrypted with a key derived from the previous answer, so the pages must be solved strictly in order.

The three layers and their rules:

```text
# Layer A — outer container (8-byte header, 11 ECC records, ciphertext)
token      = lowercase-hex of the 11 recovered record payloads, concatenated
key        = SHA256(token)                       # token is ASCII hex text
keystream  = HMAC-SHA256(key, nonce || uint32be(counter)), counter = 0,1,2,...
archive    = zlib_inflate( ciphertext XOR keystream )   -> check SHA-256   (109,567 bytes)
```

```text
# Layer B — inner dispatch (the archive's evaluation table)
dispatch   = Berlekamp-Welch over F257 of each 8-byte block   -> check CRC32
             (57 bytes, "DISPATCH-...")
```

```text
# Layer C — folio key chain (20 folios)
key_n      = SHAKE256( "SC" || uint32be(n) || previous_answer )
folio_n    = zlib_inflate( base64(body_n) XOR key_n )   -> check SHA-256
previous_answer for folio 1  = the recovered dispatch
previous_answer for folio n  = the two canonical answers of folio n-1, joined by LF
flag                         = plaintext of folio 20
```

The weakness is the same twofold one at every level. First, each answer has a **canonical string format** printed in its note and the next stage's hash is published, so every answer is self-verifying: a wrong answer fails to decrypt, a right one inflates cleanly. Second, the corruption is always **sparse and counted** (e.g. *"exactly five surviving evaluations are wrong"*, *"nine calibration entries are false"*). Sparse, counted errors in an overdetermined system mean error-correcting decode, random-subset fitting (RANSAC), or majority voting recovers the true model every time. There is no guessing anywhere in the stack.

## 3. Attack method

**Stage 1 — the outer container (11 error-correcting records).** Decode each record, rejecting its counted errors, then concatenate the payloads and hash the hex string to the archive key:

| # | Scheme | Decode method |
|---|---|---|
| 0 | Extended Hamming | Syndrome-correct one bit per word, strip parity |
| 1 | Binary BCH-like cyclic | Nearest codeword over the message space (carryless-multiply generator) |
| 2 | Binary Golay | Nearest codeword over the message space |
| 3 | Reed–Muller (first order) | Nearest codeword / Hadamard correlation |
| 4 | Unstructured binary linear | Enumerate codewords from the generator rows, take nearest |
| 5 | Convolutional | Viterbi decode |
| 6 | Prime-field evaluation (F257, deg ≤ 13) | Reed–Solomon via Berlekamp–Welch (5 wrong + erasures) |
| 7 | Quaternary majority (7× repeat, ≤ 2 changed) | Majority vote |
| 8 | Product parity tiles (4×4 + parity) | Row/column parity locates and flips the single error |
| 9 | Canonical prefix stream | Rebuild the canonical Huffman code, decode the bitstream |
| 10 | Punctured parity projection | Solve the parity equations for the unique byte |

The concatenated payloads, rendered as lowercase hex, are the archive token; `SHA256(token)` keys the HMAC stream that decrypts and inflates the **109,567-byte** inner archive (SHA-256 verified).

**Stage 2 — the inner dispatch.** The archive's `blocks` are an F257 evaluation table: every 8-byte block is a degree-≤7 polynomial (constant-first), each row is `(x, y)`, nulls are erased, and exactly five surviving evaluations are wrong. Berlekamp–Welch each block, concatenate the coefficients, trim to 57 bytes, and check CRC32:

```text
DISPATCH-A836A0D8EB07744711BE21F4D29E8EC2E191732CFEA89A7B
```

This dispatch is the seed that keys folio 1.

**Stage 3 — folios 1–19 (two cryptograms each).** Every folio decrypts to a JSON record holding **two** independent damaged experiments plus their evidence and exact canonical answer formats. Both answers, joined by LF, become the key for the next folio:

| Folio | Cryptogram | Technique |
|---|---|---|
| 1 | Projective Alphabet | RANSAC a fractional-linear (Möbius) map over F257 from 3-point subsets, reject 9 false cells, apply to targets |
| 1 | Interaction Ghost | RANSAC an integer affine model over every feature pair, keep the one pair giving integer coefficients and the counted bad rows |
| 2 | Unglossed Register | Backtracking prefix-code dictionary inference from glossed examples, decode the inscription, CRC32 check |
| 2 | Eight-Lane Stegogram | Correlate each output bit to recover the permutation + XOR mask, Hamming(7,4) decode |
| 3 | Binary Lattice | Noisy Gaussian elimination per output bit for the 20-bit GF(2) affine map, invert |
| 3 | Affine Transport | Brute the odd multiplier/bias of the byte-affine function, invert |
| 4 | Sheared Codebook | Vote the plane permutation + polarity from Hamming(7,4) training, descramble and syndrome-decode |
| 4 | Projection Calc | CP-SAT constraint solve over the 0–3 grid with trusted row/column totals and counted faulty projections |
| 5 | Exponent Ledger | Discrete log on the order-65536 base, invert each odd exponent mod 65536 |
| 5 | Rotated Bit Bus | Per-bit correlation recovers the 32-bit permutation + mask, reject one bad bit per probe, invert |
| 6 | Textile Codec | Invert the cyclic BWT without its primary index by trying all rotations, move-to-front decode, per-block CRC |
| 6 | Archive of Echoes: Broken Directory | Rebuild the two-revision RLE + XOR-chain frames, match block tags, order by CRC |
| 7 | Parity-Coupled Permutation | Noisy GF(2) solve for the per-output input bit + common parity + polarity, invert |
| 7 | Latent Channel | Viterbi shortest path over the transition/emission cost tables |
| 8 | Feedback Alphabet | Grid-search feedback coefficient and period, majority-vote the key, undo the stateful stream |
| 8 | Column Cipher | Recover the symbol bijection and positional permutation by block voting, invert |
| 9 | Prism Matrix | Vote the export permutation, RANSAC the six-channel linear map over the card's field, invert the chained capture |
| 9 | Root Register | Factor the monic degree-9 polynomial by scanning the field for its nine distinct roots |
| 10 | Anonymous Erasure Rows | Recover the per-lane x-permutation, Reed–Solomon interpolate each six-cell block from nine evaluations |
| 10 | Phase Mesh | Majority-vote node phases over two-hop paths, refine, flag the counted bad edges |
| 11 | Carry Cipher | Solve `a`, `b` from the stateful recurrence `y=a·x+b+S, S←3S+5x+y`, run it over the target |
| 11 | Field of Mirrors | Vote the lost modulus prime, fit the affine tag map, split the two mirrored polynomials from their sum and product (polynomial square root) |
| 12 | Broken Telegraph: Lost Codebook | Infer the canonical Huffman lengths with burst-flip repair over the candidate windows, decode, CRC |
| 12 | Extension Field Bus | Noisy Gaussian elimination over GF(2^8) (AES polynomial) for the affine map, invert |
| 13 | Residue Chronicle | Per-channel affine fit, CRT over prime subsets until the value falls under 2^150, matched by SHA-256 |
| 13 | Circular Multiplication | Solve the circulant (circular-convolution) kernel over F257, deconvolve, strip padding |
| 14 | Weighted Syntax | CYK minimum-cost parse over the weighted binary grammar, lexicographic tie-break |
| 14 | Unwritten Parities | GF(2) Gaussian elimination over the 63 missing cells from the parity equations, CRC |
| 15 | Triangular Function | Solve the triangular GF(2) system bit by bit, including the single AND term per bit, invert |
| 15 | Scarred Inscription | Enumerate single-substitution + indel candidates per copy, reconcile by CRC and edit-distance vote |
| 16 | Stripe Morgue | Group the anonymous RS shards by tag, Berlekamp–Welch each stripe, reassemble by header |
| 16 | Sequence Alignment | Minimum-cost edit alignment (M/D/I) by dynamic programming, read the operation path |
| 17 | Parity Cathedral: Twin Choirs | Recover sum and product from each unordered value pair, split the twin degree-7 polynomials, reject bad pairs |
| 17 | Fractional Press | Arithmetic decoding — walk the subdivided [0,1) interval in alphabet order using the supplied weights |
| 18 | Resonance Kernel | RANSAC the nine-tap filter + bias from newest-to-oldest stimuli, run it over the ring samples |
| 18 | Frozen Recurrence | Vote the common linear recurrence, forecast from the eleven seeds |
| 19 | Numbered Shares | Map the quadratic/cubic position fields back to x, RANSAC-interpolate the degree-11 share polynomial over the nine altered rows |
| 19 | Mixed Radix | Recover the export digit permutation by voting, reassemble the mixed-radix integer |

Every layer self-verifies against the next SHA-256 or CRC32, so there is no guessing anywhere in the stack. The two answers of folio 19 decrypt folio 20, whose plaintext is the literal flag.

> One internal check did not reconcile: in **folio 6** the Textile Codec's whole-archive hash did not match the block ordering used here, though every per-block CRC and the chain key both verified — so the recovered answer was canonical-correct and the flag is unaffected.

## 4. Script

This is stage 2 plus the function that opens each folio. It reads `layer1.bin`, the inner archive that
`d.py` writes in stage 1. In place of Berlekamp–Welch it tries random sets of eight points, which is
shorter and just as reliable here:

```python
import base64, hashlib, json, random, sys, zlib

archive = json.load(open(sys.argv[1]))                  # layer1.bin, written by d.py
rules = archive["configuration"]

def fit(points):
    """the degree-7 polynomial over F257 that all but five points agree on"""
    while True:
        rows = [[pow(x, k, 257) for k in range(8)] + [y] for x, y in random.sample(points, 8)]
        for i in range(8):
            j = next(j for j in range(i, 8) if rows[j][i])
            rows[i], rows[j] = rows[j], rows[i]
            inv = pow(rows[i][i], -1, 257)
            rows[i] = [v * inv % 257 for v in rows[i]]
            for j in range(8):
                if j != i:
                    f = rows[j][i]
                    rows[j] = [(v - f * w) % 257 for v, w in zip(rows[j], rows[i])]
        c = [r[-1] for r in rows]
        if sum(sum(k * pow(x, i, 257) for i, k in enumerate(c)) % 257 == y for x, y in points) == len(points) - 5:
            return bytes(c)

dispatch = b"".join(fit([p for p in block if p[1] is not None]) for block in archive["blocks"])[:rules["dispatch_bytes"]]
assert zlib.crc32(dispatch) == rules["dispatch_crc"]
print(dispatch.decode())

def open_folio(n, previous):
    """previous = the dispatch for folio 1, then both answers of folio n-1 joined by a newline"""
    ct = base64.b64decode(archive["archive"][n - 1])
    stream = hashlib.shake_256(b"SC" + n.to_bytes(4, "big") + previous).digest(len(ct))
    return zlib.decompress(bytes(a ^ b for a, b in zip(ct, stream)))

print([c["record"] for c in json.loads(open_folio(1, dispatch))["cryptograms"]])
```

```text
DISPATCH-A836A0D8EB07744711BE21F4D29E8EC2E191732CFEA89A7B
['Projective Alphabet', 'Interaction Ghost']
```

The solve is Python 3. Most of it is standard library only (`hashlib`, `hmac`, `zlib`, `struct`, `itertools`); two sub-puzzles pull in extras — `numpy` (folios 1 and 9) and OR-Tools CP-SAT (folio 4's projection grid).

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/cordyceps-transmission

```bash
DAT=Cordyceps_Transmission.dat ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{4_wh15p3r_5urv1v3d_7h3_5p0r35}
```
