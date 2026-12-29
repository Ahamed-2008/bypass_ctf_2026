---
title: "Hollow Automaton"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: reverse
difficulty: TBD
points: 200
flag_format: "BYPASS_CTF{...}"
author: "jasuskixd"
---

# Hollow Automaton

## 1. Problem

**Hollow Automaton** (one file: `Hollow_Automaton.cvm`)

> *An abandoned FEDRA controller still holds the remnants of its final operation. Its operator disappeared before the system could be shut down.*

## 2. Logic — how to find the weakness

The challenge has two halves inside one 1.6 MB file: a small **virtual machine** with its final memory state, and a 55-layer **encrypted archive**. Neither half is enough alone: the VM holds the first password, the archive holds the flag. The prompt maps onto the structure exactly:

- *"An abandoned FEDRA controller."* — a custom machine with 80 byte-sized cells and seven operations. The file header documents both.
- *"The remnants of its final operation."* — the full program and the memory it ended with. The **starting** memory is what is missing.
- *"Its operator disappeared."* — the operator's last message, the dispatch, was that starting memory. It is also the key to the archive.

The file is a list of tagged sections, and reading them shows what each one is for:

| Section | Size (bytes) | Contents | Use |
|---|---|---|---|
| `HEAD` | 383 | Plain-text description of the format | The manual |
| `ASMB` | 288 | 48 instructions, each in logical and scrambled form | Breaks the instruction encoding |
| `TRCE` | 17,165 | 100 short runs with memory before and after | Breaks the memory export and opcode numbers |
| `PROG` | 19,500 | 6,500 scrambled instructions | The final operation |
| `TERM` | 80 | Final memory, as exported | **The starting point for the attack** |
| `ARCI` | 418 | Archive rules in JSON | Keystream rule |
| `ARCV` | 1,614,328 | 55 encrypted layers | Holds the flag |

The archive rules settle how the layers connect:

```text
layer 1 password   = the recovered dispatch
layer n password   = both answers from layer n-1, joined by a newline
layer 55 plaintext = the flag
```

The weakness is twofold. First, **every operation in the VM is reversible**. XOR, ADD, ROL, SWAP, MIX and XORMIX all have an exact inverse, and MUL multiplies by an odd number (`2*b+1`), which always has an inverse mod 256. Nothing is lost while the program runs, so the final memory gives back the starting memory. Second, the three layers of scrambling on top (instruction encoding, memory order and opcode numbers) are **fixed**, and the file ships enough worked examples to recover all of them.

## 3. Attack method

**Stage 1 — the machine.** Recover each scrambling layer from the examples, then run the program backwards:

| Item | Method | Answer |
|---|---|---|
| Instruction encoding | Fit an affine map over GF(2), rejecting bad samples | Fits 46 of 48 samples |
| Memory export | Majority vote per output cell over 100 traces | Cell permutation plus an XOR mask |
| Opcode numbers | Try all 5,040 orders against the traces | 100 of 100 traces match (runner-up: 44) |
| Starting memory | Undo `PROG` from `TERM`, last instruction first | Frame with a valid CRC32 |

```text
opcodes  = 0:ROL 1:ADD 2:MUL 3:MIX 4:XOR 5:XORMIX 6:SWAP
frame    = "CV" | length | data | crc32 | padding
dispatch = DISPATCH-152035707A662EA746BBDF89044EC6E2688DB81D7845FC40
```

**Stage 2 — the archive.** Feed the dispatch into the published keystream rule and open layer 1:

```text
keystream = SHAKE256( "HA" || uint32be(layer) || previous answers )
plaintext = zlib_inflate( ciphertext XOR keystream )
```

Layers 1 to 54 each hold two puzzles with a written specification, **108 in total**. Both answers are needed to open the next layer, so none can be skipped. They fall into a few families:

| Family | Examples | Technique |
|---|---|---|
| Noisy equations | Frozen Recurrence, Split Codeword, Parity Cathedral | Random sampling (RANSAC) and linear algebra mod p |
| Logic grids | Ivory Mosaic, Polyform Foundry, Cipher Cages | Constraint solver (OR-Tools CP-SAT) |
| Routes and schedules | Blackout Timetable, Reservoir Relay, Factory Interlock | Dynamic programming, min-cost flow |
| Lost codes | Broken Telegraph, Trellis Echo, Textile Codec | Huffman, Viterbi and Burrows–Wheeler decoding |
| Audio signals | Quiet Carrier, Spectrum Card, Phantom Choir | Correlation and tone detection |
| Images | Mosaic of Salt, Glass Orchard | Edge matching, least-significant-bit extraction |
| More machines | Clockwork Oracle, Packed Oracle, Halfword Machine | The Stage 1 attack again |

Many puzzles include deliberately false data and state how many entries are wrong. That count is useful: a candidate that leaves exactly that many mismatches is almost certainly right.

**Where it can go wrong**

- **Opcode numbers.** The header lists the operations in order, so I first numbered them 0 to 6 in that order. Memory was then wrong in exactly the cells each instruction touched. That meant the addresses were right and only the operation numbers were shuffled.
- **Textile Codec (layer 9).** Each run is a count and a move-to-front *index*, not a count and a *character*. Repeating index 5 twice gives two different characters, because the table moves after each lookup. With the wrong reading only 3 of the 16 blocks decoded, which looked like file damage rather than a bug.

The result self-verifies: a wrong answer gives a wrong keystream, and the next layer fails to decompress. Reaching layer 55 means both answers in every earlier layer were exactly right.

## 4. Script

The heart of stage 1 is undoing one instruction at a time. In this simplified excerpt of
`recover_dispatch.py`, `program` is the
decoded instruction list, `order` the recovered opcode numbers, and `perm` and `mask` the memory export:

```python
def undo(s, op, a, b):
    if   op == "XOR":    s[a] ^= b
    elif op == "ADD":    s[a] = (s[a] - b) & 255
    elif op == "ROL":    s[a] = (s[a] >> b % 8 | s[a] << 8 - b % 8) & 255
    elif op == "SWAP":   s[a], s[b] = s[b], s[a]
    elif op == "MIX":    s[a] = (s[a] - s[b]) & 255
    elif op == "MUL":    s[a] = s[a] * pow(2 * b + 1, -1, 256) & 255
    elif op == "XORMIX": s[a] ^= s[b]

memory = [0] * 80
for j, value in enumerate(final_export):            # TERM: undo the export first
    memory[perm[j]] = value ^ mask[j]
for op, a, b in reversed(program):                  # then all 6,500 instructions, last one first
    undo(memory, order[op], a, b)

length = memory[2]
print(bytes(memory[3:3 + length]).decode())         # DISPATCH-152035707A66...
```

The full solve is Python 3 with `numpy`, `sympy`, `networkx` and `ortools`, plus one small C++ helper. It reproduces the flag from the raw file:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/hollow-automaton

```bash
pip install -r requirements.txt
CVM=Hollow_Automaton.cvm ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{hollow_automaton_02be89f94ee7acaa85671ca7c3b50e9f}
```
