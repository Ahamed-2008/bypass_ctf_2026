---
title: "WLF Roll Call"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: misc
difficulty: medium
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# WLF Roll Call

## 1. Problem

**WLF Roll Call** (single file: `WLF_Roll_Call.csv`)

We did not keep a copy of the prompt. The file states its own rules, in the `register 0` and `archive 0` rows.

## 2. Logic — how to find the weakness

The CSV has 45 rows of the form `type,number,data`. It wraps two consecutive hash-chained puzzle layers around a final compressed archive.

There is no broken cipher in either layer. In the outer CSV (`register 0`), `district 1` (`C01`) is unencrypted and starts a 35-puzzle chain (`sealed 2` through `36`):

```text
key          = SHA256(compact_ascii_json(previous_result))
stream_block = BLAKE2b(data=nonce || uint32be(counter), key=key, digest_size=32)
plaintext    = ciphertext XOR stream_blocks
```

Each outer record includes a `digest` field with the expected SHA-256 of the plaintext, so every answer is verified immediately before decrypting the next page. Page `36` decrypts to a 64-character ASCII archive token.

Using `archive 0`, the `archive_data` rows `0`–`6` are concatenated, base64-decoded, and restored with:

```text
key       = SHA256(ASCII(token))
keystream = HMAC-SHA256(key, nonce || uint32be(0)) || HMAC-SHA256(key, nonce || uint32be(1)) || ...
inner_csv = zlib_inflate(ciphertext XOR keystream)
```

That yields a 315,421-byte inner CSV (`WLF Roll Call.csv`, SHA-256 `1b62c5723efbe7348f21d23a2250474c903d23918d25b2bb03fe9fca263f24bf`). Its `control 0` row describes the second chain (`domain: "WC"`, `count: 19`), where an opening 9×9 Sudoku (`grid 0`–`8`) paired with 57 `glyph` lookups produces the initial dispatch string. From there, each sequence `1`–`18` contains two records whose canonical answers—joined by `\n` with no trailing newline—unlock sequence `n + 1`:

```text
keystream = SHAKE256("WC" || uint32be(sequence) || UTF-8(previous))
plaintext = zlib_inflate(base64_decode(archive_parts) XOR keystream)
```

As with the outer layer, there is zero slack: a single wrong tie-break, off-by-one coordinate, or rounding mismatch breaks the keystream and turns the next sequence into garbage. Solving sequence `18` decrypts sequence `19` directly to the flag.

## 3. Attack method

**Stage 1 — the outer chain (`C01`–`C35`).** Page `n + 1` opens with the answer to page `n`, written as
JSON with no spaces. The 35 puzzles are well-known pencil puzzles with a survivor-camp story on top.
Nearly all of them can be written as a few constraints for a solver such as Z3:

<details>
<summary>All 35 outer puzzles</summary>

