---
title: "The Silence of Fireflies"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: forensics
difficulty: unlisted
points: 150
flag_format: "BYPASS_CTF{...}"
author: "Uncredited"
---

# The Silence of Fireflies

## 1. Problem

**The Silence of Fireflies** (one ZIP: `The_Silence_of_Fireflies.zip`)

The archive contains three recordings: `Transmission_01.wav`, `Transmission_02.wav`, and `Transmission_03.wav`. Each is a 9.73-second mono PCM recording at 24 kHz. The goal is to recover the flag hidden in the transmissions.

## 2. Logic — how to find the weakness

The challenge has two layers in the same recording. The loud 700 Hz tone gives an obvious place to start: short bursts are dots, long bursts are dashes. The resulting message looks like a flag, but the words themselves point to the second layer.

| What to inspect | What stands out | Verdict |
|---|---|---|
| File names | The three recordings are numbered `01` through `03` | Join them in that order |
| Tone lengths | Bursts of about 70 ms and 210 ms | Morse code |
| Morse text | `BYPASS_CTF(D0NT_TRUST_Y0UR_34RS)` | Flag-shaped clue |
| Frequencies above the Morse tone | Bright strokes form two rows of glyphs | Read the spectrogram |

The first decode says **“don’t trust your ears.”** The message has a second use as a hint about how to inspect the same audio. Plotting the frequency content over time reveals writing above the audible Morse carrier.

## 3. Attack method

**Stage 1 — the transmissions.** Append the PCM samples from `01`, `02`, and `03` to make one 29.19-second signal. Measure the RMS amplitude in 10 ms blocks. Group the loud blocks into tone bursts and let the longer gaps separate Morse characters.

```text
BYPASS_CTF(D0NT_TRUST_Y0UR_34RS)
```

**Stage 2 — the spectrogram.** Use a 512-sample Hann window and a 280-sample hop. Plot the log magnitude with time running left to right and frequency increasing upward. Crop above the Morse carrier to make both rows of lettering easy to read.

![Spectrogram of the joined recordings, with two rows of Hylian lettering](spectrogram.png)

| Row | Transcription |
|---|---|
| Top | `BYPASSCTFYOUCANT` |
| Bottom | `RUSTSPECTRO` |

The glyphs match the Hylian alphabet. Some letters share a glyph, including `F` and `R`, so the surrounding letters determine which reading fits. Repeated shapes help: the two identical glyphs at positions 5 and 6 are the `SS` in `BYPASS`, and the known prefix `BYPASSCTF` gives nine positions to read the rest from. [Hylian alphabet reference](https://zeldadungeon.net/wiki/Hylian_%28Language%29)

**Where it can go wrong.** The Morse output was my first submission candidate, but it was the clue. The other trap is reading the end of the top row as **“YOU CAN’T.”** The line break falls after the first letter of **TRUST**. Join the rows before splitting them into words. The image omits separators, so put the phrase inside the standard flag wrapper and separate the words with underscores.

## 4. Script

**Github:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the-silence-of-fireflies-scripts

`solve.py` prints the Morse text and saves the spectrogram above as `fireflies-spectrogram.png`.

```bash
python3 -m pip install -r requirements.txt
python3 solve.py /path/to/The_Silence_of_Fireflies.zip
```

## 5. Flag

```text
BYPASS_CTF{YOU_CAN_TRUST_SPECTRO}
```
