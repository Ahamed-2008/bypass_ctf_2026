import json, sys, hmac, hashlib
from math import prod
import numpy as np
from fpylll import IntegerMatrix, LLL, BKZ, GSO, Enumeration

d = json.load(open(sys.argv[1]))
caps = d["captures"]
nonce, ct, tag = map(bytes.fromhex, d["transmission"])
T = 144


def rref(M, p):
    M = M.astype(np.int64) % p
    piv, r = [], 0
    for c in range(M.shape[1]):
        nz = np.nonzero(M[r:, c])[0]
        if len(nz) == 0:
            continue
        k = r + nz[0]
        M[[r, k]] = M[[k, r]]
        M[r] = M[r] * pow(int(M[r, c]), -1, p) % p
        col = M[:, c].copy(); col[r] = 0
        m = col != 0
        M[m] = (M[m] - np.outer(col[m], M[r])) % p
        piv.append(c)
        r += 1
        if r == M.shape[0]:
            break
    return M, piv


def solve(A, B, p):
    n = A.shape[1]
    R, piv = rref(np.hstack([A, B]), p)
    x = np.zeros((n, B.shape[1]), dtype=np.int64)
    for i, c in enumerate(piv):
        x[c] = R[i, n:]
    return x


Q = prod(q for q, _ in caps)
Y = [[0] * T for _ in range(56)]
for q, rows in caps:
    ts = [r[0] for r in rows]
    gi = np.array([pow(r[1], -1, q) for r in rows])
    AB = np.array([r[2] + r[3] for r in rows])
    K = (gi[:, None] * AB % q).T
    miss = sorted(set(range(T)) - set(ts))
    c = (Q // q) * pow(Q // q, -1, q)
    for i in range(44):
        for j, t in enumerate(ts):
            Y[i][t] += int(K[i, j]) * c
    for i, t in enumerate(miss):
        Y[44 + i][t] += c

gens = [[v % Q for v in r] for r in Y] + [[Q * (i == j) for j in range(T)] for i in range(T)]
A = IntegerMatrix.from_matrix(gens)
LLL.reduction(A)
L = sorted([list(A[i]) for i in range(A.nrows) if any(A[i])], key=lambda v: sum(x * x for x in v))
print("norms (bits):", [round(float(np.log2(float(sum(x * x for x in v)))) / 2, 1) for v in L[:16]])
short = L[:13]


def orth(vs, scale):
    k = len(vs)
    M = IntegerMatrix.from_matrix([[scale * v[i] for v in vs] + [int(i == j) for j in range(T)] for i in range(T)])
    LLL.reduction(M)
    return [list(M[i])[k:] for i in range(T) if all(M[i][a] == 0 for a in range(k))]


sat = orth(orth(short, 1 << 40), 1 << 24)

B = IntegerMatrix.from_matrix(sat)
BKZ.reduction(B, BKZ.Param(block_size=13))
G = GSO.Mat(B); G.update_gso()
basis = [list(B[i]) for i in range(13)]
zs = []
for _, co in Enumeration(G, nr_solutions=5000).enumerate(0, 13, 700.0, 0):
    v = [sum(int(round(co[i])) * basis[i][j] for i in range(13)) for j in range(T)]
    if any(v) and max(map(abs, v)) <= 2:
        s = next(1 if x > 0 else -1 for x in v if x)
        v = [s * x for x in v]
        if v not in zs:
            zs.append(v)
print("z columns found:", len(zs))

mats = []
for q, rows in caps:
    a = np.array([r[2] for r in rows])
    g = np.array([r[1] for r in rows])
    b = np.array([r[3] for r in rows])
    Hb = np.array([[basis[k][r[0]] for k in range(13)] for r in rows]) % q
    X = solve(np.hstack([a, g[:, None] * Hb % q]), b, q)
    mats.append(X[:38].tolist())

key = hashlib.sha256(b"CORDYCEPS/2\x00" + json.dumps([mats, sorted(zs)], separators=(",", ":")).encode()).digest()
ok = hmac.compare_digest(hmac.digest(key, b"verify\x00" + nonce + ct, "sha256"), tag)
ks = hashlib.shake_256(b"radio\x00" + key + nonce).digest(len(ct))
print("tag ok:", ok)
print(bytes(x ^ y for x, y in zip(ct, ks)).decode())
