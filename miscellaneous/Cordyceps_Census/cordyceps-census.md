---
title: "Cordyceps Census"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: misc
difficulty: TBD
points: 200
flag_format: "BYPASS_CTF{...}"
author: "jasuskixd"
---

# Cordyceps Census

## 1. Problem

**Cordyceps Census** (one file: `Cordyceps_Census.csv`)

> *A handwritten quarantine register was transcribed shortly before its keeper disappeared. The final entries point to an account that was deliberately buried.*

## 2. Logic — how to find the weakness

The challenge has two halves inside one 1.8 MB spreadsheet: a short **register** at the top, and a 55-layer **encrypted archive** below it. Neither half is enough alone: the register holds the first password, the archive holds the flag. The prompt maps onto the structure exactly:

- *"A handwritten quarantine register."* — a 9×9 grid with blanks and a list of handwritten-style glyphs. It is a **sudoku**, and the glyphs are its answer key.
- *"The final entries."* — the last rows of the file are the archive, stored as base64 fragments.
- *"An account that was deliberately buried."* — the flag sits under 55 layers of encryption, each one locked by the answers to the layer above it.

Every row is `type,index,value`, and the type column shows what each part is for:

| Row type | Rows | Contents | Use |
|---|---|---|---|
| `control` | 1 | Rules for the whole file, in JSON | The manual |
| `grid` | 9 | Sudoku rows, with 0 for a blank | Gives a digit for every cell once solved |
| `glyph` | 57 | A cell position and nine symbols | **Turns digits into the password** |
| `archive` | 185 | Base64 fragments labelled `layer:part:total` | 55 encrypted layers |

The glyph rows show how the register works. Each one names a cell and lists **nine symbols, one for each digit from 1 to 9**, so the digit in that cell picks the symbol. Of the 57 glyphs, 39 point at blank cells, so the password cannot be read until the sudoku is solved:

```text
glyph 0 = [4, 2, "4WOKS6SLD"]   ->  row 4, column 2 (counted from zero)
solved digit at that cell = 9   ->  9th symbol = "D"
```

The weakness is twofold. First, the password was **stored next to its own lock**: the sudoku has exactly one solution, so anyone who can solve it can read the password. Second, the archive has no secret beyond its puzzle answers. The keystream rule is printed in the `control` row, so each solved layer hands over the key to the next.

## 3. Attack method

**Stage 1 — the register.** Solve the grid, then read one symbol per glyph in numeric order:

| Item | Method | Answer |
|---|---|---|
| Grid | Backtracking, most constrained blank first | One solution |
| Symbols | Solved digit picks from the nine listed | 57 characters |
| Password | Join the symbols in glyph order | The dispatch below |

```text
1 9 3 | 7 2 4 | 6 8 5
5 6 8 | 1 9 3 | 2 4 7
7 2 4 | 5 6 8 | 9 3 1
------+-------+------
4 5 2 | 8 1 6 | 7 9 3
3 7 9 | 4 5 2 | 1 6 8
8 1 6 | 3 7 9 | 5 2 4
------+-------+------
6 3 1 | 9 4 7 | 8 5 2
9 4 7 | 2 8 5 | 3 1 6
2 8 5 | 6 3 1 | 4 7 9

dispatch = DISPATCH-835D797EDFF39EC7FEA0C21742B17BCAF687E1686DB47A42
```

**Stage 2 — the archive.** Join the fragments of each layer in part order, base64-decode them, and feed the dispatch into the published keystream rule to open layer 1:

```text
keystream = SHAKE256( "CC" || uint32be(layer) || previous answers )
plaintext = zlib_inflate( ciphertext XOR keystream )
```

After layer 1, *previous answers* means both answers from the layer before, joined by a newline. Layers 1 to 54 are CSV files holding two puzzles each, **108 in total** across 94 different types. They fall into a few families:

