#!/usr/bin/env python3
"""The Hidden Dungeon (Bypass CTF 2026) - find the map fragment in the world.

    python3 the_hidden_dungeon.py map_fragment.png 6234770277172948849

Needs numpy, Pillow, git and gcc. Written for fragments that are all deep ocean.
"""
import pathlib
import subprocess
import sys
import time

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
LIB = HERE / "cubiomes"
REPO = "https://github.com/xpple/cubiomes"
COMMIT = "c99af1afdb4e4a17300e8ee281fdf72f646dda01"
CFLAGS = ["-O3", "-march=native", "-ffp-contract=off", "-fwrapv", "-w"]
CELL = 16                               # pixels per map square
BLOCKS = 4                              # blocks per map square
RINGS = [(0, 40), (41, 130), (131, 250)]  # search radius in 1024-block tiles


def build(w, h):
    """Compile the search for a w x h window against the seed library."""
    if not LIB.exists():
        subprocess.run(["git", "clone", "-q", REPO, str(LIB)], check=True)
        subprocess.run(["git", "-C", str(LIB), "checkout", "-q", COMMIT], check=True)
    objects = LIB / "objects"
    if not objects.exists():
        objects.mkdir()
        sources = [p for p in [*LIB.glob("*.c"), *LIB.glob("features/*.c")]
                   if p.name not in ("tests.c", "xradv.c", "terrainnoise.c")]
        subprocess.run(["gcc", *CFLAGS, f"-I{LIB}", "-c", *map(str, sources)],
                       cwd=objects, check=True)
    exe = HERE / f"search_{w}x{h}"
    subprocess.run(["gcc", *CFLAGS, f"-DW={w}", f"-DH={h}", f"-I{LIB}",
                    str(HERE / "the_hidden_dungeon.c"), *map(str, objects.glob("*.o")),
                    "-lm", "-lpthread", "-o", str(exe)], check=True)
    return exe


def read_fragment(path):
    """Return the slope of every map square, a mask, and the icon position in squares."""
    img = np.asarray(Image.open(path).convert("RGB")).astype(int)
    ph, pw, _ = img.shape

    def phase(axis):
        edges = np.abs(np.diff(img, axis=axis)).sum(2).astype(bool).sum(1 - axis)
        return max(range(CELL), key=lambda s: edges[(s - 1) % CELL::CELL].sum())

    ox, oy = phase(1), phase(0)

    def centres(offset, size):
        edges = [0] * (offset > 0) + list(range(offset, size, CELL)) + [size]
        return [(a + b) // 2 for a, b in zip(edges, edges[1:])]

    xs, ys = centres(ox, pw), centres(oy, ph)
    r, g, b = np.moveaxis(img[np.ix_(ys, xs)], 2, 0)
    # deep ocean is (0,0,48): lit squares gain 8 per unit of slope, shaded ones lose 2
    slope = np.where(r > 0, r / 8, (b - 48) / 2)

    cx = (pw / 2 - ox) / CELL + (ox > 0)
    cy = (ph / 2 - oy) / CELL + (oy > 0)
    mask = np.ones(slope.shape)
    mask[int(cy + .5) - 1:int(cy + .5) + 2, int(cx) - 1:int(cx) + 2] = 0  # spawner icon
    if ((r != g) & (mask > 0)).any():
        sys.exit("This fragment is not all deep ocean, so the colours need another rule.")
    return slope, mask, cx, cy


def orientations(slope, mask, cx, cy):
    """Yield the fragment in all 4 rotations, then mirrored."""
    for mirrored in (False, True):
        s, m, x, y = slope, mask, cx, cy
        if mirrored:
            s, m, x = s[:, ::-1], m[:, ::-1], s.shape[1] - x
        for turn in range(4):
            yield f"{'mirrored, ' if mirrored else ''}{90 * turn} deg clockwise", s, m, x, y
            s, m, x, y = np.rot90(s, -1), np.rot90(m, -1), s.shape[0] - y, x


def shade(slope):
    """Draw slopes with the map's own colours."""
    s = np.round(slope * 2) / 2
    up = np.clip(s * 8, 0, 255)
    rgb = np.stack([up, up, np.where(s > 0, 48 + up * 207 / 255, np.clip(48 + s * 2, 0, 48))], 2)
    return Image.fromarray(rgb.astype(np.uint8)).resize(
        (slope.shape[1] * CELL, slope.shape[0] * CELL), Image.NEAREST)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    seed, start = sys.argv[2], time.time()
    views = list(orientations(*read_fragment(sys.argv[1])))
    print(f"fragment: {views[0][1].shape[1]} x {views[0][1].shape[0]} squares")
    programs = {v[1].shape: None for v in views}
    for h, w in programs:
        programs[h, w] = build(w, h)

    for r0, r1 in RINGS:
        print(f"searching {r0 * 1024:,} to {(r1 + 1) * 1024:,} blocks from spawn")
        for name, s, m, x, y in views:
            template = HERE / "template.bin"
            template.write_bytes(s.astype(np.float32).tobytes() + m.astype(np.float32).tobytes())
            exe = programs[s.shape]
            out = subprocess.run([str(exe), seed, str(template), str(r0), str(r1)],
                                 capture_output=True, text=True).stdout.split()
            print(f"  {name:32} {'match r=' + out[1] if out else '-'}", flush=True)
            if not out:
                continue
            left, top = int(out[2]), int(out[3])
            print(f"dungeon: X {int(np.floor(left + x * BLOCKS))}  "
                  f"Z {int(np.floor(top + y * BLOCKS))}   ({time.time() - start:.0f}s)")
            dump = subprocess.run([str(exe), seed, "dump", str(left), str(top)],
                                  capture_output=True, text=True, check=True).stdout
            world = np.array([row.split() for row in dump.splitlines()], float)
            a, b = shade(s), shade(world)
            both = Image.new("RGB", (a.width, a.height * 2 + 24), "white")
            both.paste(a, (0, 0))
            both.paste(b, (0, a.height + 24))
            both.save(HERE / "comparison.png")
            return
    print("no match")


if __name__ == "__main__":
    main()
