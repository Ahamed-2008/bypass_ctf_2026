"""Reveal the hidden lettering in The Colours We Lost. Run with the original PNG."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image

def extract(rgb):
    # On a grey pixel, subtracting the smallest channel gives three zeros.
    delta = rgb - rgb.min(axis=2, keepdims=True)
    difference = (delta > 0).astype(np.uint8) * 255
    # Keep the spatial layout of the bits so the lettering stays readable.
    planes = (rgb & 1) * 255
    return difference, planes

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("-o", "--out", type=Path, default=Path("evidence"))
    args = parser.parse_args()
    with Image.open(args.image) as im:
        rgb = np.asarray(im.convert("RGB"))
    difference, planes = extract(rgb)
    args.out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(difference).save(args.out / "differences.png")
    for i, name in enumerate(("red", "green", "blue")):
        Image.fromarray(planes[:, :, i]).save(args.out / f"{name}.png")
    if rgb.shape[:2] == (1080, 1920):
        # Bounds found by inspecting differences.png in this challenge.
        crop = planes[480:582, 280:745]
        stacked = np.vstack([crop[:, :, i] for i in range(3)])
        Image.fromarray(stacked).save(args.out / "words.png")
        print("Read words.png from top to bottom (red, green, blue).")
    else:
        print("Image size differs from the challenge. Inspect the full planes.")
    print("Files saved in", args.out)
    print("Look up the words in order at https://what3words.com/")

if __name__ == "__main__":
    main()
