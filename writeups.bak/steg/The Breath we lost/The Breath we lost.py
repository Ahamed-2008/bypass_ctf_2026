"""Recover the hidden lexicon from four radiographs and decode the message.

Usage: python3 "The Breath we lost.py" [folder containing Patient_0X.png]
"""
import string
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytesseract
from PIL import Image

TRANSMISSION = (
    "bat yak pin ape sun sun rut cup tin fin den elm net dew urn rag elm "
    "rut ash net dew rut sap urn rag vet ivy vet elm lid"
)
PLATES = [f"Patient_0{i}.png" for i in range(1, 5)]


def recover_lexicon(folder):
    """XOR all four plates and keep only the least significant bit."""
    combined = np.zeros((1024, 1024), dtype=np.uint8)
    for name in PLATES:
        combined ^= np.array(Image.open(folder / name).convert("L"))
    return combined & 1


def runs(mask, max_gap=0):
    """Return (start, end) spans of True values, bridging small gaps."""
    spans = []
    for i in np.flatnonzero(mask):
        if spans and i - spans[-1][1] <= max_gap:
            spans[-1][1] = i + 1
        else:
            spans.append([i, i + 1])
    return spans


def ocr_column(bitmap):
    """OCR one table column, returning (token, symbol) for each line."""
    page = Image.fromarray(((1 - np.pad(bitmap, 20)) * 255).astype(np.uint8))
    page = page.resize((page.width * 2, page.height * 2), Image.LANCZOS)
    config = f"--psm 6 -c tessedit_char_whitelist={string.ascii_letters}=_{{}}"
    text = pytesseract.image_to_string(page, config=config)
    lines = [line.replace(" ", "") for line in text.splitlines() if "=" in line]
    return [line.split("=", 1) for line in lines]


def difference(a, b):
    """Fraction of ink that differs, at the best one-pixel alignment."""
    width = max(a.shape[1], b.shape[1]) + 2
    canvas = np.zeros((a.shape[0], width), dtype=np.uint8)
    canvas[:, 1:1 + a.shape[1]] = a
    best = 1.0
    for shift in range(width - b.shape[1] + 1):
        other = np.zeros_like(canvas)
        other[:, shift:shift + b.shape[1]] = b
        best = min(best, (canvas ^ other).sum() / (a.sum() + b.sum()))
    return best


def read_lexicon(plane):
    """Read every 'token = symbol' entry from the recovered image."""
    # The table lies between the two long horizontal rules.
    rules = np.flatnonzero(plane.sum(axis=1) > 800)
    gap = np.argmax(np.diff(rules))
    table = plane[rules[gap] + 1:rules[gap + 1]]

    # Row bottoms are evenly spaced, so equal-height crops share a baseline.
    rows = runs(table.any(axis=1), max_gap=8)
    height = max(y1 - y0 for y0, y1 in rows)
    entries = []
    for x0, x1 in runs(table.any(axis=0), max_gap=60):
        column = table[:, x0:x1]
        crops = [column[y1 - height:y1] for _, y1 in rows]
        crops = [crop for crop in crops if crop.any()]
        for crop, (token, symbol) in zip(crops, ocr_column(column), strict=True):
            word, _, mark = [
                crop[:, a:b] for a, b in runs(crop.any(axis=0), max_gap=9)
            ]
            letters = [word[:, a:b] for a, b in runs(word.any(axis=0))]
            entries.append((token.lower(), letters, symbol, mark))

    # Every token letter is lowercase. Identical shapes vote on their letter,
    # which corrects isolated OCR mistakes.
    samples = [(letter, shape) for token, letters, _, _ in entries
               for letter, shape in zip(token, letters, strict=True)]

    def identify(shape):
        """Return the lowercase letter with this shape, or None."""
        votes = Counter(c for c, s in samples if difference(shape, s) < 0.05)
        return votes.most_common(1)[0][0] if votes else None

    # A symbol matching no lowercase shape is uppercase or punctuation, and
    # there the OCR reading is used.
    lexicon = {}
    for _, letters, symbol, mark in entries:
        token = "".join(identify(shape) for shape in letters)
        lexicon[token] = identify(mark) or symbol[0]
    return lexicon


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    plane = recover_lexicon(folder)
    Image.fromarray(plane * 255).save(folder / "lexicon.png")
    lexicon = read_lexicon(plane)
    print(f"Recovered {len(lexicon)} lexicon entries")
    print("".join(lexicon[token] for token in TRANSMISSION.split()))


if __name__ == "__main__":
    main()
