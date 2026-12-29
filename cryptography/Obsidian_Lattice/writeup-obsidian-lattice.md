---
title: "Obsidian Lattice"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: crypto
difficulty: hard
points: 200
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Obsidian Lattice

## 1. Problem

**Obsidian Lattice** (single file: `Obsidian_Lattice.json`)

> *The Fireflies concealed the results of a failed expedition in the records of an isolated research facility. Years later, the archive has resurfaced.*

## 2. Logic — how to find the weakness

The JSON has two parts, which match the two halves of the prompt:

- *"the results of a failed expedition"* — readings from an instrument called `FC9`, some of them false.
  They hide the first password.
- *"the archive has resurfaced"* — 55 encrypted entries. Entry 55 is the flag.

| Field | Contents |
|---|---|
| `bench` | 18 tests `a, b, c, (a·b+c) mod p`, with `p` itself missing |
| `degree` | 9 |
| `streams` | Two sets of readings, each with 13 calibration rows and 44 samples |
| `packing` | How the recovered numbers turn into text |
| `archive.control` | The decryption rule for the entries |

Each stream hides two polynomials `f` and `g`. The instrument never shows them separately: every sample
gives only `f(x) + g(x)` and `f(x) · g(x)`, both disguised by a linear scale, and 7 samples of the 44
are false.

The weakness is that a sum and a product are enough to get both numbers back, just as they are for
the roots of a quadratic. And 44 samples are far more than the 10 needed for a degree-9 polynomial or
the 19 for their degree-18 product, so the false ones stand out.

After that, the archive has no secret of its own. Its rule is printed in `control`, and every entry is
locked with the answers to the two puzzles before it.

## 3. Attack method

**Stage 1 — the opening layer (`c0.py`).**

1. **The modulus.** Test primes against `bench`. Only `p = 65539` fits, matching 15 of the 18 tests.
2. **The scales.** Each calibration row pairs a true value with its disguised one. The line that most
   rows agree on is the scale. In stream 1, `x` uses `28084·x + 15766` (12 of 13 rows) and the readings
   use `5787·y + 29412` (11 of 13).
3. **The sum and product.** Fit `S = f+g` and `Q = f·g` through the good samples. `c0.py` uses
   Berlekamp-Welch decoding, and the script below uses random subsets. Both find 37 good and 7 false.
4. **The split.** Since `S² - 4Q = (f-g)²`, a polynomial square root gives `f-g`. Adding it to and
   subtracting it from `S` gives `2f` and `2g`.
5. **The text.** Write the coefficients as 16-bit numbers. They hold a length, the text and a CRC32,
   but the order of the four polynomials is not given. Of the 24 orders, one passes the CRC32.

The coefficients are visibly text: one polynomial starts `57, 17481, 21328`, which is the length 57
followed by `DISP`.

That gives the first key, a dispatch string:

```
DISPATCH-5A8F7C43DF5FAB6B4A1B5560EFD573BBFCB4A3488276062B
```

**Stage 2 — the chain.** Entry `n` is

```
zlib( ciphertext XOR SHAKE256("OL" || uint32be(n) || previous answers joined by a newline) )
```

The first key is the dispatch, and after that it is the two answers from the entry before.
There are 94 different puzzle types across 54 entries, so most of the work is one short solver
per type.

Entry 29 (Signed Road Register) shows the usual trap. It gives signed distances between pairs of stations
on one straight road and asks for the stations from west to east. **Exactly six** of the distances are
false, so using all of them gives contradictions. Work out the positions from a random subset, count how
many of the other distances disagree, and keep the positions that leave only six wrong.

Entry 5 has a different trap. Its second puzzle, Reversible Loom, has two answers that both pass every
check in the puzzle: both have rule `193`, but one
says the rows were rotated by 2 and the other by 45. Only the second one opens entry 6, so
when a puzzle leaves more than one candidate, try each on the next entry.

The answers are cut short here. They are for checking your own run against a known good one.

<details>
<summary>All 108 puzzles, layer by layer</summary>

