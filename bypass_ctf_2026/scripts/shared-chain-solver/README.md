# Shared chain solver

Solves four challenges from the original challenge file to the flag. They all use the same
chain: each layer is `zlib(ciphertext XOR SHAKE256(domain || layer number || previous answers))`.

| Challenge | Command | Puzzles |
|---|---|---|
| Boston Ash Archive | `python3 solve_boston.py d.db` | 38 |
| Obsidian Lattice | `python3 solve_obsidian.py Obsidian_Lattice.json` | 108 |
| Winter Protocol | `python3 solve_winter.py Winter_Protocol.txt` | 108 |
| WLF Roll Call (inner chain) | `python3 solve_wlf.py WLF_Roll_Call.csv` | 36 |

- `d.db` comes from `../boston-ash-archive/s1.py` to `s3.py`.
- The WLF token is built in. `../wlf-roll-call/solve_outer.py` recovers it.
- Add a directory as a last argument to keep the decrypted puzzles and resume a stopped run.
  For WLF, that directory comes before the optional token.

**Requirements:** Python 3.10+, `numpy`, `z3-solver`, and `g++` for one puzzle. Some Census
solvers import `ortools`. If it is missing, `cp_sat_fallback.py` replaces it using z3.

A run takes about two minutes, most of it on one puzzle, Scarred Inscription.

## How it finds a solver

`chain_runner.py` looks up each puzzle by name in this order:

1. `solvers/`: solvers written for this folder
2. `../cordyceps-census/solvers/`
3. `../obsidian-lattice/lib1.py` to `lib3.py`
4. `../salt-lake-cipher/stage2_folios/`

If a puzzle publishes the SHA-256 of its answer, the runner checks it. In every other case the
next layer only decompresses when both answers are right.

These solvers were put together after the event, reusing the ones saved during it.
