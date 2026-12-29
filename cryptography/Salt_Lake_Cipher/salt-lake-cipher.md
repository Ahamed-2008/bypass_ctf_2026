---
title: "Salt Lake Cipher"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: crypto
difficulty: insane
points: 150
flag_format: "BYPASS_CTF{...}"
author: "jasuskixd"
---

# Salt Lake Cipher

## 1. Problem

**Salt Lake Cipher** (single file: `Salt_Lake_Cipher.json`)

> *In the final days of the Firefly hospital, a researcher concealed a confidential report inside an unusual laboratory notebook. The surviving pages contain mathematical observations that appear unrelated, yet each experiment was part of a deliberate sequence. The researcher never wrote the report openly, and the only way to uncover its contents is to understand the experiments they left behind.*

The file's own `register` note gives the rest: *"Each recovered page is one UTF-8 JSON puzzle record; the final page is an ASCII archive token. Restore the sealed archive using that token."*

## 2. Logic — how to find the weakness

The JSON is a **stack of three nested layers**, each wrapped in the next, and nothing is hidden by obscurity—every rule needed to solve and decrypt is printed in the file, including the SHA-256 or CRC32 the next layer must match. The prompt's *"deliberate sequence"* of experiments is meant literally:

- *A notebook of experiments in plain sight, then sealed pages.* One `first_experiment` is given; the rest are encrypted. Almost every experiment contains a fixed, counted number of **deliberately corrupted rows**—the task is never "solve the system", it is "solve the system while rejecting the lies".
- *Each page is protected by the result of the previous one.* The notebook is a **key chain**: a page's key is the hash of the previous answer's canonical JSON, so the pages must be solved strictly in order. The last page is an archive token.
- *The token unseals a deeper machine.* That machine hides a dispatch, and the dispatch keys a second, independent chain whose final page is the flag.

The three layers and their rules:

```text
# Layer 1 — the notebook (44 experiments A01..A44, pages 2..45 sealed)
key_n      = SHA256( compact-canonical JSON of the previous answer )   # separators (',',':'), ensure_ascii
keystream  = HMAC-SHA256(key_n, nonce || uint32be(counter)), counter = 0,1,2,...
plaintext  = ciphertext XOR keystream        -> check SHA-256
previous answer for page 2  = the A01 result ; for page n = the exact answer of page n-1
page 45 plaintext           = the ASCII archive token
```

```text
# Layer 2 — the sealed archive -> a dispatch
key        = SHA256(token)
archive    = zlib_inflate( ciphertext XOR HMAC-SHA256(key, nonce || uint32be(counter)) )   (106,681 bytes)
# inside: a "bench" whose prime modulus is lost, and two streams that each hide a
# pair of degree-9 polynomials as their sum and product (7 of 44 samples false).
dispatch   = framed, CRC32-checked bytes packed from the recovered polynomial coefficients
             (57 bytes, "DISPATCH-...")
```

```text
# Layer 3 — the folio chain (19 entries)
key_n      = SHAKE256( "AC" || uint32be(n) || previous_answer )
folio_n    = zlib_inflate( hex(body_n) XOR key_n )   -> check SHA-256
previous_answer for folio 1 = the recovered dispatch
previous_answer for folio n = the two canonical answers of folio n-1, joined by LF
flag                        = plaintext of folio 19
```

The weakness is the same twofold one at every level. First, each answer has a **canonical string format** and the next stage's hash is published, so every answer is self-verifying: a wrong answer fails to decrypt or fails its checksum, a right one goes through. Second, the corruption is always **sparse and counted** (e.g. *"exactly seven values false"*, *"nine corrupted outputs"*). Sparse, counted errors in an overdetermined system mean RANSAC, majority voting, or an error-correcting decode recovers the true model every time. There is no guessing anywhere in the stack.

## 3. Attack method

**Stage 1 — the notebook (44 experiments).** Solve each, canonicalise the answer, hash it to the next page's key. A01 is given; A02–A44 decrypt in turn; page 45 is the archive token.

