#!/usr/bin/env python3
# The Drawer Ledger - BYPASS CTF
# Usage: python3 "The Drawer Ledger.py" [The_Drawer_Ledger.png]
import hashlib
import hmac
import itertools
import json
import sys
from collections import defaultdict

import numpy as np
from ortools.sat.python import cp_model
from PIL import Image
from pysat.card import CardEnc, EncType
from pysat.solvers import Cadical153

PERMS = np.array(list(itertools.permutations(range(4))))
QUAD = np.array([64, 16, 4, 1])  # four base-4 digits, MSB first


def compact(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def unseal(material, sealed):
    """XOR with HMAC-SHA256(SHA256(material), counter), then check the hash."""
    key = hashlib.sha256(compact(material)).digest()
    ct = bytes.fromhex(sealed["ciphertext"])
    ks = b"".join(hmac.new(key, i.to_bytes(4, "big"), "sha256").digest()
                  for i in range(len(ct) // 32 + 1))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    assert hashlib.sha256(pt).hexdigest() == sealed["sha256"], "wrong key"
    return pt


def palette_layer(path):
    """Level 1: which of the 4 identical palette slots does each pixel use?"""
    im = Image.open(path)
    a = np.array(im)
    pal = np.array(im.getpalette()).reshape(-1, 3)
    colours, group = np.unique(pal, axis=0, return_inverse=True)
    group = group.ravel()
    print("[1] palette slots:", len(pal), "| unique colours:", len(colours))
    rank = np.zeros(256, int)
    for g in range(len(colours)):
        rank[np.flatnonzero(group == g)] = range(4)
    R, G = rank[a], group[a]

    # Top band: the most common copy of each colour is background, rest is text
    band = np.zeros((624, a.shape[1]), np.uint8)
    for g in range(len(colours)):
        m = G[:624] == g
        n = np.bincount(R[:624][m], minlength=4)
        band[m] = np.where(R[:624][m] == n.argmax(), 0, 255)
    Image.fromarray(band[:488]).save("hidden_text.png")
    print("[1] instructions written to hidden_text.png")
    return R, G


def solve_grid(R, G):
    """Level 2: undo Y[i][j] = R_i(C_j(X[i][j])) and the row/column shuffle."""
    N, Q = 208, 64
    r = R[624:624 + N * 8, 320:320 + N * 8]
    g = G[624:624 + N * 8, 320:320 + N * 8]

    # Align the 64 colours: copies sharing an 8x8 cell are the same ink
    k = np.arange(N * 8) // 8
    H = np.zeros((Q, N * N, 4), int)
    np.add.at(H, (g.ravel(), (k[:, None] * N + k).ravel(), r.ravel()), 1)
    B = (H > 0).astype(int)
    W = np.einsum("acx,bcy->abxy", B, B, optimize=True)
    al = {int(H.sum((1, 2)).argmax()): PERMS[0]}
    while len(al) < Q:
        best = None
        for b in set(range(Q)) - set(al):
            M = sum(W[a, b][np.argsort(p)] for a, p in al.items())
            s = [M[p, range(4)].sum() for p in PERMS]
            o = np.argsort(s)
            gap = s[o[-1]] - s[o[-2]]
            if best is None or gap > best[0]:
                best = (gap, b, PERMS[o[-1]])
        al[best[1]] = best[2]
    V = np.zeros((N * N, 4), int)
    for a, p in al.items():
        V[:, p] += H[a]
    mixed = int(((V > 0).sum(1) > 1).sum())
    print("[2] cells with more than one ink:", mixed, "/", N * N)
    Y = V.argmax(1).reshape(N, N)

    # 16x16 anchor: known X, so backtrack over the 24 permutations
    A = np.array([[hashlib.sha256(compact([i, j])).digest()[0] % 4
                   for j in range(16)] for i in range(16)])
    ok = np.array([[PERMS[:, PERMS[:, x]] == y for y in range(4)]
                   for x in range(4)])
    sols = []

    def search(D):
        again = True
        while again:
            again = False
            for i in range(16):
                for j in range(16):
                    T = ok[A[i, j], Y[i, j]] & D[i][:, None] & D[16 + j][None]
                    u, v = T.any(1), T.any(0)
                    if not u.any():
                        return
                    if (u != D[i]).any() or (v != D[16 + j]).any():
                        D[i], D[16 + j], again = u, v, True
        n = D.sum(1)
        if (n == 1).all():
            sols.append(D.argmax(1))
            return
        row = np.where(n > 1, n, 99).argmin()
        for c in np.flatnonzero(D[row]):
            E = D.copy()
            E[row] = False
            E[row, c] = True
            search(E)

    D = np.ones((32, 24), bool)
    D[0] = False
    D[0, 0] = True  # "R0 GAUGE ID": R_0 is the identity
    search(D)
    print("[2] anchor solutions:", len(sols))
    Ri = [PERMS[c] for c in sols[0][:16]]
    Cj = [PERMS[c] for c in sols[0][16:]]

    # Rails: X = j mod 4 (rows) and X = i mod 4 (columns)
    bad = 0
    for i in range(16, N):
        e = [sum(p[Cj[j][j % 4]] != Y[i, j] for j in range(8)) for p in PERMS]
        bad += min(e)
        Ri.append(PERMS[int(np.argmin(e))])
    for j in range(16, N):
        e = [sum(Ri[i][p[i % 4]] != Y[i, j] for i in range(8)) for p in PERMS]
        bad += min(e)
        Cj.append(PERMS[int(np.argmin(e))])
    print("[2] rail mismatches:", int(bad))
    X = np.array([[np.argsort(Cj[j])[np.argsort(Ri[i])[Y[i, j]]]
                   for j in range(N)] for i in range(N)])

    # Sort rows and columns back by the index stored in the rails
    ri, ci = X[16:, 8:12] @ QUAD, X[8:12, 16:].T @ QUAD
    assert sorted(ri) == sorted(ci) == list(range(192))
    inner = X[16:, 16:][np.argsort(ri)][:, np.argsort(ci)]
    out = (inner.reshape(-1, 4) @ QUAD).astype(np.uint8).tobytes()
    assert out[:4] == b"DRWR"
    size = int.from_bytes(out[4:6], "big")
    print("[2] magic:", out[:4].decode(), "| json length:", size)
    return json.loads(out[6:6 + size]), out[6 + size:6 + size + 2304]


def solve_latin(records):
    """Level 3: three mutually orthogonal 16x16 Latin squares, via SAT."""
    cells = []
    for i in range(256):
        q = records[9 * i:9 * i + 9]
        g = int.from_bytes(q[:2], "big")
        M = [int.from_bytes(q[k:k + 2], "big") for k in (2, 4, 6)]
        S = [[v for v in range(16) if m >> v & 1] for m in M]
        T = [(A, B, C) for A, B, C in itertools.product(*S)
             if (3*A + 5*B + 7*C + A*B + B*C + C*A) % 13 == q[8]]
        cells.append((((g >> 8) & 15, (g >> 4) & 15, g & 15), M, T))
    print("[3] candidate triples:", sum(len(c[2]) for c in cells))

    sat, top = Cadical153(), 0

    def new():
        nonlocal top
        top += 1
        return top

    def exactly_one(lits):
        nonlocal top
        sat.add_clause(lits)
        e = CardEnc.atmost(lits, 1, top_id=top, encoding=EncType.seqcounter)
        top = max(top, e.nv)
        for c in e.clauses:
            sat.add_clause(c)

    def any_of(lits):
        x = new()
        sat.add_clause([-x] + lits)
        for lit in lits:
            sat.add_clause([-lit, x])
        return x

    var, once = {}, defaultdict(list)
    for i, (grp, _, T) in enumerate(cells):
        for t in T:
            var[i, t] = new()
        exactly_one([var[i, t] for t in T])
        for z in range(3):
            for v in {t[z] for t in T}:
                x = any_of([var[i, t] for t in T if t[z] == v])
                once["row", i // 16, z, v].append(x)
                once["col", i % 16, z, v].append(x)
                once["grp", grp[z], z, v].append(x)
        for z, w in ((0, 1), (0, 2), (1, 2)):
            for v in {(t[z], t[w]) for t in T}:
                once["pair", z, w, v].append(
                    any_of([var[i, t] for t in T if (t[z], t[w]) == v]))
    for lits in once.values():
        exactly_one(lits)
    assert sat.solve()
    true = {x for x in sat.get_model() if x > 0}
    sol = [next(t for t in c[2] if var[i, t] in true)
           for i, c in enumerate(cells)]
    grids = [[[sol[16 * r + c][z] for c in range(16)] for r in range(16)]
             for z in range(3)]
    return cells, sol, grids


def solve_transversal(cells, sol):
    """Level 4: cheapest 16 cells covering every row/col/group/symbol once."""
    rows, cost = [], []
    for i, ((gA, gB, gC), (mA, mB, mC), _) in enumerate(cells):
        r, c = divmod(i, 16)
        A, B, C = sol[i]
        rows.append([r, c, A, B, C, gA, gB, gC])
        # mA, mB, mC are the candidate masks, not the symbols
        cost.append(((mA*131 + mB*137 + mC*149 + gA*73 + gB*193 + gC*211)
                     ^ (r*257 + c*19 + A*37 + B*41 + C*43)) % 65521)
    m = cp_model.CpModel()
    x = [m.NewBoolVar("") for _ in range(256)]
    for z in range(8):
        for v in range(16):
            m.AddExactlyOne(x[i] for i in range(256) if rows[i][z] == v)
    m.Minimize(sum(c * b for c, b in zip(cost, x)))
    s = cp_model.CpSolver()
    assert s.Solve(m) == cp_model.OPTIMAL
    return [rows[i] for i in range(256) if s.Value(x[i])], int(s.ObjectiveValue())


def decode_register(views):
    """Level 5: majority vote, then Reed decoding of RM(4,10)."""
    tables = []
    for v in views:
        d, t = bytes.fromhex(v["data"]), [0] * 1024
        for j in range(1024):
            t[(v["a"] * j + v["b"]) % 1024] = d[j // 8] >> (7 - j % 8) & 1
        tables.append(t)
    w = [int(sum(c) >= 2) for c in zip(*tables)]
    print("[5] view vs majority:",
          [sum(a != b for a, b in zip(w, t)) for t in tables])

    coef = {}
    for deg in range(4, -1, -1):
        layer = {}
        for c in itertools.combinations(range(10), deg):
            m, votes = sum(1 << i for i in c), {}
            for x in range(1024):
                votes[x & ~m] = votes.get(x & ~m, 0) ^ w[x]
            layer[m] = int(2 * sum(votes.values()) > len(votes))
        coef.update(layer)
        for m, bit in layer.items():
            if bit:
                w = [y ^ (x & m == m) for x, y in enumerate(w)]
    print("[5] errors corrected:", sum(w))
    return [[m, coef[m]] for m in sorted(coef)]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "The_Drawer_Ledger.png"
    spec, records = solve_grid(*palette_layer(path))
    cells, sol, grids = solve_latin(records)
    assert hashlib.sha256(compact(grids)).hexdigest() == spec["grid_sha256"]
    print("[3] grid sha256 matches")
    chosen, cost = solve_transversal(cells, sol)
    print("[4] transversal cost:", cost, "| expected:", spec["minimum_cost"])
    stage = json.loads(unseal(grids + [chosen], spec["sealed"]))
    print("[4] layer decrypted, sha256 matches")
    flag = unseal(decode_register(stage["views"]), stage["sealed"])
    print("[5] flag:", flag.decode())


if __name__ == "__main__":
    main()
