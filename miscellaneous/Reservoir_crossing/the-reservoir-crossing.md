---
title: "The Reservoir Crossing"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: misc
difficulty: medium
points: 100
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# The Reservoir Crossing

## 1. Problem

**The Reservoir Crossing** (single file: `The_Reservoir_Crossing.txt`)

We did not keep a copy of the prompt. The file itself states every rule needed.

## 2. Logic — how to find the weakness

The `.txt` file is really JSON. Inside are three parts: an unencrypted `register` with three route/scheduling problems, a `token` specification, and a `notebook` containing 21 sealed field notes (`pages`, numbered 1–21) along with a `salt` and the exact decryption rule.

There is no broken cipher here — the notebook is a straight sequential hash chain where every page locks the next one behind its exact canonical answer:

```text
key       = SHA256(UTF-8(previous_answer) || salt)
keystream = HMAC-SHA256(key, uint16be(n) || uint32be(0)) || HMAC-SHA256(key, uint16be(n) || uint32be(1)) || ...
plaintext = zlib_inflate(base64_decode(body) XOR keystream)
```

Each decrypted note also carries an expected `sha256` digest of its inflated plaintext, so you know immediately whether your answer is exact before moving on. The catch is that there is zero slack: a single wrong tie-break, off-by-one rounding, or misordered output string changes the SHA-256 key completely and turns the next page into garbage.

The initial `previous_answer` is the lowercase hex SHA-256 of the compact ASCII JSON array solving the three opening `register` tasks (`Fuel route`, `Dispatch jobs`, and `Relief assignment`). After that, each of the 20 decrypted notes (`1` through `20`) presents one self-contained optimization, inference, or reconstruction problem whose exact canonical answer unlocks note `n + 1`, until note `21` inflates directly to the literal flag.

## 3. Attack method

**Step 1 — The register.** Three opening problems are given in the clear:

| Task | Rule | Method | Result |
|---|---|---|---|
| Fuel route (14 nodes, 57 links, 4 portals) | Reach node 13 with at most 40 fuel and at most one portal jump; smallest `[time, fuel, portal used]` | Dijkstra over (node, fuel, portal used) | `[17,5,0]` |
| Dispatch jobs (12 jobs) | One worker; most profit, then earliest finish, then smallest job mask | Dynamic programming in deadline order | `[250,30,3821]` |
| Relief assignment (8 × 8) | Cheapest assignment with a quota of 2 for group 0 | Dynamic programming over used couriers | `[72,[3,0,4,6,7,2,5,1]]` |

**Step 2 — The token.** Write the three results as JSON with no spaces and hash it:

```text
SHA256( [[17,5,0],[250,30,3821],[72,[3,0,4,6,7,2,5,1]]] )
  = 118b96c7e5f9b1decd189f4e6955a19baffb89e48e04ab35275c3614cf02c3ab
```

This opens note 1.

**Step 3 — The notes.** Each note describes one problem and the exact format of its answer. That
answer opens the next note. The last column shows how each answer starts, for checking your own run:

