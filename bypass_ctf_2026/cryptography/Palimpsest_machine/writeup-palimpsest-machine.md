---
title: "Palimpsest (Field Cipher Machine)"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: crypto
difficulty: hard
points: 250
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Palimpsest — Field Cipher Machine

## 1. Problem

**Palimpsest (Field Cipher Machine)**

## 2. Logic — how to find the weakness

A folder of files is given: `machine.json`, `samples.json`, `short_records.json`,
`final.json`, `flag.enc` and a `README`. The machine is a rotor-style cipher with ten
wheels, and `flag.enc` is AES-GCM where the key is the SHA-256 of the machine's state
after encrypting a known message.

The README describes the layout but is deliberately incomplete about how the wheels
step. The published traces only show the wheel "windows" after each keypress, not the
machine's hidden state — and there are two pieces of hidden state the windows never
reveal: each wheel has a **direction** (all start forward) and there is a **pointer**
marking which wheel the last motion ended on (it starts at wheel 7). The short records
alone are too few to pin down the stepping rule, so the rule has to be recovered from
the longer sample messages, where known plaintext and word-end windows constrain what
the wheels must have done.

## 3. Attack method

The stepping rule is recovered with a beam search over the sample messages. At each
keypress the search keeps the candidate machine states consistent with the known
plaintext letter and the given window, and each rule fragment that gets fixed makes the
next decode sharper. Worked all the way through, the stepping rule comes out as:

1. The starting wheel for a keypress is `(plaintext_letter + window[pointer]) mod 10` —
   the key detail the README hides, that stepping depends on the plaintext.
2. That wheel moves one step in its current direction.
3. If another wheel pushed it and the pusher's window is now higher than its own, its
   direction flips (affecting both this step and its next move).
4. Motion propagates: if the wheel landed on an engaged position its parent moves next;
   otherwise a child moves (first child if forward, second if reversed; an only child is
   always used).
5. It stops when there is no next wheel or that wheel already moved this keypress; the
   pointer stays on the last wheel that moved.

In code, one keypress is:

```python
def step(wheel, direction, n):              # n = (plaintext_letter + wheel[pointer]) % 10
    visited, pusher = [], None
    while True:
        wheel[n] = (wheel[n] + direction[n]) % 26
        visited.append(n)
        if pusher is not None and wheel[pusher] > wheel[n]:
            direction[n] = -direction[n]
        if wheel[n] in engaged[n]:
            nxt = parent[n]
        elif not children[n]:
            nxt = -1
        else:
            nxt = children[n][0] if len(children[n]) == 1 or direction[n] == 1 else children[n][1]
        if nxt < 0 or nxt in visited:
            return n                        # the new pointer
        pusher, n = n, nxt
```

Replaying the rebuilt machine reproduces all 14 calibration records and all 7 sample
messages exactly — every ciphertext letter and every window. The end windows for the
final message give the SHA-256 key, and the AES-GCM tag on `flag.enc` verifies under it,
confirming the plaintext and the flag.

For reference, the final message is
`WBRBCZARZGIIEJVULRSXDDFPSNKEJYGXLKRGODGNBVJFIZPH`, the end windows are
`10,14,17,14,6,25,9,15,4,17`, and the AES key is
`cf5a01829d3798f5aa400ffe779433dd11a128ddff99298025cd948fa9ddac7d`.

## 4. Script

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/palimpsest-machine

`solve.py` is the complete solver. It replays all 14 calibration records and 7 sample messages,
and decrypts the flag once they match. It needs `pycryptodome`. The `exploration/` folder has the
rough scripts used to work out the stepping rule.

```bash
python3 solve.py /path/to/challenge_folder
```

## 5. Flag

```
BYPASS_CTF{the_quill_remembers_which_way_it_last_turned}
```
