#!/usr/bin/env python3
"""BYPASS CTF - The Last Exposure
Usage: python3 The_Last_Exposure.py footage.avi

Stage 1 writes the hidden text of each frame pair to out/.
Stage 2 walks the hash chain over the 20 records typed from those images.
"""
import hashlib
import os
import sys
import cv2, numpy as np
from collections import defaultdict

os.makedirs("out", exist_ok=True)
cap = cv2.VideoCapture(sys.argv[1] if len(sys.argv) > 1 else "footage.avi")
frames = []
while True:
    ok, f = cap.read()
    if not ok: break
    frames.append(f[:, :, 0].astype(int))   # greyscale, one channel is enough

# skip the title cards, group frames by the pixels of the CAP number
seen = defaultdict(list)
for i in range(72, 900):
    seen[frames[i][244:268, 87:195].tobytes()].append(i)

pairs = [v for v in seen.values() if len(v) == 2]
if not pairs:
    sys.exit("no frame pairs found - check the path to footage.avi")
print(len(frames), "frames,", len(pairs), "CAP numbers used twice")

for a, b in pairs:
    d = frames[b][:242] - frames[a][:242]   # crop out the CAP/clock bar
    print(f"{a:3d} {b:3d}  CAP {1000+a}  min {d.min()} max {d.max()}  changed px {np.count_nonzero(d)}")
    cv2.imwrite(f"out/{a}_{b}.png", (d > 0).astype(np.uint8) * 255)


# prev, next, seq, data  (typed out from the 20 images)
R = """
616aaf03 f939324b 03 n0_s1gn4l_
84437af6 8238ab5a 03 n3v3r_
ae1f3985 3fe8e008 04 h3r3
693a93d0 90ac1074 02 th3_w4rd_
2009f83e 92f3b4e7 04 w3nt_d4rk
90ac1074 0669f8d2 03 w4s_
fbd226d1 28aba32f 05 }
9f07be62 693a93d0 01 BYPASS_CTF{
84437af6 04a46b25 03 4lw4ys_
04a46b25 b6cf587a 04 w4tch1ng
d52a77bc 61c61436 05 }
693a93d0 1cc6824c 02 th3_r3l4y_
8238ab5a edf64ad1 04 l0st_f0r3v3r
84437af6 ae1f3985 03 st1ll_
693a93d0 84437af6 02 th3_c4m3r4_
1cc6824c 2009f83e 03 n3v3r_
177cb821 e60c0ef2 02 br0k3n_
0669f8d2 fbd226d1 04 n3v3r_3mpty
8238ab5a d52a77bc 04 bl1nk3d
92f3b4e7 a769b943 05 }
"""
R = [l.split() for l in R.split("\n") if l]
START, END = "9f07be62", "61c61436"

def tag(prev, nn, data):
    return hashlib.sha256(f"{prev}|{nn}|{data}".encode()).hexdigest()[:8]

bad = [r for r in R if tag(r[0], r[2], r[3]) != r[1]]
print(len(R), "records,", len(bad), "with a wrong hash")

def walk(t, n, s):
    nxt = [r for r in R if r[0] == t and int(r[2]) == n]
    if not nxt:
        print("GOOD" if t == END and n == 6 else "dead", t, s)
    for r in nxt:
        walk(r[1], n + 1, s + r[3])

walk(START, 1, "")