| # | Experiment | Technique |
|---|---|---|
| A01 | Common conjugator | Solve `B=S·A·S⁻¹` for `S` over F257 from the five consistent pairs (RANSAC the pair set), linear system for `S` |
| A02 | Common relabeling | Find the single relabeling permutation `S` with `Q_i[S[x]]=S[P_i[x]]` by constraint propagation |
| A03 | Composed polynomial | RANSAC-interpolate the degree-15 `F` past 7 false values, then decompose `F=g∘h` |
| A04 | Damaged Hermite tape | Hermite interpolation (value + derivative) of a degree-11 polynomial, reject corrupt pairs |
| A05 | Spectral register | Traces of `Mᵏ` → power sums → Newton's identities → characteristic polynomial → eigenvalues |
| A06 | Signed residue register | Each row gives `N² mod pᵢ`; modular square root per prime, CRT, pick `N` below the product |
| A07 | Cyclic field witness | Discrete log (baby-step giant-step) |
| A08 | Noncommuting register | Solve the Sylvester-type equation `A·X − X·B = C` (linear system) |
| A09 | Projective iteration | Recover the fractional-linear map from the 10 consistent points, iterate |
| A10 | Curve witness | Elliptic-curve discrete log on a toy curve (small order, BSGS) |
| A11 | Common monic factor | Polynomial GCD over F257 |
| A12 | Common subspace | Reduced row-echelon form; return the row-space basis |
| A13 | Unknown rank-one perturbation | Recover the rank-one `X` from `det(M+X)` probes (matrix determinant lemma → linear solve) |
| A14 | Quadratic extension table | Interpolate a degree-6 polynomial over `F257[w]/(w²−d)`, reject corrupt entries |
| A15 | Quotient-ring parcel | Solve `A·X=B` in `F257[t]/(t¹⁷−t−1)` (linear algebra over the quotient ring) |
| A16 | Rational derivative tape | Rational Hermite recovery of `P/Q` (deg P≤4, deg Q≤3, coprime) from value+derivative samples |
| A17 | Projective plane calibration | Solve the 3×3 homography from the point correspondences |
| A18 | Formal inverse | Compositional inverse `G` of `F` modulo `t¹⁹` (series reversion) |
| A19 | Specified matrix root | Matrix square root via the spectrum: Lagrange-interpolate `√` over the listed eigenvalues |
| A20 | Anonymous sum multiset | Turnpike reconstruction of 9 integers from their pairwise sums |
| A21 | Opposed matrix action | Solve `U=A·X·B`, `V=B·X·A` for `X` (linear system) |
| A22 | Intersecting cyclic witnesses | Per-row discrete log in the order-`q` subgroup, CRT over the `q`'s |
| A23 | Irreducible factor register | Factor a degree-14 polynomial into 7 distinct monic irreducible quadratics |
| A24 | Coupled polynomial observation | Recover `A` and `B` from columns `A` and `B+k·A` (deg ≤7), reject 6 false |
| A25 | Triplet symmetric sampler | Recover three degree-≤3 polynomials from elementary-symmetric samples (Vieta per `x`) |
| A26 | Translated coefficient register | Find the shift `s` with `Q(t)=P(t+s)` by matching coefficients |
| A27 | Divisor residue | Find the degree-4 monic divisor `G` of `F` dividing `Q−R`, via root filtering / GCD |
| A28 | Different matrix observers | Solve `X` from `D=C·X`, verify/repair against `B=A·X·A` with 7 wrong entries |
| A29 | Weighted relabeling | Recover the monomial (permutation + scaling) conjugator `S` from `B=S·A·S⁻¹` |
| A30 | Affine sampler relabeling | Fit the cubic `F`, recover the affine relabel `(a,b)` from `F(a·x+b)` |
| A31 | Projective equation deck | Solve the homogeneous linear system (projective equations) |
| A32 | Scratched evaluation strip | RANSAC-interpolate a degree-≤7 polynomial, reject 6 corrupt rows |
| A33 | Subset moment seal | Recover the 5 retained elements from power sums 1–5 (Newton's identities → roots) |
| A34 | Circular convolution field | Deconvolve the circulant system over F_p (invert the circular convolution) |
| A35 | Sparse moment ledger | Prony's method: 7 support points + weights from the moments (Hankel system → roots → weights) |
| A36 | Unknown linear dynamical matrix | Solve `M` from the transitions `v[t+1]=M·v[t]` (linear system) |
| A37 | Quadratic polynomial pair | Split `A,B` from `S=A+B`, `T=A·B` given `A`'s constant (polynomial quadratic formula) |
| A38 | Dilated coefficient register | Find the dilation `s` with `Q(t)=P(s·t)` from coefficient ratios |
| A39 | Interpolation functional | Interpolate a degree-≤7 polynomial from values at 0..7, evaluate value + derivative at `t` |
| A40 | Sylvester matrix ledger | Solve the Sylvester equation `A·X + X·B = C` (Kronecker/linear system) |
| A41 | Symmetric transport | Recover `v` from `D·v` with `D=A·Aᵀ` (linear solve), report `vᵀDv` |
| A42 | Shuffled abscissa check | Fit a degree-≤6 `F`, recover the affine map `(a,b)` from `F(a+b·x)`, reject shuffled rows |
| A43 | Pairwise field balance | Solve the `x[i]+x[j]=s` system (connected graph → linear solve) over F_p |
| A44 | Rank-one residual fingerprint | Recover `u,v` from `D=A·B+u·vᵀ`: subtract `A·B`, rank-one factor, normalise `u[0]=1` |

```text
archive token (page 45) = 168da72a4b6efa03db08f3aa2f702b6edb52bb6542a130f52df0eb9a2c4a1c61
```

**Stage 2 — the sealed archive and the dispatch.** `SHA256(token)` decrypts and inflates the 106,681-byte inner JSON. Its `bench` lost its prime register, so vote the modulus from the `a·b+c = result` tests (it is **65539**). Two streams each present `(x, sum, prod)` for a hidden pair of degree-9 polynomials with 7 of 44 samples false: RANSAC the sum (degree 9) and product (degree 18), then split the pair with `(f−g)² = (f+g)² − 4fg` and a polynomial square root. Pack the coefficients as big-endian 16-bit words and read the framed, CRC32-checked dispatch:

```text
DISPATCH-7273EA76C863A0149C0EB719A07BD38D95FB37F7FB16FD30
```

**Stage 3 — folios 1–18 (two cryptograms each).** The dispatch keys folio 1; thereafter each folio's two canonical answers (LF-joined) key the next.

| Folio | Cryptogram | Technique |
|---|---|---|
| 1 | Composite Register | RANSAC the affine map per output coordinate over the prime field, reject bad probes, invert |
| 1 | Sheared Codebook | Vote the Hamming(7,4) plane permutation + polarity from training, descramble and syndrome-decode |
| 2 | Residue Chronicle | Per-channel affine fit, CRT over prime subsets until the value fits the bound, SHA-256 match |
| 2 | Two Half-Rounds | Recover the two half-round substitution tables by voting, run the rounds backward |
| 3 | Unwritten Parities | GF(2) Gaussian elimination over the missing cells from the parity equations, CRC |
| 3 | Cipher Cages | CP-SAT Latin-square + cage-sum constraint solve |
| 4 | Binary Lattice | Noisy GF(2) solve per output bit for the affine map, invert |
| 4 | Mixed Radix | Vote the export digit permutation, reassemble the mixed-radix integer |
| 5 | Split Codeword | RANSAC-interpolate the monic polynomial past the false samples, root-scan for its factors |
| 5 | Adjacent Powers | From `(x, pᵏx, pᵏ⁺¹x)` triples rebuild the single-cycle permutation, step each target back one |
| 6 | Broken Telegraph: Lost Codebook | Infer the canonical Huffman lengths with burst-flip repair, decode, CRC |
| 6 | Root Register | Factor the monic degree-9 polynomial by scanning for its nine distinct roots |
| 7 | Orphan Recurrence | Vote the order-9 linear recurrence across streams, run the target backward |
| 7 | Weighted Syntax | CYK minimum-cost parse over the weighted binary grammar |
| 8 | Unglossed Register | Backtracking prefix-code dictionary inference, decode the inscription, CRC |
| 8 | Parity-Coupled Permutation | Noisy GF(2) solve for the per-output bit + common parity + polarity, invert |
| 9 | Residue Mirror | Map each prime's quadratic/cubic root tags back to residues, CRT to the bounded integer |
| 9 | Serial Operators | Solve each letter's unknown affine bijection over F65537, invert the operator program |
| 10 | Sparse Quadratic Instrument | RANSAC the sparse quadratic (intercept + linear + few cross terms) over F257, reject bad rows |
| 10 | Fractional Press | Arithmetic decoding — walk the subdivided [0,1) interval in alphabet order by the supplied weights |
| 11 | Rotated Bit Bus | Per-bit correlation recovers the 32-bit permutation + mask, reject one bad bit per probe, invert |
| 11 | Parity Cathedral: Twin Choirs | Recover sum/product per `x`, split the twin degree-7 polynomials, reject bad pairs |
| 12 | Prism Matrix | Vote the export permutation, RANSAC the six-channel linear map, invert the chained capture |
| 12 | Field of Mirrors | Vote the lost modulus, fit the affine tag map, split the mirrored polynomials via polynomial square root |
| 13 | Numbered Shares | Map the quadratic/cubic position fields to `x`, RANSAC-interpolate the degree-11 share polynomial |
| 13 | Exponent Ledger | Discrete log on the order-65536 base, invert each odd exponent mod 65536 |
| 14 | Triangular Function | Solve the triangular GF(2) system bit by bit (single AND term each), invert |
| 14 | Projective Alphabet | RANSAC a fractional-linear (Möbius) map over F257, reject false cells, apply to targets |
| 15 | Frozen Recurrence | Vote the common linear recurrence, forecast from the eleven seeds |
| 15 | Composite-Ring Cipher | Solve the affine map over `Z/2¹⁶` (odd-pivot elimination), reject bad cells, invert |
| 16 | Column Cipher | Recover the symbol bijection and positional permutation by block voting, invert |
| 16 | Interaction Ghost | RANSAC an integer affine model over every feature pair, keep the integer-coefficient pair and bad rows |
| 17 | Carry Cipher | Solve `a,b` from the stateful recurrence `y=a·x+b+S, S←3S+5x+y`, run it over the target |
| 17 | Trellis Echo | Correlate out the convolutional encoder's unknown masks + polarities, Viterbi-decode, CRC |
| 18 | Integer Lifts | Run the exact integer accumulator (`cell_i += c·cell_j²`) backward from the terminal state |
| 18 | Latent Channel | Viterbi shortest path over the transition/emission cost tables |

Every layer self-verifies against the next SHA-256 or CRC32, so there is no guessing anywhere in the stack. The two answers of folio 18 decrypt folio 19, whose plaintext is the literal flag.

## 4. Script

This is stage 2 in full, from the archive token to the dispatch (`python3 stage2.py Salt_Lake_Cipher.json`).
The two hidden polynomials are split with the same idea as in **Obsidian Lattice**:

```python
import base64, hashlib, hmac, itertools, json, random, sys, zlib

outer = json.load(open(sys.argv[1]))["sealed_archive"]
token = "168da72a4b6efa03db08f3aa2f702b6edb52bb6542a130f52df0eb9a2c4a1c61"      # page 45
key, nonce = hashlib.sha256(token.encode()).digest(), bytes.fromhex(outer["descriptor"]["nonce"])
ct = base64.b64decode(outer["data"])
stream = b"".join(hmac.digest(key, nonce + i.to_bytes(4, "big"), "sha256") for i in range(len(ct) // 32 + 1))
inner = zlib.decompress(bytes(a ^ b for a, b in zip(ct, stream)))
assert hashlib.sha256(inner).hexdigest() == outer["descriptor"]["sha256"]
data = json.loads(inner)
P = 65539                                           # the prime that the bench tests agree on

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

The solve is Python 3 in two stages. Stage 1 (the 44-experiment notebook and the dispatch recovery) is standard library only. Stage 2 (the folio chain) adds `numpy` and OR-Tools CP-SAT for the regression and grid-constraint cryptograms. The whole pipeline reproduces the flag from the raw JSON.

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/salt-lake-cipher

```bash
cp Salt_Lake_Cipher.json stage1_notebook/
./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{7h3_7ru7h_5urv1v35_7h3_f1r3}
```