| Page | Name in the file | Puzzle type | Answer starts with |
|---|---|---|---|
| C01 | Watchtower census | 6×6 Skyscrapers | `[[5,3,6,4,2,1],[2,5,…` |
| C02 | Ranked bunkrooms | 6×6 Futoshiki | `[[4,5,2,1,6,3],[6,1,…` |
| C03 | Alternating dormitory | 8×8 Binairo | `[[1,0,1,1,0,0,1,0],[…` |
| C04 | Isolation rooms | 8×8 Star Battle | `[7,4,2,5,0,6,3,1]` |
| C05 | Rectangular inspection zones | 8×8 Shikaku | `[[0,6,1,7],[0,0,1,2]…` |
| C06 | Minefield census | 7×7 Minesweeper | `[[0,0],[0,5],[0,6],[…` |
| C07 | Shelter camps | 7×7 Tents and Trees | `[[0,2],[1,0],[2,3],[…` |
| C08 | Witness census | 18-person Knights and Knaves | `[0,3,5,6,7,8,9,10,13…` |
| C09 | Locker sequence | 9-digit mastermind permutation | `[2,8,3,0,1,4,6,7,5]` |
| C10 | Ration arithmetic | Base-8 cryptarithmetic | `[7,5,1,6,0,4,2,3]` |
| C11 | Cross-file identifiers | 6×6 cross-file identifier square | `["MPHTJY","SFRYJA","…` |
| C12 | Flooded dock | 7×7 Battleships | `[[1,1],[1,2],[2,5],[…` |
| C13 | Footbridge census | 4×4 Hashiwokakero | `[0,1,1,0,1,2,1,2,0,2…` |
| C14 | Mirror survey | 7×7 Mirror Survey | `[1,0,0,1,1,0,0,1,0,0…` |
| C15 | Ration sums | 6×6 Kakuro | `[1,6,2,5,3,6,8,2,5,4…` |
| C16 | Quarantine boundary | 5×5 Slitherlink | `[0,0,0,0,0,0,0,0,0,0…` |
| C17 | Watch positions | 11-Queens with blocked cells | `[2,0,9,7,5,3,1,10,8,…` |
| C18 | Warehouse domino register | 6×7 Dominosa | `[[[0,0],[1,0]],[[0,1…` |
| C19 | Evacuation path | 5×5 Hidato | `[[17,18,15,14,13],[2…` |
| C20 | Allocation cages | 5×5 KenKen | `[[2,1,3,4,5],[3,5,4,…` |
| C21 | Paired identities | 7-person paired permutations | `[[2,6,3,1,5,4,0],[1,…` |
| C22 | Shift-color registry | Mod-5 shift-color system | `[2,2,2,1,0,4,4,4,4,4…` |
| C23 | Diagonal register | 9×9 Diagonal Sudoku | `[[6,1,5,8,2,9,3,7,4]…` |
| C24 | Damaged shelter blueprint | 8×8 Nonogram | `[[0,0,0,0,0,0,0,1],[…` |
| C25 | Marked wall register | 5×5 Kropki | `[[4,2,1,5,3],[5,4,2,…` |
| C26 | Torn adjacency totals | 6×6 pair-sum Latin square | `[[1,2,4,5,6,3],[4,6,…` |
| C27 | Interlocking identity registry | Interlocking attribute bijections | `[[3,4,4],[2,2,2],[4,…` |
| C28 | Three-color census mosaic | 5×5 three-color mosaic | `[[2,1,0,2,2],[2,0,0,…` |
| C29 | Watch order comparisons | 8-resident topological rank | `[1,7,5,4,2,0,3,6]` |
| C30 | Emergency lamp placement | 5×5 Akari | `[[0,1],[2,0],[3,4],[…` |
| C31 | Duplicate-name quarantine | 5×5 Hitori | `[[0,0],[0,4],[1,1],[…` |
| C32 | Confiscated locker sums | 8-element subset-sum permutation | `[2,8,6,7,4,5,3,1]` |
| C33 | Neighborhood tally image | 5×5 Fill-a-Pix | `[[0,0,1,0,0],[1,1,1,…` |
| C34 | Evacuation line offsets | 8-identity difference offsets | `[3,6,2,1,7,0,5,4]` |
| C35 | Parity witness census | 7-bit parity equations | `[0,1,0,1,1,0,0]` |

</details>

**Stage 2 — the archive.** Page `36` decrypts to `f100ed2f81cdd4ee66b0ff44fa386ae2e4d5b94ae5de6074bc848ed94c0e2ba3`. Decrypting `archive_data` rows `0`–`6` with nonce `7cb3d697e41ee27af82521b82f991761` restores the inner CSV cleanly with matching size and SHA-256.

**Stage 3 — the inner dispatch.** In the inner CSV, solving the opening 9×9 Sudoku and reading the 57 `glyph` mappings in numeric order recovers the initial dispatch string:

```text
DISPATCH-401A2A1E84018525306FDEF2CA79570BDF68DC09BB695500
```

**Stage 4 — the inner chain.** The dispatch opens sequence 1, and each pair of answers opens the next.

The answers are cut short here. They are for checking your own run against a known good one.

<details>
<summary>All 36 puzzles, layer by layer</summary>

