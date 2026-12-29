---
title: "Winter Protocol"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: misc
difficulty: hard
points: 200
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Winter Protocol

## 1. Problem

**Winter Protocol** (single file: `Winter_Protocol.txt`, challenge author: jasuskixd)

> *An isolated settlement prepared a last evacuation plan before a brutal winter. Only a fragmented computational register survived.*

## 2. Logic — how to find the weakness

The 1.5 MB text file has 56 lines that matter. The first is JSON and the other 55 are encrypted
records written as `number|base85 text`. The prompt matches the two parts:

- *"a last evacuation plan"* — the first line is a route-planning problem: 57 layers of roads, each with
  a cost and a reward, and a budget of 228. The best route spells the first password.
- *"a fragmented computational register"* — the 55 records. Each one opens only with the answers from the
  record before it.

There is no single break. The rules are printed in the first line, and the weakness is that the chain
**checks itself**: a wrong answer gives a wrong key, and the next record then fails to inflate. Many
puzzles also include an `answer_sha256`, so an answer can be tested before moving on. The real work is
recognising each puzzle type and writing a solver for it: 94 different types over 108 puzzles.

## 3. Attack method

**Stage 1 — the opening dispatch.** Start at node 0 and take one road per layer. Each road is
`[from, to, cost, reward]`. The task is to get the most reward for at most 228 cost, and among equal
routes to take the one with the smallest node list.

Trying every route is impossible, but the past only matters through two things: the current node and
the cost so far. A dynamic program keeps the best route for each such pair. The winner has reward 9,611
and spends the whole budget of 228. Each layer has one letter per node, so the 57 nodes on the route
spell:

```
DISPATCH-F9079D285EC075D731C6DBD159CC7C484DFD95E70E09F47C
```

**Stage 2 — the chain.** Split each line at the **first** `|` only, because base85 text can contain
`|` itself. Then each record is decrypted as

```
zlib( ciphertext XOR SHAKE256("WP" || uint32be(n) || previous answers joined by a newline) )
```

The approach is one solver per puzzle type, driven over the chain with every answer kept
in a state file so the run can be replayed and resumed. Decrypt record 1, solve its
puzzles, derive the key, decrypt record 2, and so on.

**Where it can go wrong.** The chain stalled once, at record 21, which refused to decrypt. The cause was upstream:
the record-20 seating puzzle had been solved with its "before" constraint applied the
wrong way round. Reversing that constraint fixed record 20's answer, and the key it
produced then decrypted record 21 and everything after it. When a record will not open, the mistake is
always in the record before it. Records 48-54 reuse puzzle
types already seen, so they needed no new code.

Two examples of what the records ask for:

- **Road Time Audit (2)** gives 140 trip totals over 26 roads, 22 of them false. Each total is a
  linear equation in the road times, so solving random subsets and keeping the solution that
  exactly 118 totals agree with finds the times.
- **Projection Calc (49)** hides a 6×6 grid behind 60 signed sums, 7 of them replaced. The row and
  column totals are trusted, which leaves few enough unknowns for the same subset approach. A
  general constraint solver was far slower here.

The answers are cut short here. They are for checking your own run against a known good one.

<details>
<summary>All 108 puzzles, layer by layer</summary>

