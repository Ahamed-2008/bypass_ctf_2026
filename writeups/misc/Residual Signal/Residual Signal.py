#!/usr/bin/env python3
# Residual Signal - BYPASS CTF 2026-27
# usage: python3 "Residual Signal.py" streak.png
import re
import sys
import zlib

import numpy as np
from PIL import Image

path = sys.argv[1] if len(sys.argv) > 1 else "streak.png"
img = Image.open(path)
assert img.mode == "RGBA", img.mode
px = np.array(img).astype(int)          # rows, cols, RGBA
H, W, _ = px.shape
print(f"[*] {path}: {W}x{H}")
print(img.info.get("Description", "no Description chunk"), "\n")


def pack(vals):
    """four 2-bit values per byte, first one is the high pair"""
    v = np.array(vals).reshape(-1, 4)
    return (v @ [64, 16, 4, 1]).astype(np.uint8)


# stage 1: rows 0-127, blue channel, plain raster order
ledger = pack(px[:128, :, 2] & 3).tobytes()
assert ledger.startswith(b"FEDRA"), "stage 1 failed"
ledger = ledger.decode("latin1").rstrip()
print("[+] stage 1\n" + ledger + "\n")
want = int(re.search(r"CLEAR / CRC32 / ([0-9A-F]{8})", ledger).group(1), 16)

# stage 2: rows 128+, start = sum(alpha) % 32, snake walk, R G B in turn
bits = []
for y in range(128, H):
    start = px[y, :, 3].sum() % W
    step = -1 if y % 2 else 1
    for k in range(W):
        bits.append(px[y, (start + step * k) % W, len(bits) % 3] & 3)
wire = pack(bits).astype(int)
clear = (np.diff(wire, prepend=73) % 256).astype(np.uint8).tobytes()
assert zlib.crc32(clear) == want, "stage 2 CRC mismatch"
note = clear[:340].decode("latin1").rstrip()
print(f"[+] stage 2, CRC32 {want:08X} ok\n" + note + "\n")

# stage 3: put the 16 takes back in their seats and interleave them
seats = [int(s) for s in re.search(r"((?:\d\d ){15}\d\d)", note)[1].split()]
want = int(re.search(r"Tape CRC32 ([0-9A-F]{8})", note).group(1), 16)
header = clear[340:384]
takes = np.frombuffer(clear[384:], np.uint8).reshape(16, -1)
choir = np.zeros_like(takes)
for take, seat in zip(takes, seats):
    choir[seat] = take[::-1] if seat % 2 else take
pcm = choir.T.reshape(-1)
wav = header + pcm.tobytes()
assert zlib.crc32(wav) == want, "stage 3 CRC mismatch"
open("tape.wav", "wb").write(wav)
print(f"[+] stage 3, CRC32 {want:08X} ok, saved tape.wav")

# stage 4: spectrogram, Hann 256 / stride 128
frames = np.lib.stride_tricks.sliding_window_view(pcm - 128.0, 256)[::128]
mag = np.abs(np.fft.rfft(frames * np.hanning(256), axis=1)).T
mag = mag / mag[2:].max()
db = np.clip(1 + np.log10(mag + 1e-9) / 2, 0, 1)[::-1]    # low notes below
pic = Image.fromarray((db * 255).astype(np.uint8))
pic.resize((pic.width * 3, pic.height * 5), 0).save("spectrogram.png")
print("[+] stage 4, saved spectrogram.png\n")

# the flag is drawn, not stored as text, so draw it in the terminal too
rows = mag[::-1][48:80, 100:480]                # just the text band
rows = np.maximum(rows[:, ::2], rows[:, 1::2]) > 0.12
for top, bot in zip(rows[::2], rows[1::2]):
    print("".join(" ▀▄█"[a + 2 * b] for a, b in zip(top, bot)).rstrip())
