#!/usr/bin/env python3
"""Reassemble the Butter+Flyyy image strips and recover the RGB bit payload."""

import argparse
import io
from pathlib import Path
import re
import zipfile

import numpy as np
from PIL import Image


WORDS = ("i", "am", "a", "good", "boy")
FLAG_PATTERN = re.compile(rb"BYPASS_CTF\{[A-Za-z0-9_]+\}")


def load_strips(archive_path):
    strips = []
    with zipfile.ZipFile(archive_path) as archive:
        for word in WORDS:
            member = f"handout/{word}.png"
            with Image.open(io.BytesIO(archive.read(member))) as image:
                if image.mode != "RGB":
                    raise ValueError(f"Expected RGB pixels in {member}")
                strips.append(np.array(image))
    return np.concatenate(strips, axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="The original butterflyy.zip")
    parser.add_argument("--image", type=Path, help="Optionally save the reconstructed PNG")
    args = parser.parse_args()

    pixels = load_strips(args.archive)
    if args.image:
        Image.fromarray(pixels).save(args.image)

    # Flatten in row-major order with the RGB channels interleaved per pixel.
    bits = pixels.ravel() & 1
    packed = np.packbits(bits, bitorder="big").tobytes()
    matches = list(FLAG_PATTERN.finditer(packed))
    if len(matches) != 1:
        raise SystemExit(f"Expected one flag in the bitstream, found {len(matches)}")

    match = matches[0]
    height, width, _ = pixels.shape
    print(f"Image order: {' '.join(WORDS)} ({width} × {height})")
    print(f"Flag byte offset: {match.start()}")
    print(match.group().decode("ascii"))


if __name__ == "__main__":
    main()