| Layer | First puzzle | Answer starts with | Second puzzle | Answer starts with |
|---|---|---|---|---|
| 1 | State Bus | `10122132102030212230…` | Scarred Inscription | `B3S8JY2TQHD8YA8S6S6K…` |
| 2 | Sealed Cargo | `6\|0;1,7;2,3,4,14;5,6…` | Cipher Cages | `17456238642183578236…` |
| 3 | Fragmented Seating | `SW6PRD,Q9BANK,PTRHQE…` | Single-Pass Itinerary | `384\|0,9,6,7,8,3,11,2…` |
| 4 | Walking Survey | `13,13\|14,15` | Blackout Timetable | `G00:4,3,1;G01:4,1,1;…` |
| 5 | Twofold Inventory | `M00,M01,M02,M05,M06,…` | Alias Notebooks | `M48EGR,BB9TNP,Z5KUF9…` |
| 6 | Interference Spectrum | `953\|2131001301303121…` | Balanced Severance | `1792\|0,2,3,5,6,9,11,…` |
| 7 | Factory Interlock | `43\|1,3,1,3,0,0,2,2,3…` | Matching Vault | `263GWS8:EUAU22W,3D4X…` |
| 8 | Ivory Mosaic: Missing Runs | `01101010000011110010…` | Mosaic of Salt: Damaged Tesserae | `J6T6E4N5:1,PN4C8NNH:…` |
| 9 | Copper Ledger: Split Settlement | `AC009:-61470,AC019:2…` | Threefold Budget | `1413\|B00,B01,B02,B05…` |
| 10 | Unglossed Register | `G57ZZXUB98YPVEFJL7M4…` | Drift Register | `HCWNS48WZ,H5N3ZXK88,…` |
| 11 | Cold Constellation: Twin Plates | `S0021,S0050,S0094,S0…` | Sable Grammar: Fractured Dialects | `thorn-many-carries-e…` |
| 12 | Mutual Preference | `2470\|6,2,8,5,4,1,7,3,0` | Causal Order | `9RBPXPWR,3EZ3LJDS,RL…` |
| 13 | Locked Circuit: Clockwork Labyrinth | `93\|DLLDRDRRDRDRRLLUU…` | Red Dispatch: Shared Rig | `C00:J12>J10\|C01:J08>…` |
| 14 | Hidden Dendrite | `15:L18,L30;19:L05,L1…` | Meridian Ash: Broken Datum | `-1136,-1279\|AT02,AT0…` |
| 15 | Adjacent Powers | `15,17,35,5,15,41,11,…` | Anisotropic Survey | `3Z2JQ,4W73N,57AND,58…` |
| 16 | Reservoir Relay | `102042348\|P001:9,P00…` | Coupled Placement | `6,0,7,3,5,2,1,9,8,10…` |
| 17 | Polyform Foundry | `6SLMW:4.0,5.0,6.0,4.…` | Weighted Syntax | `99\|A(D(A(D(C(0),B(B(…` |
| 18 | Relative Datum | `63,-477,-851\|01T02,0…` | Sequence Alignment | `194\|MMMMMMMMDMMMMMDM…` |

</details>

A second helper (`wc_chain.py`) handles the SHAKE256 XOR + zlib decompression for each sequence `1`–`19`. The 18 sequences (36 records total) group cleanly into three problem families:

- **Routing, scheduling & combinatorial optimization:** Sealed Cargo 15-item bin packing with incompatibilities (seq 2), Single-Pass Itinerary precedence-constrained Held-Karp DP (seq 3), Blackout Timetable gate-schedule inference and multi-budget Dijkstra (seq 4), Twofold Inventory 2-D meet-in-the-middle (seq 5), Interference Spectrum cost-minimizing 4-coloring and Balanced Severance 22-vertex bisection via NumPy (seq 6), Factory Interlock 5×3 job-shop scheduling (seq 7), Threefold Budget 3-D knapsack MITM (seq 9), Clockwork Labyrinth shortest path with keys/doors/switches and Red Dispatch 7-crew shared-rig scheduling (seq 13), Reservoir Relay min-cost flow and Coupled Placement 11-instrument QAP (seq 16), Mutual Preference stable matching (seq 12), and Polyform Foundry exact cover (seq 17).
- **Grid, image, parsing & sequence reconstruction:** Scarred Inscription edit-distance consensus with CRC32 (seq 1), Cipher Cages 8×8 killer Latin square (seq 2), Fragmented Seating CSP (seq 3), Ivory Mosaic 24×24 damaged Nonogram DP solver and Mosaic of Salt 7×7 rotated PPM tile edge-matching (seq 8), Unglossed Register prefix-free lexicon inference (seq 10), Sable Grammar morphological/word-order parser (seq 11), Causal Order 24-event moment chronology with CRC32 (seq 12), Hidden Dendrite noisy ultrametric clustering (seq 14), Weighted Syntax CYK parsing (seq 17), and Needleman-Wunsch Sequence Alignment with lexicographic tie-breaking (seq 18).
- **Inverse modeling, state recovery & noisy geometry:** State Bus Mealy machine inversion (seq 1), Walking Survey dihedral map alignment (seq 4), Alias Notebooks noisy signature matching (seq 5), Matching Vault 5-D signed-permutation recovery (seq 7), Copper Ledger clock-offset and split-settlement reconciliation (seq 9), Drift Register piecewise-linear clock calibration (seq 10), Cold Constellation 2-D astrometric plate solve (seq 11), Meridian Ash 2-D multi-frame datum and beacon trilateration (seq 14), Adjacent Powers single-cycle permutation inversion and Anisotropic Survey landmark matching (seq 15), and Relative Datum 3-D frame-graph and beacon trilateration (seq 18).

