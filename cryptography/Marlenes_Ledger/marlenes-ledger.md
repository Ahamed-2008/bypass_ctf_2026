---
title: "Marlene's Ledger"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: crypto
difficulty: hard
points: TBD
flag_format: "BYPASS_CTF{...}"
author: "TBD"
---

# Marlene's Ledger

## 1. Problem

**Marlene's Ledger** (single file: `Marlenes_Ledger.json`)

> *A Firefly researcher left Marlene a notebook filled with field measurements and partially damaged mathematical records. Some observations are consistent while others seem to have been deliberately obscured. The last note was protected by the results of the earlier experiments, leaving its contents hidden after the laboratory was abandoned.*

## 2. Logic — how to find the weakness

The JSON has two halves: four `calibration` puzzles in plain sight, and a `notebook` of 24 encrypted pages. Nothing is hidden by obscurity—every rule needed to solve and decrypt is written in the file itself. The prompt maps onto the structure exactly:

- *"Some observations are consistent while others seem to have been deliberately obscured."* — almost every stage contains a fixed number of **deliberately corrupted rows**. The puzzle is never "solve the system"; it is "solve the system while rejecting the lies."
- *"The last note was protected by the results of the earlier experiments."* — the notebook is a **key chain**. Each page is encrypted with a key derived from the previous answer, so the pages must be solved strictly in order.

The notebook rule spells out the chain:

```text
key_n      = SHA256( UTF-8(previous_answer) || salt )
keystream  = HMAC-SHA256(key_n, uint16be(n) || uint32be(counter)), counter = 0,1,2,...
plaintext  = zlib_inflate( base64(body) XOR keystream )   -> check SHA-256
previous_answer for page 1  = the "native token"
previous_answer for page n  = the exact canonical answer string of note n-1
```

The native token is itself defined by the calibration half:

```text
token = SHA256( compact ASCII JSON array of the four calibration answers )
```

The weakness is twofold. First, every answer has a **canonical string format** printed in its note, and the next page's SHA-256 is published, so each answer is self-verifying: a wrong answer fails to inflate, a right one decrypts. Second, the corruption is always **sparse and counted** (e.g. *"exactly five y values wrong"*, *"nine corrupted outputs"*). Sparse, counted errors in an overdetermined system mean random-subset fitting (RANSAC) or majority voting recovers the true model every time.

## 3. Attack method

**Stage 1 — the four calibration records.** Solve each, then hash the answers into the native token:

| Record | Method | Answer |
|---|---|---|
| Linear register (F257, 6→4) | Gaussian elimination per output row, erased cells dropped | 4×6 matrix |
| Damaged polynomial (F65537, deg ≤ 6, 5 corrupt) | Try 7-point subsets until 13 of 18 rows fit | coefficients + bad rows `[4,6,8,12,13]` |
| Residue seal (5 moduli) | Chinese remainder theorem | `12888184656` |
| Subset moments (choose 6 of 12, power sums 1–6 mod 257) | Brute force all C(12,6) = 924 subsets | `[0,1,2,3,10,11]` |

```text
token = f7ddea4dabbab952353ab272d44057c3f9c67275041c56f4ec23fd01524f3cc2
```

The token decrypts page 1. From there, each decrypted note describes one damaged experiment plus its evidence and the exact canonical answer format.

**Stage 2 — notes 1–23.** Each answer is fed straight back in as the key for the next page:

| Note | Experiment | Technique |
|---|---|---|
| 1 | Six-channel affine encoder over F31, permuted export bus, 9 corrupt samples | Undo permutation by label vote, RANSAC the affine map, invert the chained capture |
| 2 | Order-11 linear recurrence mod 65537, one false value per trace | RANSAC the coefficients, forecast 32 terms |
| 3 | 20-bit affine map over GF(2), sparse bit flips | Walsh–Hadamard transform per output bit, invert |
| 4 | Lost modulus register, affine tag relabelling, two mirrored polynomials | Vote the prime, fit tags, split polynomials from sum and product |
| 5 | Phase mesh, hundreds of altered edges | Majority vote over two-hop paths, refine |
| 6 | Modular clock bank (24 primes), 5 false channels | Per-channel affine fit, CRT over subsets until the value fits under 2^150 |
| 7 | Weighted binary grammar | CYK minimum-cost parse, lexicographic tie-break |
| 8 | Triangular quadratic map over GF(2) | Per-bit linear solve on monomials, invert bit by bit |
| 9 | 15-of-34 subset matching two weighted sums | Meet in the middle (2^17 per half) |
| 10 | Periodic additive stream mod 251 with feedback | Grid search over feedback and period, vote the key |
| 11 | Two-round 4-bit Feistel | Rebuild F and G tables, run backwards |
| 12 | Five unknowns, linear congruences, 3 false rows per prime | RANSAC per prime, then CRT |
| 13 | Stateful affine stream over F257 | Solve `a`, brute-force `b`, check the state recurrence |
| 14 | Monic degree-9 polynomial, 5 false samples | RANSAC interpolation, root scan |
| 15 | Affine map over GF(2^8) (AES polynomial) | RANSAC per output, invert |
| 16 | Order-9 recurrence over F257, 4 of 15 streams false | Vote coefficients, run the target backwards 96 steps |
| 17 | Prefix-free inscription code with no dictionary | Backtracking dictionary inference, CRC32 check |
| 18 | Integer affine model with one pairwise interaction | RANSAC over every feature pair, keep small coefficients |
| 19 | 13×13 image from parity equations | GF(2) Gaussian elimination, enumerate free cells, CRC32 check |
| 20 | Per-channel exponentiation mod 65537 | Discrete logs, invert odd exponents mod 65536 |
| 21 | Per-prime roots tagged by quadratic and cubic | Filter roots per prime, CRT, match SHA-256 |
| 22 | Exact monic degree-9 polynomial | Root scan |
| 23 | Bit permutation plus a common parity bit | Correlate to recover the permutation, solve the parity, invert |

Every answer self-verifies against the next page's SHA-256, so there is no guessing anywhere in the chain. The answer to note 23 decrypts page 24, whose plaintext is the literal flag.

## 4. Script

Every page is opened by the same function. This shows both ends of the chain, page 1 from the token and
page 24 from the last answer (`python3 open_page.py Marlenes_Ledger.json`):

```python
import base64, hashlib, hmac, json, struct, sys, zlib

book = json.load(open(sys.argv[1]))["notebook"]

def open_page(n, previous):
    """raises if the previous answer is wrong"""
    page = book["pages"][n - 1]
    key = hashlib.sha256(previous.encode() + bytes.fromhex(book["salt"])).digest()
    body = base64.b64decode(page["body"])
    stream = b"".join(hmac.digest(key, struct.pack(">HI", n, i), "sha256") for i in range(len(body) // 32 + 1))
    plain = zlib.decompress(bytes(a ^ b for a, b in zip(body, stream)))
    assert hashlib.sha256(plain).hexdigest() == page["sha256"]
    return plain.decode()

token = "f7ddea4dabbab952353ab272d44057c3f9c67275041c56f4ec23fd01524f3cc2"
print(json.loads(open_page(1, token))["description"][:60])
print(open_page(24, "KRKP5X477YEB2SWGB23BYDUQUNY4TSU5RATZ6J5AZKXCDW4M"))      # the answer to note 23
```

The full solve is Python 3 (standard library, plus `numpy` for note 3) and reproduces the flag from the raw JSON in about 6 seconds:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/marlenes-ledger-scripts

```bash
LEDGER=Marlenes_Ledger.json ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{m3rcy_w45_n3v3r_4_num83r}
```
