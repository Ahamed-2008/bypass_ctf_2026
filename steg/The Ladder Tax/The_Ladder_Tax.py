#!/usr/bin/env python3
"""The Ladder Tax - BYPASS CTF
pip install numpy pillow cysignals fpylll
python3 The_Ladder_Tax.py The_Ladder_Tax.png
"""
import hashlib
import hmac
import io
import itertools
import json
import random
import struct
import sys
import zlib

import numpy as np
from fpylll import BKZ, LLL, IntegerMatrix
from PIL import Image

N = 43


def sha(b):
    return hashlib.sha256(b).digest()


def compact(x):
    return json.dumps(x, separators=(",", ":")).encode()


def unseal(material, sealed):
    """Envelope: HMAC-SHA256 counter stream keyed by SHA256(material)."""
    key, ct = sha(material), bytes.fromhex(sealed["ciphertext"])
    stream = b"".join(
        hmac.new(key, struct.pack(">I", i), hashlib.sha256).digest()
        for i in range(len(ct) // 32 + 1))
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    assert sha(pt).hex() == sealed["sha256"], "envelope hash mismatch"
    return pt


# ---- 1. APNG frames -------------------------------------------------------
def chunk(t, b):
    return struct.pack(">I", len(b)) + t + b + struct.pack(
        ">I", zlib.crc32(t + b))


def read_apng(path):
    """Return (delay numerator, pixels, scanline filter bytes) per frame."""
    d, p, raw = open(path, "rb").read(), 8, []
    while p < len(d):
        n, t = struct.unpack(">I4s", d[p:p + 8])
        b = d[p + 8:p + 8 + n]
        p += 12 + n
        if t == b"fcTL":
            raw.append([struct.unpack(">IIIIIHH", b[:24]), b""])
        elif t == b"IDAT":
            raw[-1][1] += b
        elif t == b"fdAT":
            raw[-1][1] += b[4:]
    out = []
    for (_, w, h, x, y, num, _), z in raw:
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", z) + chunk(b"IEND", b""))
        px = np.array(Image.open(io.BytesIO(png))).astype(int)
        out.append((num, x, y, px, zlib.decompress(z)[::3 * w + 1]))
    return out


# ---- 2. Survey frames -> JSON spec ----------------------------------------
def survey_spec(surveys):
    X = np.array([s.ravel() for s in surveys])
    planes = []
    for v in itertools.product((1, -1), repeat=7):
        q = np.array((1,) + v) @ X
        if (abs(q) == 4).all():
            planes.append((q > 0).astype(np.uint8))
    shards = {}
    for c in itertools.combinations(planes, 4):
        b = np.packbits(c[0] ^ c[1] ^ c[2] ^ c[3]).tobytes()
        if b[:3] == b"LDR":
            n = int.from_bytes(b[4:6], "big")
            assert sha(b[6:6 + n]) == b[6 + n:38 + n]
            shards[b[:4]] = b[6:6 + n]
    print(f"[+] {len(planes)} bit planes, shards {sorted(shards)}")
    return json.loads(shards[b"LDR0"] + shards[b"LDR1"])


# ---- 3. Patches -> projections --------------------------------------------
def projections(patches):
    weights, votes = 1 << np.arange(11, -1, -1), {}
    for label, copies in patches.items():
        U = np.zeros((3, N), int)
        for e, bits in enumerate(copies):
            v = bits @ weights
            a, b = divmod(int(v[0]), 64)
            for j in range(N):
                U[e, (a * j + b) % N] = v[1 + j]
        votes[label] = U
    total = int(np.median(votes[1], 0).sum())
    proj, damaged = {}, 0
    for label, U in votes.items():
        r = np.median(U, 0).astype(int)
        bad = [t for t in range(N) if len(set(U[:, t])) == 3]
        fits = [c for c in itertools.product(*[U[:, t] for t in bad])
                if r.sum() - r[bad].sum() + sum(c) == total]
        assert len(fits) == 1, "ambiguous repair"
        r[bad] = fits[0]
        damaged += len(bad)
        proj[label] = r
    print(f"[+] {len(proj)} projections, total {total}, "
          f"{damaged} bins repaired by total")
    return proj, total


# ---- 4. Slope labels via moment polynomials -------------------------------
def moment(r, k):
    return sum(int(a) * pow(i, k, N) for i, a in enumerate(r)) % N


def find_slopes(proj):
    def predict(k, s):
        # moment k is a degree-k polynomial in s, leading coeff from y view
        lead = moment(proj[44], k)
        tot = lead * pow(s, k, N)
        for i in range(k):
            y = moment(proj[i + 1], k) - lead * pow(i, k, N)
            num = den = 1
            for j in range(k):
                if j != i:
                    num, den = num * (s - j) % N, den * (i - j) % N
            tot += y * num * pow(den, -1, N)
        return tot % N

    table = {s: [predict(k, s) for k in range(1, 8)] for s in range(N)}
    slopes = {}
    for label, r in proj.items():
        if label == 44:
            continue
        m = [moment(r, k) for k in range(1, 8)]
        hit = [s for s in table if table[s] == m]
        assert len(hit) == 1
        slopes[label] = hit[0]
    return slopes


# ---- 5. Anchors + inverse Radon -------------------------------------------
def read_anchors(filters):
    def b5(q):
        return int("".join(map(str, q)), 5)
    out = []
    for i in range(b5(filters[:4])):
        cell, v = divmod(b5(filters[4 + 8 * i:12 + 8 * i]), 64)
        out.append((*divmod(cell, N), v))
    return out


def reconstruct(proj, slopes, anchors, total):
    miss = sorted(set(range(N)) - set(slopes.values()))
    y, x = np.meshgrid(range(N), range(N), indexing="ij")
    f = np.zeros((N, N))
    for label, r in proj.items():
        idx = y if label == 44 else (x + slopes[label] * y) % N
        f += (r - total / N)[idx]
    f = f / N + total / N**2
    A = np.zeros((len(anchors) + len(miss), N * len(miss)))
    b = np.zeros(len(A))
    for n, (r, c, v) in enumerate(anchors):
        for i, s in enumerate(miss):
            A[n, i * N + (c + s * r) % N] = 1 / N
        b[n] = v - f[r, c]
    for i in range(len(miss)):
        A[len(anchors) + i, i * N:(i + 1) * N] = 1
    u, _, rank, _ = np.linalg.lstsq(A, b, rcond=None)
    for i, s in enumerate(miss):
        f += u[i * N:(i + 1) * N][(x + s * y) % N] / N
    M = np.rint(f).astype(int)
    assert abs(f - M).max() < 1e-6 and M.min() >= 0 and M.max() < 64
    for label, r in proj.items():
        idx = y if label == 44 else (x + slopes[label] * y) % N
        assert (np.bincount(idx.ravel(), M.ravel()) == r).all()
    assert all(M[r, c] == v for r, c, v in anchors)
    print(f"[+] missing slopes {miss}, {len(anchors)} anchors, "
          f"rank {rank}/{A.shape[1]}, matrix exact")
    return M


# ---- 6. Route DP ----------------------------------------------------------
def best_route(M):
    # state: cell, direction, turns, right ladders, down ladders, stamp sum
    INF, shape = 1 << 60, (2, 23, 5, 7, 11)
    cost = np.full((N, N) + shape, INF, np.int64)
    back = np.full((N, N) + shape, -1, np.int8)
    cost[0, 0, 0, 0, 0, 0, 0] = 0
    for r, c in itertools.product(range(N), repeat=2):
        for e, lad, d in itertools.product((0, 1), repeat=3):
            if lad and not M[r, c] >> (4 + e) & 1:
                continue
            k = 3 if lad else 1
            R, C = (r + k, c) if e else (r, c + k)
            if R >= N or C >= N:
                continue
            v, w = int(M[R, C]), (R + 1) * (C + 1)
            pay = ((v % 16 + 4 * lad) << 24) + (
                (131 * R + 197 * C + 53 * v) ^ w) % 997
            turn = int((r or c) and e != d)
            da, db = int(lad and not e), int(lad and e)
            src = np.roll(cost[r, c, d], (w ^ v) % 11, axis=3)
            new = np.full(shape[1:], INF, np.int64)
            new[turn:, da:, db:] = src[:23 - turn, :5 - da, :7 - db] + pay
            better = (new < cost[R, C, e]) & (new < INF)
            cost[R, C, e][better] = new[better]
            back[R, C, e][better] = d * 2 + lad
    e = min((0, 1), key=lambda q: cost[42, 42, q, 22, 4, 6, 5])
    best = int(cost[42, 42, e, 22, 4, 6, 5])
    print(f"[+] route primary {best >> 24}, secondary {best & 0xffffff}")
    r, c, t, a, b, s, path = 42, 42, 22, 4, 6, 5, []
    while r or c:
        d, lad = divmod(int(back[r, c, e, t, a, b, s]), 2)
        path.append([r, c, lad])
        s = (s - (((r + 1) * (c + 1)) ^ int(M[r, c]))) % 11
        k = 3 if lad else 1
        a, b = a - (lad and not e), b - (lad and e)
        r, c = (r - k, c) if e else (r, c - k)
        t -= int((r or c) and e != d)
        e = d
    return [[0, 0, 0]] + path[::-1]


# ---- 7. Truncated linear samples -> lattice -------------------------------
def solve_mod(A, y, p):
    n = len(A)
    Z = [list(r) + [v] for r, v in zip(A, y)]
    for i in range(n):
        k = next(k for k in range(i, n) if Z[k][i] % p)
        Z[i], Z[k] = Z[k], Z[i]
        inv = pow(Z[i][i], -1, p)
        Z[i] = [a * inv % p for a in Z[i]]
        for k in range(n):
            if k != i:
                f = Z[k][i]
                Z[k] = [(a - f * b) % p for a, b in zip(Z[k], Z[i])]
    return [r[n] for r in Z]


def recover_secret(path, observed, size=21):
    p, half = 2**61 - 1, 2**36
    T = [[1 + int.from_bytes(sha(compact([i, path[i], j]))[:8], "big")
          % (p - 1) for j in range(6)] for i in range(1, 37)]
    random.seed(1)
    for attempt in itertools.count(1):
        I = random.sample(range(36), size)
        A = [T[i] for i in I[:6]]
        B = []
        for j in range(6):
            col = solve_mod(A, [int(k == j) for k in range(6)], p)
            B.append([sum(a * b for a, b in zip(T[i], col)) % p
                      for i in I] + [0])
        for k in range(6, size):
            B.append([p * (c == k) for c in range(size)] + [0])
        y = [observed[i] * 2**37 + half for i in I]
        B.append(y + [half])
        L = IntegerMatrix.from_matrix(B)
        LLL.reduction(L)
        BKZ.reduction(L, BKZ.Param(16))
        for row in L:
            v = list(row)
            if abs(v[-1]) != half or max(map(abs, v)) > half:
                continue
            sg = 1 if v[-1] > 0 else -1
            z = solve_mod(A, [y[k] - sg * v[k] for k in range(6)], p)
            bad = [i + 1 for i in range(36) if (sum(
                a * b for a, b in zip(T[i], z)) % p) >> 37 != observed[i]]
            if len(bad) == 2:
                print(f"[+] secret found on subset {attempt}, "
                      f"fake samples {bad}")
                return z


def main():
    frames = read_apng(sys.argv[1])
    base = frames[0][3]
    surveys, patches, filters = {}, {}, list(frames[0][4])
    for num, x, y, px, filt in frames[1:]:
        h, w = px.shape[:2]
        diff = (px - base[y:y + h, x:x + w])[..., 0]
        if num > 200:
            surveys[num] = diff[::2, ::2] // 2, filt
        else:
            patches.setdefault(num, []).append(
                (diff[::6, ::6] > 0).astype(int))
    print(f"[+] {len(frames)} frames")
    for num in sorted(surveys):
        filters += list(surveys[num][1])
    spec = survey_spec([surveys[n][0] for n in sorted(surveys)])
    proj, total = projections(patches)
    M = reconstruct(proj, find_slopes(proj), read_anchors(filters), total)
    path = best_route(M)
    inner = json.loads(unseal(compact(path), spec["sealed"]))
    print("[+] route envelope hash ok")
    z = recover_secret(path, inner["observed"])
    print(unseal(compact(z), inner["sealed"]).decode())


if __name__ == "__main__":
    main()
