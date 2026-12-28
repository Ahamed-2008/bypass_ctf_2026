---
title: "Palimpsest (Field Cipher Machine)"
ctf: "BYPASS CTF 2025"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy (Claude-assisted)"
---

# Palimpsest — Field Cipher Machine

## Summary

A rotor-style cipher machine with hidden state (per-wheel direction + a pointer) whose
stepping rule is only partially documented. Recover the full stepping rule from a few
calibration traces and sample messages via beam search, then replay the machine to
decrypt `flag.enc` (AES-GCM, key = SHA-256 of the recovered end-state).

## Solution

### Step 1: Recover the hidden stepping rule by beam search

The machine has state the published windows don't reveal: each wheel has a **direction**
(all start +1) and a **pointer** marking where the last motion ended (starts at wheel
7). The short traces alone can't pin the rule, so run a beam search over the sample
messages, constrained by the known plaintext letters and word-end windows, recovering
the motion at each keypress. Each recovered rule sharpens the next decode. The stepping
per encrypted letter:

1. Starting wheel = `(plaintext_letter + window[pointer]) mod 10` — the last piece
   found; the README hides that it depends on the plaintext.
2. Move that wheel one step in its current direction.
3. If another wheel pushed it and the pusher's window is now higher, flip its direction
   (affects this step's child choice and its next move).
4. Propagate: if it landed on an engaged position, the parent moves next; else a child
   (first child if forward, second if reversed; only-child always used).
5. Stop when there's no next wheel or it already moved this keypress; pointer stays on
   the last wheel moved.

### Step 2: Replay and decrypt

Replaying the rebuilt machine reproduces all 14 calibration records and all 7 sample
messages exactly. The end windows give the AES key; the AES-GCM tag on `flag.enc`
verifies, confirming the plaintext.

```bash
# solve.py checks all traffic, then prints the flag (needs `cryptography`)
python3 -I solve.py /home/dhanish/Downloads/palimpsest
```

| Item | Value |
|---|---|
| Plaintext | `WBRBCZARZGIIEJVULRSXDDFPSNKEJYGXLKRGODGNBVJFIZPH` |
| End windows | `10,14,17,14,6,25,9,15,4,17` |
| AES key (SHA-256) | `cf5a01829d3798f5aa400ffe779433dd11a128ddff99298025cd948fa9ddac7d` |

## Flag

```
BYPASS_CTF{the_quill_remembers_which_way_it_last_turned}
```
