---
title: "Palimpsest (Field Cipher Machine)"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: crypto
difficulty: hard
points: 150
flag_format: "BYPASS_CTF{...}"
author: "epitaxy"
---

# Palimpsest — Field Cipher Machine

## 1. Problem

**PALIMPSEST** (one ZIP: `palimpsest.zip`, challenge author: devjr)

> *An old field cipher machine turned up in an archive, together with a stack of its traffic. The wiring diagram survived in full. The operating manual did not — in particular, the page describing how the wheels advance between keypresses is gone. Reconstruct the missing mechanism from the surviving traffic, decrypt the final message, and recover the key.*

| File | Contents |
|---|---|
| `README.md` | The prompt and the letter rule |
| `machine.json` | Ten wheels: wiring, how they are linked, and their engaged positions |
| `short_records.json` | 14 short traces (1 to 3 letters) with the windows after **every** keypress |
| `samples.json` | 7 messages (35 to 58 letters) with the windows only at the **end of each word** |
| `final.json` | The target: start windows and ciphertext only |
| `flag.enc` | The flag, encrypted with AES-256-GCM |

## 2. Logic — how to find the weakness

The machine works like Enigma. A letter passes through ten wheels, and each wheel's position (its
**window**, 0 to 25) shifts the wiring. The README gives this part in full:

```text
for w in letter_path:
    x = (wiring[w][(x + window[w]) % 26] - window[w]) % 26
```

Decryption runs the path backwards with the inverse wiring. So if the windows are known at every
keypress, the text can be read straight off. What is missing is how the windows move, and the prompt
says the traffic is enough to work that out.

The key is made from the final message **and** the final windows, so a nearly right rule is no use:

```text
key = SHA256( "PALIMPSEST-v1|" || plaintext letters || "|" || the ten end windows, comma-separated )
```

The two sets of traffic have different jobs. The short records show each single movement but cover few
situations. The long messages cover many situations but hide the steps inside each word. The traffic
has to explain two things the windows never show:

| Hidden state | Starts as | Why it must exist |
|---|---|---|
| A **direction** for each wheel | Forward | Wheels sometimes move back by one |
| A **pointer** to the wheel where the last motion ended | Wheel 7 | The next motion depends on where the last one stopped |

The wheels are linked in a tree, given in `machine.json`:

```text
0 -> 1, 2      1 -> 3, 4      2 -> 5, 6      3 -> 7, 8      4 -> 9
```

## 3. Attack method

**Step 1 — Read the short records.** Ten of the 14 records are a single letter. Comparing the windows
before and after shows which wheels moved, in which direction, and that the moving wheels always form a
connected walk through the tree. Record `R12` shows this over three keypresses:

| Keypress | Wheels that moved | What it shows |
|---|---|---|
| 1 | 3 forward, 7 forward | Motion passes between linked wheels |
| 2 | 3 forward, 7 **back** | A wheel can reverse, so it has a hidden direction |
| 3 | 4 forward, 9 forward | The next keypress can start somewhere else |

**Step 2 — Use the messages to settle the rest.** A beam search runs through each sample message with
the possible rules. At each keypress it keeps the machine states that still produce the known
ciphertext letter, and at each word end it drops those with the wrong windows. Each part of the rule
that gets settled leaves fewer states to follow.

**Step 3 — The finished rule.** One keypress works like this:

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

**Step 4 — Check it.** Replaying the rebuilt machine reproduces all 14 calibration records and all 7 sample
messages exactly — every ciphertext letter and every window. The final
plaintext and end windows then give the key, and the AES-GCM tag on `flag.enc` verifies under it,
confirming the plaintext and the flag.

**Step 5 — Decrypt.** Running the final message backwards through the machine gives:

```text
plaintext   : WBRBCZARZGIIEJVULRSXDDFPSNKEJYGXLKRGODGNBVJFIZPH
end windows : 10,14,17,14,6,25,9,15,4,17
key         : cf5a01829d3798f5aa400ffe779433dd11a128ddff99298025cd948fa9ddac7d
```

**Where it can go wrong.** The final message is random letters, not English, so it gives no sign of
being almost right. Test the rule on the sample messages first. When decrypting, the step also needs
the **plaintext** letter, so each letter has to be decrypted before the wheels are moved.

## 4. Script

With `step()` from above, the rest of the solver is short:

```python
def run(start, text, decrypt=False):
    wheel, direction, pointer, out = start[:], [1] * 10, 7, ""
    for ch in text:
        x = plain = ord(ch) - 65
        for w in reversed(letter_path) if decrypt else letter_path:
            table = wiring_inverse if decrypt else wiring
            x = (table[w][(x + wheel[w]) % 26] - wheel[w]) % 26
        if decrypt:
            plain = x                                 # the wheels follow the plaintext letter
        out += chr(65 + x)
        pointer = step(wheel, direction, (plain + wheel[pointer]) % 10)
    return out, wheel

text, windows = run(final["start_windows"], final["ciphertext"], decrypt=True)
key = hashlib.sha256(f"PALIMPSEST-v1|{text}|{','.join(map(str, windows))}".encode()).digest()
```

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