| Layer | First puzzle | Answer starts with | Second puzzle | Answer starts with |
|---|---|---|---|---|
| 1 | Carry Cipher | `MARP39VW9TUX8DFFJR85…` | Mosaic of Salt: Damaged Tesserae | `22R43ZZ6:0,A465Y79V:…` |
| 2 | Road Time Audit | `32,37,11,35,37,40,7,…` | Network Projection | `V00>V01,V00>V10,V01>…` |
| 3 | Quiet Carrier: Overlapping Frames | `S6EWHJM29MZ5X8YAXZZ9…` | Factory Interlock | `31\|0,1,1,1,3,2,3,3,4…` |
| 4 | Adjacent Powers | `40,4,24,40,32,38,31,…` | Mixed Radix | `3452072604856` |
| 5 | Black Pendulum: Phantom Clock | `-122,16,17,231,-1,2,…` | State Echo | `BDBCBCCCCBBBADBAAACD…` |
| 6 | Sealed Cargo | `8\|0,5;1,2;3,6;4;7,13…` | Violet Transit: Curfew Network | `N00>N05>N08>N15>N21>…` |
| 7 | Walking Survey | `14,8\|10,9` | Differential Stream | `NHITL23QIEXLQJU2AHEY…` |
| 8 | Residue Chronicle | `56018346230682498939…` | Interference Spectrum | `838\|1233331322002030…` |
| 9 | Glass Orchard: False Plates | `G3EKU92V6L8QLGMAYNE3…` | Weighted Syntax | `162\|A(A(A(C(B(D(B(0)…` |
| 10 | Numbered Shares | `60104,8271,27169,532…` | Two Half-Rounds | `G56ZWNSEB2DF9R4T6UD9…` |
| 11 | Prism Matrix | `IS5MJSNVSOJRR3K3JERS…` | Orphan Recurrence | `117,54,35,162,223,83…` |
| 12 | Matching Vault | `25W7SQK:EXHBMNF,2FEL…` | Oblique Datum | `-702,218\|T002,T007,T…` |
| 13 | Projection Calc | `11310003210310110121…` | Sequence Alignment | `171\|MMMMMMDMMMMMMMIM…` |
| 14 | Unglossed Register | `75Z6TCLE77WQLLNRUY6W…` | Phantom Choir: Detuned Pilot | `85JNVZRAMRC4XHEQU5N7…` |
| 15 | Sable Grammar: Fractured Dialects | `wind-one-opens-ash-m…` | Twofold Inventory | `M00,M02,M03,M04,M09,…` |
| 16 | Rotated Bit Bus | `4V8YT429K7KDE5N8SSGJ…` | Causal Order | `GQDM8MDA,HAHUDNS2,DU…` |
| 17 | Reordered Alphabet | `HHLHNFUNJS7YPSAFX6JV…` | Reservoir Relay | `200608035\|P000:9,P00…` |
| 18 | Signed Road Register | `6F9U7,XQWE7,3QGJ7,DK…` | Phase Mesh | `71,129,246,203,183,2…` |
| 19 | Spectrum Card | `JMHNM4R45TVZ7WZSFLHZ…` | Cold Constellation: Twin Plates | `S0009,S0019,S0034,S0…` |
| 20 | Fragmented Seating | `PAT93E,N8ZLS8,575KJC…` | Mutual Preference | `2435\|4,8,1,2,7,3,5,6,0` |
| 21 | Archive of Echoes: Broken Directory | `3N2ZJ3TFKP2PNT29RTU7…` | Sparse Quadratic Instrument | `104,201,202,53,195,2…` |
| 22 | Perspective Survey | `2,10` | Fracture Plane | `41228\|0-2,0-3,0-4,4-…` |
| 23 | Resonance Kernel | `B6D9436KNCCCGTYA9QU4…` | Balanced Severance | `1167\|0,2,6,10,11,14,…` |
| 24 | Ghost Instrument: Coupled Sensors | `-18,-20,-7,-20,-2,-4…` | Line of Sight | `94,-211,137\|R18,R19,…` |
| 25 | Circular Bloom: Repeated Islands | `CAACATAGGCGCACTCACTT…` | Feedback Alphabet | `ED9A5E8A2D9DPGBCMCAG…` |
| 26 | Locked Circuit: Clockwork Labyrinth | `96\|LUUULUUULURRUULUU…` | Ivory Mosaic: Missing Runs | `00011000101100010100…` |
| 27 | Erased Stripes | `XFHSMWBAKT45B3KE7CCP…` | Projective Alphabet | `5L554VC4JNZLCZUPZE8U…` |
| 28 | Cipher Cages | `57682431482765136143…` | Lane Permutation | `QJUXWAGECRDBFV3KFI6Y…` |
| 29 | Feedback Cell | `32546` | Serpentine Film | `ID24AZRKOL4GDB7UEB5M…` |
| 30 | Interaction Ghost | `0,1\|4,3,6,2,-9,13,10…` | Congruence Matrix | `603729340,887191696,…` |
| 31 | Meridian Ash: Broken Datum | `-477,1195\|AT02,AT06,…` | Blackout Timetable | `G00:4,2,2;G01:3,0,2;…` |
| 32 | Threefold Budget | `1205\|B01,B05,B07,B08…` | Unwritten Parities | `01010101010011110100…` |
| 33 | State Bus | `11303203100320212123…` | Stripe Morgue | `RMPAMQCA298L6CQ468EZ…` |
| 34 | Trajectory Forge | `1391,140,-16,-15,3,-…` | Residue Mirror | `96125408731791343383…` |
| 35 | Relative Datum | `1050,-1179,187\|01T02…` | Polyform Foundry | `2YFMZ:3.0,4.0,5.0,3.…` |
| 36 | Fractional Press | `FQTM7RLT2HD2DHUU2PPS…` | Root Register | `96615,271460,324591,…` |
| 37 | Exponent Ledger | `6B5JCSX8C7ABA6CTPR8C…` | Drift Register | `Q7BCFS4VZ,433TURJXE,…` |
| 38 | Split Codeword | `46,75,107,112,122,16…` | Hidden Dendrite | `4:L13,L29;10:L04,L23…` |
| 39 | Anonymous Scans | `R00:1,0,2,1,1,-1,-47…` | Scarred Inscription | `8XZ5WMM6F5X3VF5JGM6W…` |
| 40 | Trellis Echo | `GL6BQBZH2ENXGC82LM5Q…` | Circular Multiplication | `DMESJVNLPTHWCN79ALEZ…` |
| 41 | Drifted Public Clocks | `56074,30631,20006,72…` | Composite Register | `VFYVS5PG2WVCRGC7AH67…` |
| 42 | Triangular Function | `RDRSD4XLMSN4893JDHH6…` | Serial Operators | `15708` |
| 43 | Anisotropic Survey | `3XLEB,4KQ2Z,5LJY4,92…` | Coupled Placement | `8,6,0,4,2,5,9,10,7,3…` |
| 44 | Subset Transcript | `1,5,9,10,11,13,14,15…` | Latent Channel | `792\|HBDBGFGHAHBGEHBD…` |
| 45 | Overlapping Export | `177,195,78,40,101,70…` | Single-Pass Itinerary | `689\|0,13,9,10,12,3,1…` |
| 46 | Red Dispatch: Shared Rig | `C00:J01>J10\|C01:J06>…` | Copper Ledger: Split Settlement | `AC013:-16792,AC016:-…` |
| 47 | Column Cipher | `VYKKACGM2SPGVSV9GWEH…` | Last Logbook: Anonymous Media | `27SRNDPVV35G,UH8TKYK…` |
| 48 | Road Time Audit | `16,32,23,3,2,40,11,1…` | Subset Transcript | `0,1,6,7,9,17,18,19,2…` |
| 49 | Unwritten Parities | `11010001011010001101…` | Projection Calc | `12212112330030221001…` |
| 50 | Cipher Cages | `62185473537218647854…` | Feedback Cell | `19808` |
| 51 | Prism Matrix | `YDOQ5BTE2TWBEKU4LJ5J…` | Violet Transit: Curfew Network | `N00>N03>N09>N15>N17>…` |
| 52 | Weighted Syntax | `128\|A(D(B(B(D(C(1),D…` | State Bus | `31130220211001021313…` |
| 53 | Triangular Function | `95UVWVLB8P7JSNPX2DDC…` | Oblique Datum | `95,121\|T000,T002,T00…` |
| 54 | Copper Ledger: Split Settlement | `AC008:10045,AC017:-7…` | Blackout Timetable | `G00:3,2,2;G01:4,3,2;…` |

