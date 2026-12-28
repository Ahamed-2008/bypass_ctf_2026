# Salt Lake Cipher — solver scripts

Reproduces the flag from the raw challenge file `Salt_Lake_Cipher.json`.

The file is three nested layers:

1. **The notebook — 44 experiments (A01–A44).** `first_experiment` (A01) is in
   plain sight; `sealed_experiments` 2–45 are encrypted. Each page's key is
   `SHA256(` compact-canonical JSON of the **previous** solved result `)`; the
   keystream is `HMAC-SHA256(key, nonce || u32be(counter))`; `plaintext =
   ciphertext XOR keystream`, checked against a published SHA-256. Pages are a
   strict chain, solved in order. **Page 45's plaintext is the archive token.**
2. **The sealed archive → a dispatch.** `SHA256(token)` keys an HMAC stream that
   decrypts + inflates a **106,681-byte** inner JSON "bench". Recover its lost
   prime modulus (**65539**) by voting the register tests `a*b+c = result`. Two
   streams each hide a **pair of degree-9 polynomials** given as their sum and
   product (7 of 44 samples false per stream); split the pair with a polynomial
   square root, pack the coefficients, and read the framed, CRC-checked
   **57-byte dispatch** (`DISPATCH-...`).
3. **The folio chain — 19 entries.** `key_n = SHAKE256("AC" || u32be(n) ||
   previous_answer)`, `folio_n = zlib_inflate(hex(body_n) XOR key_n)`. Folio 1's
   previous answer is the dispatch; folio n's is the **two canonical answers of
   folio n-1, joined by LF**. Folios 1–18 each hold two damaged experiments;
   folio 19's plaintext is the flag.

## Layout

```
stage1_notebook/   Layers 1 & 2  (from the first solve workspace)
  sl.py            chain library: loads the JSON, canon/unseal/rec/done/show
  s1.py .. s44.py  one solver per experiment A01..A44; each writes p{n+1}.json
                   (s44.py also unseals the archive -> inner.json)
  in1.py           recovers the modulus, splits the two polynomial streams -> disp.bin
  lib.py           shared GF(p)/matrix/number-theory helpers
stage2_folios/     Layer 3  (from the second solve workspace)
  ar.py            reads inner.json archive + disp.bin; defines dl(n) (folio decryptor)
  sv.py sv2.py sv3.py   registry of ~40 per-cryptogram solvers
  go.py            drives folios 1..19 in order; folio 19 prints the flag
  lib.py           shared helpers (superset: twin-polynomial split, isprime, sqrtmod, ...)
```

## Run

Put `Salt_Lake_Cipher.json` in `stage1_notebook/`, then:

```bash
./run_all.sh
```

Or by hand:

```bash
cd stage1_notebook && for n in $(seq 1 44); do python3 s${n}.py; done && python3 in1.py
cd ../stage2_folios && cp ../stage1_notebook/inner.json ../stage1_notebook/disp.bin . && python3 go.py 1
```

Run each stage from inside its own folder (scripts import `lib.py` from `.`).

## Dependencies

Python 3. Stage 1 is standard library only. Stage 2 uses `numpy` and OR-Tools
CP-SAT (the Projection/Cage grid solvers):

```bash
pip install numpy ortools
```
