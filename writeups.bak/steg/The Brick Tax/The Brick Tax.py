#!/usr/bin/env python3
"""The Brick Tax - usage: python3 "The Brick Tax.py" The_Brick_Tax1.png"""
import hashlib
import hmac
import json
import sys
import zlib
from collections import Counter

import numpy as np
from ortools.sat.python import cp_model
from PIL import Image

P, N = 353, 10                       # grid side (prime), wall side
CODEBOOK = [0, 3, 5, 6, 8, 11, 13, 14, 17]


def compact(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def unseal(sealed, material):
    """XOR with an HMAC-SHA256 counter stream, then check the plaintext hash."""
    key = hashlib.sha256(compact(material)).digest()
    ct = bytes.fromhex(sealed["ciphertext"])
    stream = b"".join(hmac.new(key, i.to_bytes(4, "big"), "sha256").digest()
                      for i in range(len(ct) // 32 + 1))
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    assert hashlib.sha256(pt).hexdigest() == sealed["sha256"], "wrong key"
    return pt


# ---------------------------------------------------------------- level 1
def load_passes(path):
    a = np.array(Image.open(path).convert("RGB")).astype(int)
    out = []
    for name, d in (("R-G", a[..., 0] - a[..., 1]),
                    ("B-G", a[..., 2] - a[..., 1])):
        cells = d.reshape(P, 6, P, 6).transpose(0, 2, 1, 3).reshape(P, P, 36)
        assert (cells.min(2) == cells.max(2)).all()
        g = (cells[..., 0] + 6) // 2
        marks = [tuple(map(int, m)) for m in np.argwhere(g > 3)]
        out.append((g % 4, marks))
        print(f"[1] {name}: values {np.unique(d).tolist()}, marks (y,x) {marks}")
    return out


# ---------------------------------------------------------------- level 2
def align(red, blue):
    (r, (A, B)), (b, bm) = red, blue
    assert A[0] == B[0]              # both red marks sit on one row
    inv = pow(B[1] - A[1], -1, P)
    rng = np.random.default_rng(0)
    ys, xs = rng.integers(0, P, 600), rng.integers(0, P, 600)
    q = np.arange(P)[:, None]
    best = (0,)
    for C, D in (bm, bm[::-1]):
        ax = (D[1] - C[1]) * inv % P
        ay = (D[0] - C[0]) * inv % P
        v = (C[0] + q * (ys - A[0]) + ay * (xs - A[1])) % P
        for p in range(P):
            u = (C[1] + p * (ys - A[0]) + ax * (xs - A[1])) % P
            hit = (b[v, u] == r[ys, xs]).mean(1)
            k = int(hit.argmax())
            if hit[k] > best[0]:
                best = (hit[k], C, ax, ay, p, k)
    _, C, ax, ay, p, k = best
    Y, X = np.mgrid[:P, :P]
    u = (C[1] + p * (Y - A[0]) + ax * (X - A[1])) % P
    v = (C[0] + k * (Y - A[0]) + ay * (X - A[1])) % P
    page = r ^ b[v, u]
    print(f"[2] x' = {C[1]} + {ax}(x-{A[1]}) + {p}(y-{A[0]}),"
          f" y' = {C[0]} + {ay}(x-{A[1]}) + {k}(y-{A[0]}) mod {P},"
          f" agreement {(page == 0).mean():.3f}")
    return page


# ---------------------------------------------------------------- level 3
def normalise(page):
    stones = []
    for i in range(N):
        for j in range(N):
            t = page[72 + 24 * i:96 + 24 * i, 56 + 24 * j:80 + 24 * j]
            bg = np.bincount(np.r_[t[2], t[:, 2]]).argmax()
            good = []
            for m in (t, t[:, ::-1]):
                for k in range(4):
                    s = np.rot90(m, k)
                    c = [s[1, 1], s[1, 22], s[22, 22], s[22, 1]]
                    if c[3] != bg:
                        continue
                    ink = np.zeros(4, int)
                    ink[c] = [3, 2, 1, 0]
                    s = ink[s]
                    n = Counter(np.r_[s[0], s[:, 0], s[23], s[:, 23]].tolist())
                    if n[1] > n[3]:      # edge dots must be ink 1
                        good.append(s)
            assert len(good) == 1
            stones.append(good[0])
    return stones


def hamming(v):
    data = [i for i in range(1, 16) if i & (i - 1)]
    w = [0] * 16
    for i, pos in enumerate(data):
        w[pos] = v >> i & 1
    for q in (1, 2, 4, 8):
        w[q] = sum(w[i] for i in range(1, 16) if i & q) & 1
    return np.array(w[1:])


def read_stone(s):
    words = [hamming(v) for v in CODEBOOK]
    edges = (s[0], s[:, 0], s[23], s[:, 23])                    # N W S E
    seams = [{i for i, w in enumerate(words)
              if ((e & 1)[4:19] != w).sum() <= 2} for e in edges]
    n = 0
    for q in s[4:20, 4:20].ravel():
        n = n * 4 + int(q)
    h = n.to_bytes(64, "big")
    u16 = [int.from_bytes(h[i:i + 2], "big") for i in range(0, 10, 2)]
    return {"serial": u16[0], "cost": u16[1:], "text": h[10:], "seams": seams}


# ---------------------------------------------------------------- level 4
class Walls(cp_model.CpSolverSolutionCallback):
    def __init__(self, x, st):
        super().__init__()
        self.x, self.st, self.seen, self.found = x, st, 0, None

    def on_solution_callback(self):
        self.seen += 1
        wall = [next(i for i in range(100) if self.value(self.x[i, p]))
                for p in range(100)]
        raw = b"".join(self.st[i]["text"] for i in wall)
        size = int.from_bytes(raw[:2], "big")
        try:
            rec = json.loads(raw[2:2 + size])
        except ValueError:
            return
        serials = [self.st[i]["serial"] for i in wall]
        if hashlib.sha256(compact(serials)).hexdigest() == rec["wall_sha256"]:
            self.found = wall, rec
            self.stop_search()


def build_wall(st):
    m = cp_model.CpModel()
    x = {(i, p): m.new_bool_var("") for i in range(100) for p in range(100)}
    for i in range(100):
        m.add_exactly_one(x[i, p] for p in range(100))
        m.add_exactly_one(x[p, i] for p in range(100))

    def seam(outside):
        v = [m.new_bool_var("") for _ in CODEBOOK]
        m.add_exactly_one(v)
        m.add(v[0] == int(outside))      # index 0 only on the outside
        return v
    H = [[seam(r in (0, N)) for _ in range(N)] for r in range(N + 1)]
    V = [[seam(c in (0, N)) for c in range(N + 1)] for _ in range(N)]
    for i in range(100):
        for p in range(100):
            r, c = divmod(p, N)
            sides = H[r][c], V[r][c], H[r + 1][c], V[r][c + 1]
            for var, ok in zip(sides, st[i]["seams"]):
                m.add_bool_or([var[k] for k in ok] + [x[i, p].Not()])

    # The receipt is text: fully printable stones form its body.
    body = {i for i, s in enumerate(st) if all(32 <= b < 127 for b in s["text"])}
    head = next(i for i, s in enumerate(st) if s["text"][2:4] == b'{"')
    size = int.from_bytes(st[head]["text"][:2], "big")
    last = (size + 1) // 54
    m.add(x[head, 0] == 1)
    for i in body:
        m.add(sum(x[i, p] for p in range(1, last + 1)) == 1)
    print(f"[4] receipt {size} bytes, stones 0..{last}, "
          f"{len(body)} fully printable stones")

    s = cp_model.CpSolver()
    s.parameters.enumerate_all_solutions = True
    s.parameters.num_workers = 1
    cb = Walls(x, st)
    s.solve(m, cb)
    print(f"[4] wall hash matched on seam-valid layout #{cb.seen}")
    return cb.found


# ---------------------------------------------------------------- level 5
def tile(wall, rec):
    m = cp_model.CpModel()
    cover = [[] for _ in range(100)]
    D = []
    for p in range(100):
        r, c = divmod(p, N)
        for d, q, a, b in (("R", p + 1, 3, 1), ("D", p + N, 2, 0)):
            if (d == "R" and c == N - 1) or (d == "D" and r == N - 1):
                continue
            both = wall[p]["seams"][a] & wall[q]["seams"][b]
            assert len(both) == 1
            sid = both.pop()
            v = m.new_bool_var("")
            cover[p].append(v)
            cover[q].append(v)
            s1, s2 = wall[p]["serial"], wall[q]["serial"]
            D.append((v, [r, c, d, s1, s2, sid],
                      wall[p]["cost"][a] + wall[q]["cost"][b],
                      (sid * (r + 1) + 3 * (c + 1) + (7 if d == "D" else 1)) % 11,
                      ((s1 ^ s2) + sid * (c + 1) + 7 * r) % 7))
    for v in cover:
        m.add_exactly_one(v)
    m.add(sum(t[0] for t in D if t[1][2] == "D") == 24)
    k1, k2 = m.new_int_var(0, 99, ""), m.new_int_var(0, 99, "")
    m.add(sum(t[0] * t[3] for t in D) == 11 * k1 + 7)
    m.add(sum(t[0] * t[4] for t in D) == 7 * k2 + 3)
    m.minimize(sum(t[0] * t[2] for t in D))
    s = cp_model.CpSolver()
    st = s.solve(m)
    print(f"[5] tiling {s.status_name(st)} cost {int(s.objective_value)}"
          f" (receipt says {rec['minimum_cost']})")
    material = [t[1] for t in D if s.value(t[0])]
    return json.loads(zlib.decompress(unseal(rec["sealed"], material)))


# ---------------------------------------------------------------- level 6
def load_test(J):
    m = cp_model.CpModel()
    b = [m.new_bool_var("") for _ in range(50)]
    cost = []
    for i, j, p, w in J["observations"]:
        d = m.new_bool_var("")           # d = b_i ^ b_j ^ p
        m.add_bool_xor([b[i], b[j], d] + ([] if p else [True]))
        cost.append(w * d)
    k = m.new_int_var(0, 99, "")
    m.add(sum(b) == J["ones"])
    m.add(sum((i + 1) * v for i, v in enumerate(b)) == 17 * k + J["residue"])
    m.minimize(sum(cost))
    s = cp_model.CpSolver()
    st = s.solve(m)
    print(f"[6] {len(cost)} observations, {s.status_name(st)} disagreement"
          f" {int(s.objective_value)} (bound {J['upper_bound']})")
    return unseal(J["sealed"], [s.value(v) for v in b]).decode()


if __name__ == "__main__":
    red, blue = load_passes(sys.argv[1])
    stones = [read_stone(s) for s in normalise(align(red, blue))]
    sizes = Counter(len(c) for s in stones for c in s["seams"])
    print(f"[3] 100 stones; candidate seam ids per edge: {dict(sizes)}")
    wall, receipt = build_wall(stones)
    record = tile([stones[i] for i in wall], receipt)
    print("[FLAG]", load_test(record))