All 36 inner records solved cleanly in Python (with NumPy vectorization on the larger search spaces such as Balanced Severance, Threefold Budget, and Mosaic of Salt), and feeding sequence `18`'s canonical answers into sequence `19` inflated directly to the flag.

**Where it can go wrong.** The outer chain hashes **JSON text**, so `[1, 0]` with a space gives a
different key from `[1,0]`. The inner chain uses plain text joined by a newline instead.

## 4. Script

These two functions open every outer page and the inner archive. Run as is, the script goes from the
last outer answer to the inner CSV (`python3 open.py WLF_Roll_Call.csv`):

```python
import base64, csv, hashlib, hmac, json, sys, zlib

csv.field_size_limit(10**9)
rows = {(t, int(n)): v for t, n, v in list(csv.reader(open(sys.argv[1], encoding="utf-8")))[1:]}

def open_page(n, previous):
    """outer chain: page n opens with the answer to page n-1"""
    page = json.loads(rows["sealed", n])
    key = hashlib.sha256(json.dumps(previous, separators=(",", ":")).encode()).digest()
    ct, nonce = bytes.fromhex(page["ciphertext"]), bytes.fromhex(page["nonce"])
    ks = b"".join(hashlib.blake2b(nonce + i.to_bytes(4, "big"), key=key, digest_size=32).digest()
                  for i in range(len(ct) // 32 + 1))
    plain = bytes(a ^ b for a, b in zip(ct, ks))
    assert hashlib.sha256(plain).hexdigest() == page["digest"]
    return plain.decode()

def open_archive(token):
    """the inner CSV, unlocked by the token on page 36"""
    meta = json.loads(rows["archive", 0])
    ct = base64.b64decode("".join(rows["archive_data", i] for i in range(7)))
    key, nonce = hashlib.sha256(token.encode()).digest(), bytes.fromhex(meta["nonce"])
    ks = b"".join(hmac.digest(key, nonce + i.to_bytes(4, "big"), "sha256") for i in range(len(ct) // 32 + 1))
    plain = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))
    assert hashlib.sha256(plain).hexdigest() == meta["sha256"]
    return plain

token = open_page(36, [0, 1, 0, 1, 1, 0, 0])            # the answer to C35
print(token)
print(len(open_archive(token)), "bytes")
```

```text
f100ed2f81cdd4ee66b0ff44fa386ae2e4d5b94ae5de6074bc848ed94c0e2ba3
315421 bytes
```

The chain helpers and intermediate solvers used during the solve are organized as:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/wlf-roll-call

- **Inner chain:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

```bash
python3 solve_outer.py WLF_Roll_Call.csv      # in scripts/wlf-roll-call: C01-C35 and the token
python3 solve_wlf.py WLF_Roll_Call.csv        # in scripts/shared-chain-solver: the flag
```

`solve_outer.py` has one short function per puzzle and takes a few seconds. `solve_wlf.py`
restores the inner archive, recovers the dispatch and solves the 36 records in about two minutes.
Both need `z3-solver`; the second also needs `numpy` and `g++`.

The original per-puzzle solvers were run inline and not saved, so these were written again after
the event and checked against the challenge file.

## 5. Flag

```text
BYPASS_CTF{3v3ry_m1551n9_f4c3_m4773r3d}
```