| Family | Examples | Technique |
|---|---|---|
| Noisy equations | Split Codeword, Numbered Shares, Resonance Kernel | Random sampling (RANSAC) and linear algebra mod p |
| Maps and geometry | Cold Constellation, Meridian Ash, Line of Sight | Transform search, scored by how many points agree |
| Logic grids | Ivory Mosaic, Polyform Foundry, Cipher Cages | Constraint solver (OR-Tools CP-SAT) |
| Routes and schedules | Violet Transit, Clockwork Labyrinth, Factory Interlock | Dynamic programming |
| Damaged storage | Erased Stripes, Stripe Morgue, Directory Rollback | XOR parity, erasure decoding, journal replay |
| Codes and signals | Trellis Echo, Quiet Carrier, Spectrum Card | Viterbi decoding, correlation, tone detection |
| Biology | Circular Bloom | Genome assembly from short reads |

The archive shares its design and many of its puzzles with **Hollow Automaton**, so most of my solvers carried over. This file needed 19 new ones.

**Where it can go wrong.** Several puzzles plant a second answer that looks almost as good as the real one, so taking the first plausible fit is risky:

- **Meridian Ash (layer 30).** The survey points to two beacons. The real one matches 19 readings and the false one matches 18. The specification says *exactly nineteen*, and that one reading is the only difference.
- **Circular Bloom (layer 19).** Repeated sections let the DNA reads close into 720 different circles. Only one also fits all seven long-distance pairs, so the search has to continue past the first complete circle.
- **Numbering.** Glyph rows and columns count from zero, but the nine symbols stand for digits 1 to 9. Being off by one gives a wrong password and layer 1 will not open.

The result self-verifies: a wrong answer gives a wrong keystream, and the next layer fails to decompress. Reaching layer 55 means both answers in every earlier layer were exactly right.

## 4. Script

This does stage 1 and opens the first layer (`python3 opening.py Cordyceps_Census.csv`):

```python
import base64, collections, csv, hashlib, json, sys, zlib

csv.field_size_limit(10**9)
rows = [(t, i, v) for t, i, v in list(csv.reader(open(sys.argv[1], encoding="utf-8")))[1:]]
grid = [[int(d) for d in v] for t, _, v in rows if t == "grid"]
glyphs = [g for _, g in sorted((int(i), json.loads(v)) for t, i, v in rows if t == "glyph")]

def solve(g):
    """fill the sudoku in place, trying the blank with the fewest options first"""
    blanks = [(r, c) for r in range(9) for c in range(9) if not g[r][c]]
    if not blanks:
        return True
    def options(cell):
        r, c = cell
        used = set(g[r]) | {row[c] for row in g}
        used |= {g[r // 3 * 3 + a][c // 3 * 3 + b] for a in range(3) for b in range(3)}
        return [d for d in range(1, 10) if d not in used]
    r, c = min(blanks, key=lambda cell: len(options(cell)))
    for d in options((r, c)):
        g[r][c] = d
        if solve(g):
            return True
    g[r][c] = 0
    return False

solve(grid)
dispatch = "".join(symbols[grid[r][c] - 1] for r, c, symbols in glyphs)
print(dispatch)

parts = collections.defaultdict(dict)
for t, i, v in rows:
    if t == "archive":
        layer, part, _ = map(int, i.split(":"))
        parts[layer][part] = v

def open_layer(n, previous):
    """previous = the dispatch for layer 1, then both answers of layer n-1 joined by a newline"""
    ct = base64.b64decode("".join(parts[n][p] for p in sorted(parts[n])))
    stream = hashlib.shake_256(b"CC" + n.to_bytes(4, "big") + previous.encode()).digest(len(ct))
    return zlib.decompress(bytes(a ^ b for a, b in zip(ct, stream))).decode()

for record in csv.DictReader(open_layer(1, dispatch).splitlines(True)):
    print(record["name"])
```

The full solve is Python 3 with `numpy`, `sympy`, `networkx` and `ortools`, plus one small C++ helper.

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/cordyceps-census


```bash
pip install -r requirements.txt
CENSUS=Cordyceps_Census.csv ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{cordyceps_census_d2cb6be32e9057854b43abc5ade69799}
```