</details>

Record 55 decrypts to the flag in plain text. Since every record only decrypts when its
predecessor's answers are correct, reaching a readable record 55 is itself the proof that
the whole chain was solved correctly.

## 4. Script

The opening dispatch takes 20 lines (`python3 opening.py Winter_Protocol.txt`):

```python
import json, sys

head = json.loads(open(sys.argv[1]).readline())
best = {0: {0: (0, ())}}                     # node -> cost so far -> (-reward, path)
for layer in head["layers"]:
    nxt = {}
    for src, dst, cost, reward in layer:
        for spent, (neg, path) in best.get(src, {}).items():
            c, cand = spent + cost, (neg - reward, path + (dst,))
            if c <= head["budget"] and cand < nxt.setdefault(dst, {}).get(c, (1,)):
                nxt[dst][c] = cand           # smaller tuple = more reward, then smaller path
    best = nxt
(neg, path), cost = min((v, c) for costs in best.values() for c, v in costs.items())
print("reward", -neg, "cost", cost)
print("".join(g[n] for g, n in zip(head["glyphs"], path)))
```

```text
reward 9611 cost 228
DISPATCH-F9079D285EC075D731C6DBD159CC7C484DFD95E70E09F47C
```

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/winter-protocol

- **Full solver:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/shared-chain-solver

```bash
python3 solve_winter.py Winter_Protocol.txt      # in scripts/shared-chain-solver
```

It solves all 108 puzzles and prints the flag in about two and a half minutes. It needs `numpy`,
`z3-solver` and `g++`.

The `winter-protocol` folder has the original chain driver from the solve, with solvers for two
puzzle types only.

## 5. Flag

```
BYPASS_CTF{winter_protocol_ab5a310c75cfd31b3c68c296e79018fb}
```