| Layer | First puzzle | Answer starts with | Second puzzle | Answer starts with |
|---|---|---|---|---|
| 1 | Differential Stream | `I744ME4VZWTA7EN5YKIH…` | Residue Chronicle | `32399417116766054228…` |
| 2 | State Bus | `01100002032303101131…` | Network Projection | `V00>V01,V00>V21,V00>…` |
| 3 | Split Codeword | `18,22,48,76,134,147,…` | Adjacent Powers | `8,11,14,30,20,6,5,35…` |
| 4 | Black Pendulum: Phantom Clock | `142,-27,31,248,-1,2,…` | Stripe Morgue | `38ETP3MUXH4XLQEFCWSA…` |
| 5 | Transposed Bitplanes | `XVGJTRJ2GLFRBVV6RRVY…` | Reversible Loom | `193,45,6514376908721…` |
| 6 | Serpentine Film | `WYMGLKSMD4M2AA7OQTWB…` | Ivory Mosaic: Missing Runs | `11101111100001001100…` |
| 7 | Subset Transcript | `1,4,5,8,10,11,15,16,…` | Overlapping Export | `172,168,230,94,234,9…` |
| 8 | Glass Orchard: False Plates | `GMAGXGDQ3ZWGZ7MDXDRW…` | Matching Vault | `43ZYLST:NNT8DE5,5H68…` |
| 9 | Composite Register | `SKAJQGFP6JQVHD37Y6N2…` | Resonance Kernel | `4AS5URQN8WQR254MVHQZ…` |
| 10 | State Echo | `ABBBADAAABCBBBBBAACC…` | Orphan Recurrence | `137,19,225,45,1,224,…` |
| 11 | Column Cipher | `ABRULKGYGKY2UU69NGQJ…` | Threefold Budget | `1353\|B05,B09,B10,B11…` |
| 12 | Erased Stripes | `5IHNGKPWBOI3GDS6TX6I…` | Parity Cathedral: Twin Choirs | `36757,43105,37882,58…` |
| 13 | Calibration Film | `NPU35GXI6FBMQCIXATQY…` | Reservoir Relay | `173630727\|P001:1,P00…` |
| 14 | Projection Calc | `22220111012312220330…` | Unglossed Register | `RRJP3329RZ5HQMFABN6H…` |
| 15 | Interaction Ghost | `3,4\|0,-7,2,-3,8,4,13…` | Frozen Recurrence | `6763,58937,17719,269…` |
| 16 | Archive of Echoes: Broken Directory | `RBTRYPENLP95LNTBG46U…` | Rational Refraction | `56830,21713,38386,55…` |
| 17 | Interference Spectrum | `770\|2002013333331222…` | Binary Lattice | `a0e57,eb718,1312b,2a…` |
| 18 | Clockwork Oracle: Scrambled Register Bus | `0a926255698bdd477afb…` | Balanced Severance | `1343\|0,1,2,4,6,10,11…` |
| 19 | Congruence Matrix | `37803487,571141020,6…` | Packed Oracle | `88911501e835de794b20…` |
| 20 | Triangular Function | `M79KV7NACQE5XUF6VLEV…` | Carry Cipher | `JVK3AUY6YM3S3376DQ8K…` |
| 21 | Prism Matrix | `SPSARFWYMW63GSB3DTOU…` | Composite-Ring Cipher | `V7JMAYKGYFDSZVC5W7GG…` |
| 22 | Polyform Foundry | `3MDUL:3.2,2.3,3.3,3.…` | Perspective Survey | `7,6` |
| 23 | Circular Multiplication | `XPP38SZC3QEB9SSDEBBZ…` | Weighted Syntax | `116\|A(B(D(A(0),B(2))…` |
| 24 | Trellis Echo | `P6G3CE29HHAK49D2LX7P…` | Locked Circuit: Clockwork Labyrinth | `115\|DULLDDLLLLLRRRRR…` |
| 25 | Integer Lifts | `-29,-17,-24,-11,3,-6…` | Textile Codec | `UCEMGLVYCZCXFVJ4CGW2…` |
| 26 | Parity-Coupled Permutation | `8RVSFZKNKXXLAZEUDE4K…` | Twofold Inventory | `M00,M02,M03,M05,M06,…` |
| 27 | Sable Grammar: Fractured Dialects | `iron-one-marks-ember…` | Field of Mirrors | `65537,19982,50547\|21…` |
| 28 | Exponent Ledger | `UKJPYE74GZ5YAQ8G9LUV…` | Mosaic of Salt: Damaged Tesserae | `QL78ESZX:3,QHPQQ7TD:…` |
| 29 | Signed Road Register | `4T9WB,D4MJ9,VTMNZ,H6…` | Unwritten Parities | `00011010111101001011…` |
| 30 | Phase Mesh | `108,217,28,159,21,47…` | Hidden Dendrite | `11:L09,L23;24:L08,L1…` |
| 31 | Feedback Cell | `46461` | Feedback Alphabet | `9XVDY4XAPKKE5FMALPMW…` |
| 32 | Circular Bloom: Repeated Islands | `CGCGGTATATCTGTTGTCAC…` | Affine Transport | `K57VCKVCBQFA2JDZYLUV…` |
| 33 | Lane Permutation | `WKRPCUDAS4HG2IAA73GD…` | Nonlinear Parity | `CKDX3WFGTJJZ9MCV5NH8…` |
| 34 | Sequence Alignment | `135\|DMMMMMMMMDMMMDMD…` | Numbered Shares | `27419,28285,41494,50…` |
| 35 | Ghost Instrument: Coupled Sensors | `-7,16,-24,-18,-1,2,-…` | Sheared Codebook | `S9W3LSKTDD97PCZQQ6EE…` |
| 36 | Rotated Bit Bus | `ZTGWM8AQHS5N22K3KHNG…` | Latent Channel | `752\|BHCCCDDDHADECDGC…` |
| 37 | Causal Order | `RNUT4DMS,Y9LXA5TT,AL…` | Mixed Radix | `396487477801` |
| 38 | Residue Mirror | `13513354702441854245…` | Two Half-Rounds | `UBS77NMDSGZKCJEEQLLJ…` |
| 39 | Reordered Alphabet | `37XHSWVM6CIPK3RH4SNM…` | Sparse Quadratic Instrument | `125,243,158,197,208,…` |
| 40 | Scarred Inscription | `FXHSK5WDCWZUYE7Y6ZRG…` | Cipher Cages | `28765431532748163784…` |
| 41 | Drifted Public Clocks | `42007,21873,27905,28…` | Mutual Preference | `1842\|0,6,1,8,4,2,5,3,7` |
| 42 | Postfix Scriptorium | `T74Z3VX9PXZN6P9PMNRF…` | Coupled Placement | `5,4,7,2,3,6,8,1,9,10…` |
| 43 | Extension Field Bus | `HTYD4HD8Y6VABK7YYJSS…` | Broken Telegraph: Lost Codebook | `DHGW4M6GYMASURBHM9KQ…` |
| 44 | Serial Operators | `32570` | Projective Alphabet | `QZNPNWQYNZZFKNQMFHN9…` |
| 45 | Fragmented Seating | `4PVYEP,7JYPXN,H6QH9X…` | Fracture Plane | `38997\|0-47,1-47,2-47…` |
| 46 | Quiet Carrier: Overlapping Frames | `FEM33NUXP9MGSVQMS862…` | Fractional Press | `FX62CLD776BC7TAYF4YH…` |
| 47 | Root Register | `8579,53818,80061,301…` | Sealed Cargo | `6\|0;1,4,5,13;2,3,12;…` |
| 48 | State Bus | `03210131130222310032…` | Locked Circuit: Clockwork Labyrinth | `122\|LRRRRRRRURRUDLLD…` |
| 49 | Affine Transport | `E3CJCJS5RU4M2FX4DOFJ…` | Drifted Public Clocks | `11573,79940,37045,10…` |
| 50 | Sheared Codebook | `RVQKHX476KRHLN9KF2R5…` | Orphan Recurrence | `229,36,48,74,29,88,2…` |
| 51 | Matching Vault | `29APBSY:ZC48RLV,2SAX…` | Serial Operators | `10505` |
| 52 | Sequence Alignment | `135\|MMMMMMMDMIMMMMMM…` | Residue Mirror | `35233586490673996622…` |
| 53 | Packed Oracle | `aa933a334340082d54aa…` | Extension Field Bus | `YJK3SEJ2DNRVRPBCY2DX…` |
| 54 | Mosaic of Salt: Damaged Tesserae | `L8BGQSL3:3,5VFFHCTV:…` | Stripe Morgue | `PAQS9F3WGB73ZZ5M8WCZ…` |

