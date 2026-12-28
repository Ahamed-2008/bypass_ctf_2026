# Cordyceps Transmission — solver scripts

Reproduces the flag from the raw challenge file `Cordyceps_Transmission.dat`.

The file is three nested layers:

1. **Outer container** — an 8-byte header, a JSON block of **11 damaged
   error-correcting records**, then a ciphertext. Decoding every record
   (each a different code, each carrying a counted number of corrupted
   symbols) yields a byte string; its lowercase-hex form is the archive
   token. `key = SHA256(token)`, keystream `= HMAC-SHA256(key, nonce ||
   u32be(counter))`, then `zlib_inflate(ct XOR keystream)` -> a 109,567-byte
   inner archive (SHA-256 verified).
2. **Inner dispatch** — the archive's `blocks` are an F257 evaluation table
   (8-byte blocks, degree <= 7, five wrong evaluations + erasures each).
   Berlekamp-Welch each block -> the 57-byte `DISPATCH-...` seed (CRC32 verified).
3. **Folio key chain** — 20 folios. `key_n = SHAKE256("SC" || u32be(n) ||
   previous_answer)`, `folio_n = zlib_inflate(base64(body_n) XOR key_n)`
   (SHA-256 verified). `previous_answer` for folio 1 is the dispatch; for
   folio n it is the **two canonical answers of folio n-1 joined by LF**.
   Folios 1-19 each hold two damaged experiments; folio 20's plaintext is the flag.

## Files

- `d.py`      Layer A. Decodes all 11 ECC records and decrypts the nested archive.
              `python3 -I d.py Cordyceps_Transmission.dat`  -> writes `layer1.bin`.
- `e.py`      Layer B. Reuses d.py's decoders; Berlekamp-Welch dispatch; defines
              `dl(n, prev)` (folio decryptor). Running it writes folio 1 (`r1.json`).
- `show.py`   Decrypt+pretty-print folio N using `a{N-1}.txt`:
              `python3 show.py N`  -> writes `r{N}.json`. `show.py 20` prints the flag.
- `s1.py` .. `s19.py`   One solver per folio; reads `r{n}.json`, solves both
              cryptograms, writes `a{n}.txt` (the two answers, LF-joined).
- `lib.py`    Shared helpers (GF(2)/GF(p)/GF(2^8) linear algebra, RANSAC/`noisy`,
              CRT, discrete log, twin-polynomial split, etc.).
- `chk.py`    End-to-end integrity re-check across all three layers.
- `run_all.sh`  Runs the whole chain in order.

## Run

```bash
DAT=Cordyceps_Transmission.dat ./run_all.sh
```

Run from inside this folder (scripts import `lib.py` from `.`).

## Dependencies

Python 3. Most solvers are standard library only; two sub-puzzles use extras:

```bash
pip install numpy ortools    # numpy: s1, s9 ; ortools (CP-SAT): s4
```

## Notes

- Nothing in the chain is guessed: every layer publishes the next SHA-256/CRC32,
  so each answer is self-verifying. Sparse, *counted* corruption in overdetermined
  systems is recovered by error-correcting decode, RANSAC, or majority vote.
- One internal check did not reconcile: in **folio 6** the Textile Codec's
  whole-archive hash did not match the block ordering used here, although every
  per-block CRC and the chain key both verified — so the recovered answer was
  canonical-correct and the flag is unaffected.
