---
title: "The Silence of Fireflies"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: forensics
difficulty: unlisted
points: 150
flag_format: "BYPASS_CTF{...}"
author: "4N5H-007"
---

# The Silence of Fireflies

## 1. Problem

**The Silence of Fireflies** (one ZIP: `The_Silence_of_Fireflies.zip`)

> *September 26, 2033 — Pittsburgh Quarantine Zone*
>
> *A FEDRA patrol recovered a damaged radio receiver from an abandoned Firefly safehouse. Inside its memory were three fragments of a transmission intercepted hours before the entire outpost went silent.*
>
> *The operator assigned to decipher the transmission reported success. Six hours later, his entire squad was found dead.*
>
> *Among his belongings was a bloodstained page torn from his journal.*
>
> *"They knew we were listening."*
>
> *The Fireflies were trying to tell us something. Find out what it was before another patrol is sent out.*

The archive contains three recordings: `Transmission_01.wav`, `Transmission_02.wav`, and `Transmission_03.wav`. Each is a 9.73-second mono PCM recording at 24 kHz.

## 2. Logic — how to find the weakness

The prompt already describes the trap:

- *"three fragments of a transmission"* — the three files are one message, so join them first.
- *"The operator ... reported success. Six hours later, his entire squad was found dead."* — there is an easy answer, and it is the wrong one.
- *"They knew we were listening."* — whatever can be **heard** was put there for the listener. The real message has to be found another way.

That matches the audio, which has two layers in the same recording. The loud 700 Hz tone gives an obvious place to start: short bursts are dots, long bursts are dashes. The resulting message looks like a flag, but the words themselves point to the second layer.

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

A short version that does both stages (`python3 solve.py The_Silence_of_Fireflies.zip`):

```python
import io, sys, wave, zipfile
import numpy as np
from PIL import Image

CODE = dict(zip(".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --.. "
                "----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----. ..--.- -.--. -.--.-".split(),
                "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_()"))
z = zipfile.ZipFile(sys.argv[1])
def pcm(i):
    w = wave.open(io.BytesIO(z.read(f"Transmission_0{i}.wav")))
    return np.frombuffer(w.readframes(w.getnframes()), "<i2")
x = np.concatenate([pcm(i) for i in (1, 2, 3)])

# Layer 1: loud 10 ms blocks are tone; 7 blocks = dot, 21 = dash, a long gap ends a letter
loud = np.sqrt((x[:len(x) // 240 * 240].reshape(-1, 240).astype(float) ** 2).mean(1)) > 2000
edges = np.r_[0, np.flatnonzero(np.diff(loud)) + 1, len(loud)]
morse = "".join(("-" if b - a >= 14 else ".") if loud[a] else (" " if b - a >= 14 else "")
                for a, b in zip(edges, edges[1:]))
print("".join(CODE[c] for c in morse.split()))

# Layer 2: spectrogram of the band above the Morse carrier
frames = np.lib.stride_tricks.sliding_window_view(x, 512)[::280] * np.hanning(512)
level = 20 * np.log10(1 + np.abs(np.fft.rfft(frames, axis=1)).T)[::-1][60:220]
Image.fromarray(np.clip((level - 50) * 8, 0, 255).astype(np.uint8)).resize((1750, 460)).save("spectrogram.png")
```

It prints `BYPASS_CTF(D0NT_TRUST_Y0UR_34RS)` and writes the image shown above, ready to read.

**Github:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the-silence-of-fireflies-scripts

The commented version in the repo does the same: `solve.py` prints the Morse text and saves the spectrogram above as `fireflies-spectrogram.png`.

```bash
python3 -m pip install -r requirements.txt
python3 solve.py /path/to/The_Silence_of_Fireflies.zip
```

## 5. Flag

```text
BYPASS_CTF{YOU_CAN_TRUST_SPECTRO}
```