| Note | Problem | Method | Answer starts with |
|---|---|---|---|
| 1 | Toll route with curfews, colours and two checkpoints | Dynamic programming in node order, dropping routes that are worse in every way | `N00>N05>N10>N15>N21>N25>…` |
| 2 | Oscillator with a shifted, damaged sensor | Run the motion backwards from the known end for each setting; keep the one with 25 of 31 good readings | `-25,-19,17,119,-1,3,-417\|24,…` |
| 3 | 24 × 24 nonogram with erased clues | Line solving plus search | `101111001011010000111010…` |
| 4 | 14 tasks, 7 crews, one shared rig | List the valid pairs per crew, then combine | `C00:J06>J13\|C01:J03>J12\|…` |
| 5 | 8 × 8 Latin square with sum cages | Backtracking | `132785462543618764725831…` |
| 6 | Family tree from noisy distances | Take the value reported 5 times out of 7, then merge from the lowest | `5:L12,L15;19:L10,L23;…` |
| 7 | Pipe network, move 21 units | Minimum-cost flow | `164427914\|P001:7,P004:14,…` |
| 8 | Choose items by total mass, flux and class counts | Meet in the middle (392 × 343 halves) | `M00,M03,M05,M07,M08,M10,…` |
| 9 | Match 23 objects between two registries | Vote each axis, sign and offset; match on 4 of 5 channels | `2ATFMHE:DBSPABM,2TC3HQ7:…` |
| 10 | 11 instruments at 11 sites | Branch and bound (C++) | `1,5,9,3,8,6,4,7,2,10,0\|8021` |
| 11 | Pack 15 items, some incompatible | Dynamic programming over 111 valid bins | `7\|0,1;2,3;4,6,9;5,7;8,10;…` |
| 12 | Split a 22-vertex graph in half | Exhaustive search with quotas (C++) | `1797\|0,1,3,5,7,9,11,16,18,…` |
| 13 | Cut a 56-sided plate into triangles | Interval dynamic programming with tie-breaks | `45051\|0-7,0-54,1-3,1-7,…` |
| 14 | Cheapest parse of a sequence | CYK dynamic programming | `111\|A(A(A(A(A(1),B(D(0),…` |
| 15 | Knapsack with three budgets | Branch and bound (C++) | `1500\|B01,B03,B06,B07,B10,…` |
| 16 | Number from shuffled mixed-radix digits | Find the shuffle from the probes | `3131670507290` |
| 17 | Reversible machine with unknown opcodes | See the worked example | `824c24f1320b574627e58beb…` |
| 18 | 9-tap filter with false readings | Fit random subsets; keep 32 of 41 readings; undo the rotation | `2W8W7UT4MKB6XWLLDL93Y3FC…` |
| 19 | Track one object among false detections | Solve speed and acceleration from pairs of detections; keep the path seen at every tick | `-884,-603,-8,-8,2,-1\|-884,…` |
| 20 | Schedule 5 jobs on shared machines | Exhaustive search with pruning (C++) | `32\|0,0,0,1,2,2,3,2,4,3,1,4,…` |

**A worked example: note 17.** A small machine has 20 one-byte registers and seven instructions
with unknown numbers. Each test run gives the registers before, the instructions, and the
registers after, with the output positions shuffled.

1. Find the shuffle first. In runs that never touch register `c`, its value is unchanged, so the
   one output position that always equals it is where `c` ends up.
2. Runs that use a single instruction type rule out most meanings for that number.
3. Try the remaining assignments against every run. Exactly one fits them all.
4. Run the main program backwards from its final state, inverting each instruction. `MUL` can be
   undone because its factor is always odd.

Where Python backtracking got slow on the harder combinatorial notes (notes 10, 12, 15, and 20), dropping into small `g++ -O3` branch-and-bound/DP helpers cleared them in a fraction of a second. Every note's answer validated cleanly against the next note's `sha256` digest, and solving note `20` decrypted note `21` directly to the flag.

**Where it can go wrong.** Many notes add a tie-break rule for solutions of equal cost, and only the
one it picks is the key. Finding the best cost alone is not enough. When a note will not open,
check the answer's format and tie-break before suspecting the solver.

## 4. Script

Every note is opened by the same function. This runs as is, and shows both ends of the chain
(`python3 open_note.py The_Reservoir_Crossing.txt`):

```python
import base64, hashlib, hmac, json, struct, sys, zlib

book = json.load(open(sys.argv[1]))["notebook"]

def open_note(n, previous):
    """decrypt note n with the exact answer to note n-1; raises if that answer is wrong"""
    page = book["pages"][n - 1]
    key = hashlib.sha256(previous.encode() + bytes.fromhex(book["salt"])).digest()
    body = base64.b64decode(page["body"])
    stream = b"".join(hmac.digest(key, struct.pack(">HI", n, i), "sha256") for i in range(len(body) // 32 + 1))
    plain = zlib.decompress(bytes(a ^ b for a, b in zip(body, stream)))
    assert hashlib.sha256(plain).hexdigest() == page["sha256"]
    return plain.decode()

register = [[17, 5, 0], [250, 30, 3821], [72, [3, 0, 4, 6, 7, 2, 5, 1]]]
token = hashlib.sha256(json.dumps(register, separators=(",", ":")).encode()).hexdigest()
print(token)
print(open_note(1, token)[:66])
print(open_note(21, "32|0,0,0,1,2,2,3,2,4,3,1,4,3,1,4"))          # the answer to note 20
```

The chain helper and individual note solvers live in the repo rather than inline here:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the_reservoir_crossing_scripts

`run_all.sh` solves the register and all 20 notes and prints the flag in about 4 seconds. It needs
only Python 3 and `g++`.

```bash
RESERVOIR=The_Reservoir_Crossing.txt ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{c4rry_7h3_w319h7_70937h3r}
```
