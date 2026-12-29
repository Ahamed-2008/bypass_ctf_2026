# WLF Roll Call — Solver Scripts

Scripts used to decrypt and solve the two-layer **WLF Roll Call** CTF challenge (`BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}`).

## Files

- `solve_outer.py` — Solves `C01`–`C35` in order and prints the archive token. Each page is checked by its SHA-256 digest.
- `chain.py` — Outer layer (`C01`–`C35`) BLAKE2b stream decryptor, SHA-256 digest verifier, and JSON cache helper.
- `solve_archive.py` — Extracts the inner `WLF_Roll_Call_restored.csv` archive from `archive_data` rows `0`–`6` using the page 36 token (`HMAC-SHA256` CTR + `zlib`) and solves the opening 9×9 Sudoku to recover the initial `DISPATCH-...` key.
- `wc_chain.py` — Inner layer (`WC` sequences `1`–`19`) `SHAKE256` XOR + `zlib` decryptor and CSV record parser.
- `solve_seq8_r0.py` — Dynamic-programming constraint-propagation solver for the 24×24 damaged Nonogram in `WC` sequence `8`, record `0` (`Ivory Mosaic: Missing Runs`).

## Requirements

- Python 3.10+
- `z3-solver` (used by `solve_outer.py`)
- `numpy` (used for vectorized solvers such as Balanced Severance, Threefold Budget, and Mosaic of Salt)

## Quick usage

Place `WLF_Roll_Call.csv` in the working directory (or set `WLF_CSV=/path/to/WLF_Roll_Call.csv`):

```bash
# Solve the outer layer and print the archive token
python3 solve_outer.py WLF_Roll_Call.csv

# Solve the inner chain and print the flag
python3 ../shared-chain-solver/solve_wlf.py WLF_Roll_Call.csv
```

### Note

`solve_archive.py` and `solve_seq8_r0.py` are the originals from the solve. They read intermediate files (`cache.json`, `wc_seq8.csv`) that the two commands above do not need.
