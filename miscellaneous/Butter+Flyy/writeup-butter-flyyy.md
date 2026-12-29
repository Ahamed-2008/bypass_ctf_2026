---
title: "Butter+Flyyy"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: misc
difficulty: unlisted
points: 150
flag_format: "BYPASS_CTF{...}"
author: "Jack Sparrow"
---

# Butter+Flyyy

## 1. Problem

**Butter+Flyyy** (one ZIP: `butterflyy.zip`)

> *The cities went quiet long ago, but the birds never left.*
>
> *Some say that wire once carried five voices, and each voice owned a single word. None of them ever spoke alone, and a thing said in the wrong order is only noise. Let them speak the way a man speaks when he vouches for himself, and the sky behind them will remember where each one stood.*
>
> *But what sat on that wire was never only what the eye can see.*

The archive contains five PNG strips named `a.png`, `am.png`, `boy.png`, `good.png`, and `i.png`. Each shows part of the same scene, with birds perched on two wires.

## 2. Logic — how to find the weakness

The filenames are the five words from the prompt. The line about a man vouching for himself gives them an order: **“I am a good boy.”** Arranging the strips that way also lines up both wires and the skyline.

| What to inspect | What stands out | Verdict |
|---|---|---|
| File names | Five words that form a sentence | Read `i → am → a → good → boy` |
| Wire and skyline | Both continue across the joins in that order | Rebuild one image |
| PNG structure | No text chunks or bytes after `IEND` | Inspect the pixels |
| RGB channel values | The least significant bits contain a flag string | Read the joined image as a bitstream |

The birds make the scene recognizable, and their poses look like a possible alphabet. The last line of the prompt points toward a second layer: *“what sat on that wire was never only what the eye can see.”* Changing the lowest bit of an RGB value changes that channel by at most one, so the text can sit in the pixels without visibly marking the image.

## 3. Attack method

**Stage 1 — the strips.** Read the PNG members from the ZIP and join them side by side. All five are 756 pixels high. The result is a **1344 × 756** RGB image.

```text
i.png | am.png | a.png | good.png | boy.png
```

**Stage 2 — the pixels.** Scan the joined image left to right, top to bottom. For each pixel, take `R & 1`, `G & 1`, then `B & 1`. Pack each group of eight bits into one byte with the first bit in the most significant position. Search the resulting bytes for `BYPASS_CTF{`.

```text
Image order: i am a good boy (1344 × 756)
Flag byte offset: 151302
BYPASS_CTF{YOu_GOt_FlaG}
```

**Where it can go wrong.** Join the pixels before reading the bits. In the joined image, each row crosses all five strips before the next row begins. Reading each strip separately and concatenating its bitstream changes that order. The surrounding bytes can look like noise, so search for the flag prefix and preserve the mixed case exactly.

## 4. Script

The core of the solve needs only `numpy` and `Pillow` (`python3 solve.py butterflyy.zip`):

```python
import io, re, sys, zipfile
import numpy as np
from PIL import Image

z = zipfile.ZipFile(sys.argv[1])
strips = [np.array(Image.open(io.BytesIO(z.read(f"handout/{w}.png")))) for w in "i am a good boy".split()]
image = np.concatenate(strips, axis=1)               # join first, then read the bits
data = np.packbits(image.ravel() & 1).tobytes()      # R, G, B of each pixel, row by row
m = re.search(rb"BYPASS_CTF\{\w+\}", data)
print(image.shape, m.start(), m.group().decode())
```

The repo version can also save the joined picture:

- **Github:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/butter-flyyy-scripts

```bash
python3 -m pip install -r requirements.txt
python3 solve.py /path/to/butterflyy.zip --image birds-on-a-wire.png
```

## 5. Flag

```text
BYPASS_CTF{YOu_GOt_FlaG}
```
