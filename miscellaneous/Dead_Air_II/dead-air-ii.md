---
title: "Dead Air II"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: misc
difficulty: TBD
points: 250
flag_format: "BYPASS_CTF{...}"
author: "jasuskixd"
---

# Dead Air II

## 1. Problem

**Dead Air II** (web terminal, no files)

> *Twenty years after the Cordyceps outbreak, a long-abandoned FEDRA evacuation terminal mysteriously comes back online.*
>
> *Every dusk, the voice of a dead officer echoes through the quarantine zone, drawing the infected closer to twelve survivors awaiting a Firefly rescue.*
>
> *The last Firefly operator left behind a fractured system, conflicting testimonies and one final transmission.*
>
> *Silence the broadcast before nightfall. And when you're lost in the darkness, look for the light.*

## 2. Logic — how to find the weakness

The link opens a fake desktop with eight apps, each one a "circuit". Seven are logic puzzles. The eighth, Shut down, is nine real-time rounds followed by a final code. The prompt maps onto the structure:

- *"A fractured system."* — no app is complete by itself. **The rules for one puzzle are printed inside another**, so every app has to be read before anything is solved.
- *"Conflicting testimonies."* — in Dispatch, some callers are replays, and a replay answers every yes/no question backwards.
- *"One final transmission."* — the last code runs all the recovered answers together as one machine.

The scattered rules are the real first step:

| To solve | Read this | Which gives |
|---|---|---|
| Power | Radio | The list of six switch jobs |
| Dispatch | Memory | Replays are arrival slots 2, 5 and 8, not caller IDs |
| Floor plan | Console, Dispatch | How Dev's rig turns, and what breaks the link |
| Isolation | Console, Floor plan | Pad values (A = 10, wrap after 35), and whether to add or subtract |
| Final code | All of them | One "Cutoff" note per app |

The weakness is twofold. First, every puzzle is **small and fully specified**: the largest search is 53,130 combinations, and each circuit has exactly one valid answer, so a wrong one is never ambiguous. Second, the live rounds **trust the client for input**. The server draws each frame as a picture and accepts a pointer position in return, so anything that can read the picture can play.

## 3. Attack method

**Stage 1 — the circuits.** Transcribe the evidence and search each puzzle completely. The East stairwell was used, which means normal plates, clockwise film and adding both pads:

| Circuit | Method | Answer |
|---|---|---|
| Dispatch | Test all 40,320 orders; slots 2, 5 and 8 lie | `BFHGAEDC` |
| Power | Test all 720 ways to assign six jobs to six switches | `655551111312323` |
| Floor plan | Breadth-first search over both runners, dial and bars | `NWSEWSWSESSWEESEENW` |
| Radio | Read each caller's tape at (Power digit + pulse) mod 7; replay tapes run backwards | `214013625226260` |
| Console | Exact cover: nine rotated plates on a 6 × 6 rack | `FFGGGAFFEGAAHCEEAIHCCEIIHHCDDIBBBBDD` |
| Memory | Place 15 beads on a ring; replay voices swap the endpoints | `JBMGFDCAPNEQLKH` |
| Isolation | Test every set of 5 hot lines against the meters | `BDJQR` |

The Floor plan answer is one shortest route (19 commands). The West stairwell also has a 19-command route, and choosing it changes the later circuits.

**Stage 2 — the live rounds.** Three repeaters, three crossings and three antennas. The first repeater was cleared by hand. The rest were scripted, after checking with the organizers that this was allowed:

| Rounds | What the script does |
|---|---|
| Repeaters | Tracks all nine identical lights together so they do not swap when they cross; holds while the top trace is a wave |
| Crossings | Times each moving gap. For the third, fits a sine wave to every gate and plans one route with room for both followers |
| Antennas | Makes a short test push to learn how the controls are rotated, then aims ahead of the ring |

**Stage 3 — the cutoff.** The final code is fifteen letters, one per beat. The hand starts on the first bead moving forward, and each beat does this:

```text
voice = order[beat mod 8]                  a replay voice reverses the hand first
hop   = Radio[beat] + 1
bead  = move the hand by hop around the 15 Memory beads
line  = ( pad(bead) + beat ) mod 25        0 = A ... 24 = Y
rack  = socket(bead) + hop if line is HOT, else socket(bead) - hop    (wrap at 36)
```

```text
code = FDAAAAFGEDGAFBF
```

**Where it can go wrong.** The live rounds punish a slow connection, not only bad aim. With replies taking about 300 ms, a version that stayed within a few pixels of the light still scored only 58%, because the server credits a limited slice of time per frame. Sending input on a fixed 130 ms timer, and predicting further ahead to match, raised that to 99%. On the third antenna the rings also move and turn green while the cross is inside, so a script that only looks for amber loses them.

The result self-verifies: once the live rounds are done, the terminal prints the first two beats of the cutoff (`G, Q, HOT, 7` and `B, M, COLD, 36`). Both match the calculation, so the code can be checked before it is committed.

## 4. Script

The final code can be worked out from the other answers alone:

```python
order   = "BFHGAEDC"                                  # Dispatch
radio   = "214013625226260"
rack    = "FFGGGAFFEGAAHCEEAIHCCEIIHHCDDIBBBBDD"      # Console
beads   = "JBMGFDCAPNEQLKH"                           # Memory
hot     = "BDJQR"                                     # Isolation
replays = {2, 5, 8}                                   # arrival slots that lie

position, direction, code = 0, 1, ""                  # East stairwell: first bead, moving forward
for beat in range(15):
    if beat % 8 + 1 in replays:
        direction = -direction
    hop = int(radio[beat]) + 1
    position = (position + direction * hop) % 15
    bead = beads[position]
    socket = int(bead, 36)                            # A = 10, B = 11, ...
    line = chr(65 + (socket + beat) % 25)
    slot = (position + hop if line in hot else position - hop) % 36
    code += rack[slot]
    print(order[beat % 8], hop, bead, line, "HOT" if line in hot else "COLD", slot + 1, rack[slot])
print(code)
```

The first two lines it prints, `B 3 G Q HOT 7 F` and `F 2 B M COLD 36 D`, contain the two beats the
terminal shows. The last line is the code.

The offline solve is Python 3 standard library only and reproduces all seven circuits and the final code in under a second. The live rounds need a browser on the running terminal:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/dead-air-ii

```bash
./run_all.sh
```

```js
await deadAir.next()   // in the browser console, once per live round
```

## 5. Flag

```text
BYPASS_CTF{l00k_f0r_th3_l1ght_1d4f41bc2129769fda02664bf1378c17eab2a0321f56c0ea}
```