</details>

Entry 55 decrypts to the flag, and because every entry only opens when its predecessor's
answers are correct, a readable entry 55 confirms the whole chain.

## 4. Script

This recovers the dispatch from the original file in well under a second
(`python3 opening.py Obsidian_Lattice.json`):

```python
import itertools, json, random, sys, zlib

data = json.load(open(sys.argv[1]))
P = 65539                                           # 15 of the 18 a*b+c tests in "bench" agree

def line(points):
    """y = a*x + b through the most points"""
    best = (0,)
    for (x, y), (u, v) in itertools.combinations(points, 2):
        if x != u:
            a = (y - v) * pow(x - u, -1, P) % P
            b = (y - a * x) % P
            best = max(best, (sum((a * s + b - t) % P == 0 for s, t in points), a, b))
    return best[1:]

def interpolate(points):
    """coefficients of the polynomial through the points, constant first"""
    n = len(points)
    rows = [[pow(x, k, P) for k in range(n)] + [y] for x, y in points]
    for i in range(n):
        j = next(j for j in range(i, n) if rows[j][i])
        rows[i], rows[j] = rows[j], rows[i]
        inv = pow(rows[i][i], -1, P)
        rows[i] = [v * inv % P for v in rows[i]]
        for j in range(n):
            if j != i:
                f = rows[j][i]
                rows[j] = [(v - f * w) % P for v, w in zip(rows[j], rows[i])]
    return [r[-1] for r in rows]

def split(stream):
    """f and g (degree 9) from noisy readings of f+g and f*g"""
    tag = line([(x, t) for x, t, _, _ in stream["calibration"]])
    out = line([(y, e) for _, _, y, e in stream["calibration"]])
    undo = lambda v, m: (v - m[1]) * pow(m[0], -1, P) % P
    pts = [(undo(t, tag), undo(s, out), undo(q, out)) for t, s, q in stream["samples"]]
    value = lambda c, x: sum(k * pow(x, i, P) for i, k in enumerate(c)) % P
    while True:                                     # 7 of 44 readings are false
        s = interpolate([p[:2] for p in random.sample(pts, 10)])
        good = [p for p in pts if value(s, p[0]) == p[1]]
        if len(good) > 30:
            break
    q = interpolate([(x, z) for x, _, z in good[:19]])
    d = [-4 * c % P for c in q]                     # (f+g)^2 - 4fg = (f-g)^2
    for i, a in enumerate(s):
        for j, b in enumerate(s):
            d[i + j] = (d[i + j] + a * b) % P
    h = [0] * 9 + [pow(d[18], (P + 1) // 4, P)]     # polynomial square root, from the top down
    for k in range(8, -1, -1):
        known = sum(h[i] * h[9 + k - i] for i in range(k + 1, 9))
        h[k] = (d[9 + k] - known) * pow(2 * h[9], -1, P) % P
    half = pow(2, -1, P)
    return [(a + b) * half % P for a, b in zip(s, h)], [(a - b) * half % P for a, b in zip(s, h)]

pack = lambda poly: b"".join((c & 0xFFFF).to_bytes(2, "big") for c in poly)
polys = [pack(p) for stream in data["streams"] for p in split(stream)]
for order in itertools.permutations(polys):
    frame = b"".join(order)
    n = int.from_bytes(frame[:2], "big")
    if n < 75 and zlib.crc32(frame[2:2 + n]) == int.from_bytes(frame[2 + n:6 + n], "big"):
        print(frame[2:2 + n].decode())
        break
```

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/obsidian-lattice

- **Full solver:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

```bash
python3 solve_obsidian.py Obsidian_Lattice.json      # in scripts/shared-chain-solver
```

It recovers the dispatch, solves all 108 puzzles and prints the flag in about two minutes. It
needs `numpy`, `z3-solver` and `g++`.

The `obsidian-lattice` folder has the original opening script and puzzle library (`lib1.py` to
`lib3.py`), which the full solver reuses. `go.py` there covers only part of the chain.

## 5. Flag

```
BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}
```
