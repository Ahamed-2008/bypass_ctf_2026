"""Clockwork Requiem solver.

pip install numpy ortools   (gcc is also needed)
python3 Clockwork_Requiem.py Clockwork_Requiem2.cvm
"""

import base64
import hashlib
import heapq
import io
import json
import random
import struct
import subprocess
import sys
import tempfile
import wave
import zlib
from collections import Counter, defaultdict
from fractions import Fraction as Fr
from functools import lru_cache, reduce
from itertools import combinations, permutations
import itertools

import numpy as np
from ortools.graph.python import min_cost_flow

sys.setrecursionlimit(10000)
par = lambda x: bin(x).count("1") & 1

QAP_C = r"""
#include <stdio.h>
int n,D[16][16],F[16][16],P[16][16],a[16],used[16],best=1<<30,cnt,bs[16];int mr[17];
void go(int i,int c){if(c+mr[i]>best)return;if(i==n){if(c<best){best=c;cnt=0;for(int k=0;k<n;k++)bs[k]=a[k];}cnt++;return;}
for(int s=0;s<n;s++)if(!used[s]&&P[i][s]>=0){int q=c+P[i][s];for(int j=0;j<i;j++)q+=F[i][j]*D[s][a[j]];used[s]=1;a[i]=s;go(i+1,q);used[s]=0;}}
int main(){scanf("%d",&n);int(*M[3])[16]={D,F,P};for(int k=0;k<3;k++)for(int i=0;i<n;i++)for(int j=0;j<n;j++)scanf("%d",&M[k][i][j]);
for(int i=n-1;i>=0;i--){int m=1<<30;for(int s=0;s<n;s++)if(P[i][s]>=0&&P[i][s]<m)m=P[i][s];mr[i]=mr[i+1]+m;}
go(0,0);for(int k=0;k<n;k++)printf("%d%c",bs[k],k<n-1?',':'|');printf("%d %d\n",best,cnt);}
"""


def build_qap():
    d = tempfile.mkdtemp()
    subprocess.run(["gcc", "-O3", "-w", "-x", "c", "-", "-o", d + "/qap"], input=QAP_C, text=True, check=True)
    return d + "/qap"


def files(d):
    return {f["name"]: f["json"] if "json" in f else f for f in d}


def ck(s, h):
    r = hashlib.sha256(s if isinstance(s, bytes) else s.encode()).hexdigest() == h
    return r


def gf2_solve(rows, rhs, n):
    piv = {}
    for r, b in zip(rows, rhs):
        v = r | b << n
        for p, q in piv.items():
            if v >> p & 1:
                v ^= q
        m = v & (1 << n) - 1
        if not m:
            if v:
                return (None, len(piv))
            continue
        p = m.bit_length() - 1
        for k in piv:
            if piv[k] >> p & 1:
                piv[k] ^= v
        piv[p] = v
    x = 0
    for p, v in piv.items():
        if v >> n & 1:
            x |= 1 << p
    return (x, len(piv))


def gf2_robust(rows, rhs, n, iters=20000, good=None, seed=0):
    rng = random.Random(seed)
    best = (-1, 0)
    N = len(rows)
    for _ in range(iters):
        idx = rng.sample(range(N), min(N, n + 3))
        piv = {}
        for i in idx:
            v = rows[i] | rhs[i] << n
            for p, q in piv.items():
                if v >> p & 1:
                    v ^= q
            m = v & (1 << n) - 1
            if not m:
                continue
            p = m.bit_length() - 1
            for k in piv:
                if piv[k] >> p & 1:
                    piv[k] ^= v
            piv[p] = v
        if len(piv) < n:
            continue
        x = 0
        for p, v in piv.items():
            if v >> n & 1:
                x |= 1 << p
        c = sum((bin(r & x).count("1") & 1 == b for r, b in zip(rows, rhs)))
        if c > best[0]:
            best = (c, x)
        if good and best[0] >= good:
            break
    return best


def solve(M, b, p):
    """square or overdetermined; returns x or None if singular/inconsistent"""
    n = len(M[0])
    A = [list(r) + [v] for r, v in zip(M, b)]
    r = 0
    for c in range(n):
        k = next((i for i in range(r, len(A)) if A[i][c] % p), None)
        if k is None:
            return None
        A[r], A[k] = (A[k], A[r])
        iv = pow(A[r][c], -1, p)
        A[r] = [v * iv % p for v in A[r]]
        for i in range(len(A)):
            if i != r and A[i][c]:
                f = A[i][c]
                A[i] = [(x - f * y) % p for x, y in zip(A[i], A[r])]
        r += 1
    if any((a[n] % p for a in A[n:])):
        return None
    return [A[i][n] for i in range(n)]


def rref(M, p):
    A = [[v % p for v in r] for r in M]
    r = 0
    pv = []
    for c in range(len(A[0])):
        k = next((i for i in range(r, len(A)) if A[i][c]), None)
        if k is None:
            continue
        A[r], A[k] = (A[k], A[r])
        iv = pow(A[r][c], -1, p)
        A[r] = [v * iv % p for v in A[r]]
        for i in range(len(A)):
            if i != r and A[i][c]:
                f = A[i][c]
                A[i] = [(x - f * y) % p for x, y in zip(A[i], A[r])]
        pv.append(c)
        r += 1
        if r == len(A):
            break
    return (A[:r], pv)


def null(M, p):
    A, pv = rref(M, p)
    n = len(M[0])
    out = []
    for f in range(n):
        if f in pv:
            continue
        v = [0] * n
        v[f] = 1
        for row, c in zip(A, pv):
            v[c] = -row[f] % p
        out.append(v)
    return out


def ransac(M, b, p, good, iters=100000, seed=0):
    import random

    rng = random.Random(seed)
    n = len(M[0])
    best = (-1, None)
    for _ in range(iters):
        s = rng.sample(range(len(M)), n)
        x = solve([M[i] for i in s], [b[i] for i in s], p)
        if x is None:
            continue
        c = sum((sum((u * v for u, v in zip(r, x))) % p == y % p for r, y in zip(M, b)))
        if c > best[0]:
            best = (c, x)
        if best[0] >= good:
            break
    return best


rol = lambda x, n: (x << n % 8 | x >> 8 - n % 8) & 255
OPS = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
RG = {"SWAP", "MIX", "XORMIX"}


def ap(k, s, a, b):
    if k == "XOR":
        s[a] ^= b
    elif k == "ADD":
        s[a] = s[a] + b & 255
    elif k == "ROL":
        s[a] = rol(s[a], b)
    elif k == "SWAP":
        s[a], s[b] = (s[b], s[a])
    elif k == "MIX":
        s[a] = s[a] + s[b] & 255
    elif k == "MUL":
        s[a] = s[a] * (b | 1) & 255
    elif k == "XORMIX":
        s[a] ^= s[b]


def unap(k, s, a, b):
    if k == "ADD":
        s[a] = s[a] - b & 255
    elif k == "ROL":
        s[a] = rol(s[a], 8 - b % 8)
    elif k == "MIX":
        s[a] = s[a] - s[b] & 255
    elif k == "MUL":
        s[a] = s[a] * pow(b | 1, -1, 256) & 255
    else:
        ap(k, s, a, b)


def export_perm(TR, N):
    pm = [max(range(N), key=lambda i: sum((b[i] == e[j] for b, _, e in TR))) for j in range(N)]
    assert sorted(pm) == list(range(N)), pm
    return pm


def unexp(e, pm):
    s = [0] * len(pm)
    for j, i in enumerate(pm):
        s[i] = e[j]
    return s


def fit(TR, N, extra=()):
    pm = export_perm(TR, N)
    IT = [t for _, p, _ in TR for t in p] + list(extra)
    codes = sorted({t[0] for t in IT})
    mb = {c: max((b for o, a, b in IT if o == c)) for c in codes}
    best = (-1,)
    al = []
    for q in permutations(OPS):
        m = dict(zip(codes, q))
        if any((m[c] in RG and mb[c] >= N for c in codes)):
            continue
        ok = 0
        for b, p, e in TR:
            s = list(b)
            for o, a, c in p:
                ap(m[o], s, a, c)
            ok += s == unexp(e, pm)
        al.append((ok, sorted(m.items())))
    al.sort(reverse=True)
    return (pm, dict(al[0][1]))


def rev(m, pr, s):
    s = list(s)
    for o, a, b in reversed(pr):
        unap(m[o], s, a, b)
    return bytes(s)


def load(path):
    d = open(path, "rb").read()
    p, sections = 4, {}
    while p < len(d):
        n = struct.unpack(">I", d[p + 4 : p + 8])[0]
        sections[d[p : p + 4]] = d[p + 8 : p + 8 + n]
        p += 8 + n
    return sections


def recover_dispatch(sec):
    asmb = sec[b"ASMB"]
    rows = [asmb[i : i + 6] for i in range(0, len(asmb), 6)]
    mode = lambda it: Counter(it).most_common(1)[0][0]
    ka, ko, kb = (
        mode(r[3] ^ r[1] for r in rows),
        mode(r[4] ^ r[0] for r in rows),
        mode(r[5] ^ r[2] for r in rows),
    )
    dec = lambda s: [(s[i + 1] ^ ko, s[i] ^ ka, s[i + 2] ^ kb) for i in range(0, len(s), 3)]

    t, q, traces = sec[b"TRCE"], 0, []
    while q < len(t):
        m = q + 81 + 3 * t[q]
        traces.append((t[q + 1 : q + 81], dec(t[q + 81 : m]), t[m : m + 80]))
        q = m + 80

    perm, mask = [], []
    for j in range(80):
        votes = (Counter(b[i] ^ e[j] for b, _, e in traces).most_common(1)[0] + (i,) for i in range(80))
        value, _, src = max(votes, key=lambda v: v[1])
        perm.append(src)
        mask.append(value)

    def unexport(e):
        s = [0] * 80
        for j in range(80):
            s[perm[j]] = e[j] ^ mask[j]
        return s

    # header MUL is a*(2b+1); vm helpers use a*(b|1), so MUL operands are remapped
    def step(f, name, s, a, b):
        f(name, s, a, (2 * b + 1) & 255 if name == "MUL" else b)

    def score(names):
        ok = 0
        for before, prog, e in traces:
            s = list(before)
            for o, a, b in prog:
                step(ap, names[o], s, a, b)
            ok += s == unexport(e)
        return ok

    names = max(permutations(OPS), key=score)
    print(f"[+] masks {ka:02x} {ko:02x} {kb:02x}, opcodes {names}, traces {score(names)}/{len(traces)}")
    s = unexport(sec[b"TERM"])
    for o, a, b in reversed(dec(sec[b"PROG"])):
        step(unap, names[o], s, a, b)
    s = bytes(s)
    n = s[2]
    assert s[:2] == b"CV" and zlib.crc32(s[3 : 3 + n]) == int.from_bytes(s[3 + n : 7 + n], "big")
    return s[3 : 3 + n].decode()


def interaction_ghost(data):
    J = files(data)["samples.json"]
    R = J["rows"]
    n = len(R)
    X = np.array([r["features"] for r in R], float)
    y = np.array([r["output"] for r in R], float)
    best = (-1,)
    rng = random.Random(1)
    P = 65537
    for it in range(60000):
        if best[0] >= n - 14:
            break
        idx = rng.sample(range(n), 8)
        M = (
            [
                np.column_stack([np.ones(n), X, X[:, a] * X[:, b]])
                for a, b in itertools.combinations(range(6), 2)
            ]
            if it == 0
            else M
        )
        B = np.stack([m[idx] for m in M])
        try:
            s = np.linalg.solve(B, np.repeat(y[idx][None, :, None], 15, 0))[:, :, 0]
        except Exception:
            continue
        for k in range(15):
            r = np.rint(s[k])
            if np.abs(s[k] - r).max() < 0.0001 and np.abs(r).max() <= 15:
                c = int((np.abs(M[k] @ r - y) < 0.5).sum())
                if c > best[0]:
                    best = (
                        c,
                        k,
                        r.astype(int).tolist(),
                        [R[i]["id"] for i in range(n) if abs(M[k][i] @ r - y[i]) > 0.5],
                    )
    a, b = list(itertools.combinations(range(6), 2))[best[1]]
    a1 = f"{a},{b}|{','.join(map(str, best[2]))}|{','.join(best[3])}"
    return a1


def exponent_ledger(data):
    J = files(data)["observations.json"]
    p = J["p"]
    ex = []
    for ba, o in J["calibration"]:
        x = 1
        for e in range(p):
            if x == o:
                break
            x = x * ba % p
        ex.append(e)
    a2 = "".join((chr(pow(t, pow(ex[j % 8], -1, p - 1), p)) for j, t in enumerate(J["target"])))
    return a2


def rotated_bit_bus(data):
    J = files(data)["observations.json"]
    pr = J["probes"]
    N = len(pr)
    pm = []
    mk = []
    for j in range(32):
        b = max(
            (
                max(((sum(((x >> i ^ y >> j) & 1 == c for x, y in pr)), c) for c in (0, 1))) + (i,)
                for i in range(32)
            )
        )
        pm.append(b[2])
        mk.append(b[1])
    t = J["target"]
    out = b""
    for y in t:
        x = 0
        for j in range(32):
            x |= (y >> j & 1 ^ mk[j]) << pm[j]
        out += x.to_bytes(4, "little")
    a1 = out.rstrip(b"\x00").decode("latin1")
    return a1


def binary_lattice(data):
    J = files(data)["binary-calibration.json"]
    W = 20
    tr = J["traces"]
    rows = [x | 1 << W for x, _ in tr]
    M = []
    for j in range(W):
        c, x = gf2_robust(rows, [y >> j & 1 for _, y in tr], W + 1, 3000, len(tr) * 0.93)
        M.append(x)
    key = [k for k in J if k not in ("width", "traces")][0]
    res = []
    for y in J[key]:
        x, r = gf2_solve([m & (1 << W) - 1 for m in M], [y >> j & 1 ^ M[j] >> W for j in range(W)], W)
        assert r == W
        res.append("%05x" % x)
    return ",".join(res)


def split_codeword(data):
    J = files(data)["observations.json"]
    p = J["p"]
    O = J["observations"]

    def interp(pts, xs):
        out = []
        for x in xs:
            s = 0
            for i, (a, b) in enumerate(pts):
                n = b
                d = 1
                for j, (c, _) in enumerate(pts):
                    if i != j:
                        n = n * (x - c) % p
                        d = d * (a - c) % p
                s += n * pow(d, -1, p)
            out.append(s % p)
        return out

    Q = [(x, (y - pow(x, 9, p)) % p) for x, y in O]
    rng = random.Random(0)
    while 1:
        s = rng.sample(Q, 9)
        v = interp(s, [x for x, _ in Q])
        if sum((a == b for a, (_, b) in zip(v, Q))) >= len(Q) - 5:
            break
    r = interp(s, range(p))
    roots = [x for x in range(p) if (r[x] + pow(x, 9, p)) % p == 0]
    a1 = ",".join(map(str, roots))
    assert ck(a1, J["answer_sha256"])
    return a1


def reordered_alphabet(data):
    f = files(data)
    c = f["card.json"]
    al = {}
    B = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
    for e in c["examples"]:
        q = base64.b32encode(bytes.fromhex(e["raw"])).decode().rstrip("=")
        for a, b in zip(q, e["encoded"]):
            assert al.setdefault(b, a) == a
    R = {}
    for r in f["records.json"]:
        if zlib.crc32(r["content"].encode()) == r["crc32"]:
            R[r["order"]] = r["content"]
    s = "".join((al[ch] for k in sorted(R) for ch in R[k]))
    s += "=" * (-len(s) % 8)
    b = base64.b32decode(s)
    return b[256:304].decode()


def interference_spectrum(data):
    J = files(data)["spectrum-graph.json"]
    E = J["edges"]
    K = J["costs"]
    n = len(K)
    adj = [[a + b - v for a, b in E if v in (a, b)] for v in range(n)]
    order = sorted(range(n), key=lambda v: -len(adj[v]))
    best = [10**9, None]
    col = [-1] * n

    def lb(rem):
        s = 0
        for v in rem:
            c = [K[v][k] for k in range(4) if all((col[u] != k for u in adj[v]))]
            if not c:
                return 10**9
            s += min(c)
        return s

    def go(rem, cost):
        if not rem:
            t = (cost, tuple(col))
            if best[1] is None or t < tuple(best):
                best[:] = t
            return
        if cost + lb(rem) > best[0]:
            return
        v = min(
            rem, key=lambda v: (sum((all((col[u] != k for u in adj[v])) for k in range(4))), -len(adj[v]))
        )
        r = [u for u in rem if u != v]
        for k in sorted(range(4), key=lambda k: K[v][k]):
            if all((col[u] != k for u in adj[v])):
                col[v] = k
                go(r, cost + K[v][k])
                col[v] = -1

    go(list(range(n)), 0)
    a1 = f"{best[0]}|{''.join(map(str, best[1]))}"
    return a1


def quiet_carrier_overlapping_frames(data):
    f = files(data)
    C = np.frombuffer(base64.b64decode(f["capture.i16"]["base64"]), "<i2").astype(float)
    P = np.frombuffer(base64.b64decode(f["pilot.i16"]["base64"]), "<i2")
    R = f["receiver.json"]
    runs = []
    c = 1
    for a, b in zip(P, P[1:]):
        if a == b:
            c += 1
        else:
            runs.append(c)
            c = 1
    runs.append(c)
    base = min(runs)
    ex = [i + 1 for i, x in enumerate(runs) if x > base]
    per = ex[0]
    sync = [int(x) for x in R["sync"]]
    pb = R["payload_bytes"]
    nb = 16 + pb * 2 * 7
    nc = nb * 31
    ln = np.array([base + ((i + 1) % per == 0) for i in range(nc)])
    st = np.concatenate([[0], np.cumsum(ln)])
    CS = np.concatenate([[0], np.cumsum(C)])
    cand = []
    for ci, code in enumerate(R["chip_candidates"]):
        code = np.array(code)
        for s in range(*R["start_interval"]):
            k = 16 * 31
            if s + st[-1] > len(C):
                continue
            ch = (CS[s + st[1 : k + 1]] - CS[s + st[:k]]).reshape(16, 31) @ code
            v = ch @ np.where(np.array(sync) == 1, 1, -1)
            cand.append((abs(v), ci, s, np.sign(v)))
    cand.sort(reverse=True)
    for _, ci, s, sg in cand[:8]:
        code = np.array(R["chip_candidates"][ci])
        b = ((CS[s + st[1:]] - CS[s + st[:-1]]).reshape(nb, 31) @ code * sg > 0).astype(int)
        q = b[16:].reshape(7, -1).T
        nib = []
        for w in q:
            w = [0] + list(w)
            sy = 0
            for i in range(1, 8):
                if w[i]:
                    sy ^= i
            if sy:
                w[sy] ^= 1
            nib.append(w[3] * 8 + w[5] * 4 + w[6] * 2 + w[7])
        by = bytes((nib[i] * 16 + nib[i + 1] for i in range(0, len(nib), 2)))
        ok = zlib.crc32(by[:32]) == int.from_bytes(by[32:], "big")
        if ok:
            a2 = by[:32].decode()
    return a2


def numbered_shares(data):
    J = files(data)["observations.json"]
    p = J["p"]
    pts = []
    T = {((x * x + 17 * x + 9) % p, (x**3 + 3 * x) % p): x for x in range(1, 101)}
    pts = [(T[a, b], y) for a, b, y in J["shares"]]
    c, x = ransac([[pow(a, k, p) for k in range(12)] for a, _ in pts], [y for _, y in pts], p, len(pts) - 9)
    a1 = ",".join(map(str, x))
    assert ck(a1, J["answer_sha256"])
    return a1


def circular_multiplication(data):
    J = files(data)["observations.json"]
    p = 257
    n = 17
    circ = lambda a: [[a[(i - j) % n] for j in range(n)] for i in range(n)]
    K = Counter()
    for a, b in J["probes"]:
        k = solve(circ(a), b, p)
        if k:
            K[tuple(k)] += 1
    k = K.most_common(1)[0][0]
    o = [v for t in J["target"] for v in solve(circ(k), t, p)]
    a2 = bytes(o).rstrip(b"\x00").decode()
    assert ck(a2, J["answer_sha256"])
    return a2


def rational_refraction(data):
    J = files(data)["fractional.json"]
    p = J["prime"]
    a = J["numerator_degree"]
    b = J["denominator_degree"]
    R = J["rows"]
    M = [[pow(x, k, p) for k in range(a + 1)] + [-y * pow(x, k, p) % p for k in range(b)] for x, y in R]
    c, s = ransac(M, [y * pow(x, b, p) % p for x, y in R], p, len(R) - J["faults"])
    bad = sorted(
        (x for (x, y), m in zip(R, M) if (sum((u * v for u, v in zip(m, s))) - y * pow(x, b, p)) % p)
    )
    a1 = "|".join((",".join(map(str, t)) for t in (s[: a + 1], s[a + 1 :] + [1], bad)))
    return a1


def affine_transport(data):
    f = files(data)
    c = f["card.json"]
    d = base64.b64decode(f["capture.bin"]["base64"])
    r = max(
        (
            (sum((m * x + k & 255 == y for x, y in c["calibration"])), m, k)
            for m in range(1, 256, 2)
            for k in range(256)
        )
    )
    _, m, k = r
    iv = pow(m, -1, 256)
    pv = c["initial_feedback"]
    o = bytearray()
    for e in d:
        o.append((e - k) * iv & 255 ^ pv)
        pv = e
    return o[256:304].decode()


def composite_register(data):
    J = files(data)["observations.json"]
    p = 257
    Q = J["probes"]
    n = len(Q[0][0])
    M = []
    for j in range(n):
        c, x = ransac([a + [1] for a, _ in Q], [b[j] for _, b in Q], p, len(Q) - 3, 2000)
        M.append(x)
    o = []
    for t in J["target"]:
        o += solve([m[:n] for m in M], [(v - m[n]) % p for v, m in zip(t, M)], p)
    a1 = bytes(o).rstrip(b"\x00").decode()
    assert ck(a1, J["answer_sha256"])
    return a1


def triangular_function(data):
    J = files(data)["observations.json"]
    Q = J["probes"]
    W = 24
    mod = []
    for i in range(W):
        f = None
        for j, k in [(a, b) for b in range(i) for a in range(b)] if i >= 2 else [(None, None)]:
            rows = [x & (1 << i) - 1 | 1 << i for x, _ in Q]
            rhs = [(y >> i ^ x >> i) & 1 ^ (x >> j & x >> k & 1 if j is not None else 0) for x, y in Q]
            s, r = gf2_solve(rows, rhs, i + 1)
            if s is not None:
                f = (s, j, k, r)
                break
        assert f, i
        mod.append(f)
    o = b""
    for y in J["target"]:
        x = 0
        for i, (s, j, k, _) in enumerate(mod):
            b = y >> i & 1 ^ par(s & (x | 1 << i)) ^ (x >> j & x >> k & 1 if j is not None else 0)
            x |= b << i
        o += x.to_bytes(3, "little")
    a2 = o.rstrip(b"\x00").decode()
    assert ck(a2, J["answer_sha256"])
    return a2


def resonance_kernel(data):
    f = files(data)
    J = f["impulse-calibration.json"]
    P = 1000003
    n = J["kernel_length"]
    T = J["trials"]
    c, x = ransac([t[0][1:] + [1] for t in T], [(t[1] - t[0][0]) % P for t in T], P, len(T) - J["faults"])
    x = [v - P if v > P // 2 else v for v in x]
    K = [1] + x[:-1]
    B = x[-1]
    R = f["shuffled-ring.json"]
    S = R["samples"]
    a1 = None
    for r in range(len(S)):
        h = list(R["history_oldest_first"])
        o = []
        for y in S[r:] + S[:r]:
            v = y - B - sum((K[i] * h[-i] for i in range(1, n)))
            if not 0 <= v < 128:
                break
            h.append(v)
            o.append(v)
        else:
            if zlib.crc32(bytes(o)) == R["message_crc32"]:
                a1 = bytes(o).decode() + "|" + ",".join(map(str, x and K + [B]))
    return a1


def packed_oracle(data):
    f = files(data)
    F = f["assembler-fixtures.json"]["fixtures"]
    src = []
    mk = []
    for j in range(3):
        b = (
            max(
                (
                    Counter((q["logical"][i] ^ bytes.fromhex(q["packed"])[j] for q in F)).most_common(1)[0][
                        ::-1
                    ]
                    + (i,)
                    for i in range(3)
                )
            )
            if 0
            else max(
                (
                    (
                        Counter((q["logical"][i] ^ bytes.fromhex(q["packed"])[j] for q in F)).most_common(1)[
                            0
                        ][1],
                        i,
                        Counter((q["logical"][i] ^ bytes.fromhex(q["packed"])[j] for q in F)).most_common(1)[
                            0
                        ][0],
                    )
                    for i in range(3)
                )
            )
        )
        src.append(b[1])
        mk.append(b[2])

    def dec(s):
        o = []
        for i in range(0, len(s), 3):
            l = [0] * 3
            for j in range(3):
                l[src[j]] = s[i + j] ^ mk[j]
            o.append(l)
        return o

    J = f["compound-traces.json"]
    N = J["registers"]
    TR = [
        (
            bytes.fromhex(t["before"]),
            dec(bytes.fromhex(t["packed_stream"])),
            bytes.fromhex(t["exported_after"]),
        )
        for t in J["traces"]
    ]
    perm = [max(range(N), key=lambda i: sum((b[i] == e[j] for b, _, e in TR))) for j in range(N)]
    assert sorted(perm) == list(range(N))
    rol = lambda x, n: (x << n % 8 | x >> 8 - n % 8) & 255
    OPS = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]

    def ap(k, s, a, b):
        if k == "XOR":
            s[a] ^= b
        elif k == "ADD":
            s[a] = s[a] + b & 255
        elif k == "ROL":
            s[a] = rol(s[a], b)
        elif k == "SWAP":
            s[a], s[b] = (s[b], s[a])
        elif k == "MIX":
            s[a] = s[a] + s[b] & 255
        elif k == "MUL":
            s[a] = s[a] * (b | 1) & 255
        elif k == "XORMIX":
            s[a] ^= s[b]

    def unap(k, s, a, b):
        if k == "ADD":
            s[a] = s[a] - b & 255
        elif k == "ROL":
            s[a] = rol(s[a], 8 - b % 8)
        elif k == "MIX":
            s[a] = s[a] - s[b] & 255
        elif k == "MUL":
            s[a] = s[a] * pow(b | 1, -1, 256) & 255
        else:
            ap(k, s, a, b)

    codes = sorted({o for _, p, _ in TR for o, _, _ in p})

    def inv(e):
        s = [0] * N
        for j in range(N):
            s[perm[j]] = e[j]
        return s

    best = (-1,)
    RG = {"SWAP", "MIX", "XORMIX"}
    mb = {c: max((b for _, p, _ in TR for o, a, b in p if o == c)) for c in codes}
    for pm in permutations(OPS):
        m = dict(zip(codes, pm))
        if any((m[c] in RG and mb[c] >= N for c in codes)):
            continue
        ok = 0
        for b, p, e in TR:
            s = list(b)
            for o, a, c in p:
                ap(m[o], s, a, c)
            ok += s == inv(e)
        if ok > best[0]:
            best = (ok, m)
    m = best[1]
    s = inv(bytes.fromhex(f["terminal.json"]["exported"]))
    for o, a, b in reversed(dec(base64.b64decode(f["program.bin"]["base64"]))):
        unap(m[o], s, a, b)
    a2 = "|".join(
        [
            bytes(s).hex(),
            ",".join(map(str, src)),
            ",".join(map(str, mk)),
            ",".join(map(str, perm)),
            ",".join((f"{c}:{m[c]}" for c in codes)),
        ]
    )
    return a2


def sheared_codebook(data):
    f = files(data)
    J = f["codebook-calibration.json"]
    C = f["capture.json"]

    def enc(n):
        b = [n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1]
        w = [0] * 8
        w[3], w[5], w[6], w[7] = b
        w[1] = w[3] ^ w[5] ^ w[7]
        w[2] = w[3] ^ w[6] ^ w[7]
        w[4] = w[5] ^ w[6] ^ w[7]
        return w[1:]

    Q = [(enc(a), b) for a, b in J["training"]]
    pm = []
    pl = []
    for j in range(7):
        b = max(((sum((a[i] ^ z == o[j] for a, o in Q)), i, z) for i in range(7) for z in (0, 1)))
        pm.append(b[1])
        pl.append(b[2])
    tg = {t["tag"]: t["actual_plane"] for t in J["plane_tags"]}
    W = C["word_count"]
    pls = {}
    for k, t in enumerate(C["planes"]):
        pls[tg[t]] = C["bits"][k * W : (k + 1) * W]
    nib = []
    for w in range(W):
        c = [0] * 8
        for j in range(7):
            c[pm[j] + 1] = int(pls[j][w]) ^ pl[j]
        s = 0
        for i in range(1, 8):
            if c[i]:
                s ^= i
        if s:
            c[s] ^= 1
        nib.append(c[3] * 8 + c[5] * 4 + c[6] * 2 + c[7])
    by = bytes((nib[i] * 16 + nib[i + 1] for i in range(0, W, 2)))
    a1 = by[:-4].decode() + "|" + ",".join(map(str, pm)) + "|" + "".join(map(str, pl))
    return a1


def locked_circuit_clockwork_labyrinth(data):
    L = files(data)["labyrinth.json"]
    G = L["rows"]
    H = len(G)
    Wd = len(G[0])
    MV = {"D": (1, 0), "L": (0, -1), "R": (0, 1), "U": (-1, 0)}
    st = [(r, c) for r in range(H) for c in range(Wd) if G[r][c] == "S"][0]

    def step(s, m):
        r, c, K, B, t = s
        if m == "W":
            return ((r, c, K, B, (t + 1) % 5), 1)
        r += MV[m][0]
        c += MV[m][1]
        if not (0 <= r < H and 0 <= c < Wd):
            return None
        ch = G[r][c]
        if ch == "#":
            return None
        co = 3 if ch == "~" else 1
        t2 = (t + co) % 5
        if ch in "abc":
            i = "abc".index(ch)
            if K[i] == 0:
                K = K[:i] + (1,) + K[i + 1 :]
        elif ch in "ABC":
            i = "ABC".index(ch)
            if K[i] == 0:
                return None
            K = K[:i] + (2,) + K[i + 1 :]
        elif ch in "1234":
            B ^= 1 << "1234".index(ch)
        elif ch == "!" and B != 15:
            return None
        elif ch == "%" and B & 5 != 5:
            return None
        elif ch == "?" and t2 not in (0, 1):
            return None
        elif ch == "X" and (not (K == (2, 2, 2) and B == 15)):
            return None
        return ((r, c, K, B, t2), co)

    s0 = (*st, (0, 0, 0), 0, 0)
    D = {s0: 0}
    h = [(0, s0)]
    rev = {}
    goals = []
    while h:
        d, s = heapq.heappop(h)
        if d > D[s]:
            continue
        if G[s[0]][s[1]] == "X":
            goals.append((d, s))
            continue
        for m in "DLRUW":
            q = step(s, m)
            if q and d + q[1] <= L["time_limit"]:
                rev.setdefault(q[0], []).append((s, q[1]))
                if d + q[1] < D.get(q[0], 1000000000.0):
                    D[q[0]] = d + q[1]
                    heapq.heappush(h, (d + q[1], q[0]))
    T = goals[0][0]
    E = {}
    h = [(0, s) for d, s in goals]
    for x in h:
        E[x[1]] = 0
    heapq.heapify(h)
    while h:
        d, s = heapq.heappop(h)
        if d > E[s]:
            continue
        for q, c in rev.get(s, []):
            if d + c < E.get(q, 1000000000.0):
                E[q] = d + c
                heapq.heappush(h, (d + c, q))
    s = s0
    t = 0
    o = ""
    while G[s[0]][s[1]] != "X":
        for m in "DLRUW":
            q = step(s, m)
            if q and t + q[1] + E.get(q[0], 1000000000.0) == T:
                o += m
                t += q[1]
                s = q[0]
                break
        else:
            raise 1
    return f"{T}|{o}"


def textile_codec(data):
    f = files(data)
    card = f["archive-card.json"]
    cal = f["codec-calibration.json"]
    T = [0] * 95
    for w in cal["witnesses"]:
        T[w["index"]] = Counter(w["observations"]).most_common(1)[0][0]
    assert sorted(T) == list(range(32, 127))

    def ibwt(L):
        n = len(L)
        o = sorted(range(n), key=lambda i: (L[i], i))
        out = []
        for r in range(n):
            x = r
            s = bytearray()
            for _ in range(n):
                x = o[x]
                s.append(L[x])
            out.append(bytes(s))
        return out

    P = {}
    for nm in f:
        if not nm.startswith("weaves"):
            continue
        d = base64.b64decode(f[nm]["base64"])
        crc = int.from_bytes(d[:4], "big")
        sz = int.from_bytes(d[4:6], "big")
        par_ = d[6]
        b = d[7:]
        if len(b) % 2:
            continue
        idx = []
        for c, i in zip(b[::2], b[1::2]):
            if c == 0 or i >= 95:
                break
            idx += [i] * c
        else:
            if len(idx) != sz:
                continue
            t = list(T)
            L = []
            for i in idx:
                v = t.pop(i)
                t.insert(0, v)
                L.append(v)
            for s in ibwt(bytes(L)):
                if zlib.crc32(s) == crc:
                    P.setdefault(int(s[:2]), set()).add((par_, crc, s))
    sols = [[]]
    for k in range(card["parts"]):
        sols = [c + [x] for c in sols for x in P[k] if k == 0 or x[0] == c[-1][1] & 255]
    for c in sols:
        m = b"".join((x[2][3:] for x in c))
        m2 = b"".join((x[2] for x in c))
        a1 = m.decode()
    return a1


def projective_alphabet(data):
    J = files(data)["observations.json"]
    p = 257
    Q = J["probes"]
    rng = random.Random(1)
    best = (0,)

    def ev(M, x):
        a, b, c, d = M
        if x == p:
            n, e = (a, c)
        else:
            n, e = (a * x + b, c * x + d)
        return p if e % p == 0 else n * pow(e, -1, p) % p

    while best[0] < len(Q) - 9:
        R = []
        for x, y in rng.sample(Q, 3):
            X = (1, 0) if x == p else (x, 1)
            Y = (1, 0) if y == p else (y, 1)
            R.append([X[0] * Y[1], X[1] * Y[1], -X[0] * Y[0], -X[1] * Y[0]])
        N = null(R, p)
        if len(N) != 1:
            continue
        M = N[0]
        if (M[0] * M[3] - M[1] * M[2]) % p == 0:
            continue
        c = sum((ev(M, x) == y for x, y in Q))
        if c > best[0]:
            best = (c, M)
    a, b, c, d = best[1]
    a2 = bytes((ev((d, -b, -c, a), y) for y in J["target"])).rstrip(b"\x00").decode()
    assert ck(a2, J["answer_sha256"])
    return a2


def serpentine_film(data):
    J = files(data)["observations.json"]
    w = J["width"]
    px = {}
    for y, r, m in J["rows"]:
        r = [v ^ (m ^ 17) for v in r]
        px[y] = r[::-1] if y & 1 else r
    a1 = "".join((J["alphabet"][px[i // w][i % w]] for i in J["indices"]))
    assert ck(a1, J["answer_sha256"])
    return a1


def black_pendulum_phantom_clock(data):
    J = files(data)["sensor.json"]
    I = J["impulses"]
    n = len(I)
    R = J["readings"]
    res = []
    D = J["divisors"]
    for d in range(D[0], D[1] + 1):
        for fv in range(J["final_velocity_bounds"][0], J["final_velocity_bounds"][1] + 1):
            x = J["final_position"]
            v = fv
            X = [0] * (n + 1)
            X[n] = x
            for t in range(n - 1, -1, -1):
                x -= v
                v = v - I[t] + x // d
                X[t] = x
                if abs(x) > 10**6:
                    break
            else:
                if not (-150 <= x <= 150 and -50 <= v <= 50):
                    continue
                for k in range(-3, 4):
                    for off in (0, 1):
                        for G in J["gain_options"]:
                            c = Counter(
                                (
                                    r["sensor"] - G * X[r["tick"] + k + off]
                                    for r in R
                                    if 0 <= r["tick"] + k + off <= n
                                )
                            ).most_common(1)[0]
                            if c[1] >= len(R) - 8:
                                res.append(
                                    (
                                        c[1],
                                        off,
                                        x,
                                        v,
                                        d,
                                        fv,
                                        k,
                                        G,
                                        c[0],
                                        sorted(
                                            (
                                                r["tick"]
                                                for r in R
                                                if not 0 <= r["tick"] + k + off <= n
                                                or r["sensor"] - G * X[r["tick"] + k + off] != c[0]
                                            )
                                        ),
                                    )
                                )
    res.sort(reverse=True)
    for r in res:
        return ",".join(map(str, r[2:9])) + "|" + ",".join(map(str, r[9]))


def residue_chronicle(data):
    f = files(data)
    C = f["captures.json"]
    cal = f["channel-calibration.json"]
    ch = []
    cap = {r["channel"]: r["captured"] for r in C["records"]}
    for c in cal["channels"]:
        p = c["modulus"]
        V = c["test_vectors"]
        b = (0,)
        for i in range(len(V)):
            for j in range(i):
                d = (V[i][0] - V[j][0]) % p
                if d:
                    a = (V[i][1] - V[j][1]) * pow(d, -1, p) % p
                    k = (V[i][1] - a * V[i][0]) % p
                    b = max(b, (sum(((a * x + k) % p == y for x, y in V)), a, k))
        assert b[0] >= len(V) - 2
        ch.append((c["channel"], p, (cap[c["channel"]] - b[2]) * pow(b[1], -1, p) % p))
    rng = random.Random(0)
    while 1:
        s = rng.sample(ch, 16)
        x = 0
        m = 1
        for _, p, r in s:
            x += m * ((r - x) * pow(m, -1, p) % p)
            m *= p
        if x >> C["bit_limit"] == 0:
            bad = [n for n, p, r in ch if x % p != r]
            if len(bad) <= 5:
                break
    a1 = f"{x}|{','.join(sorted(bad))}"
    return a1


def factory_interlock(data):
    J = files(data)["job-shop.json"]
    jobs = J["jobs"]
    n = len(jobs)
    sys.setrecursionlimit(10000)

    @lru_cache(None)
    def go(pr, jr, mr):
        b = None
        for j in range(n):
            if pr[j] < 3:
                m, d = jobs[j][pr[j]]
                t = max(jr[j], mr[m]) + d
                q = go(
                    pr[:j] + (pr[j] + 1,) + pr[j + 1 :],
                    jr[:j] + (t if pr[j] < 2 else 0,) + jr[j + 1 :],
                    mr[:m] + (t,) + mr[m + 1 :],
                )
                q = (max(q[0], t), (j,) + q[1])
                if b is None or q < b:
                    b = q
        return b or (0, ())

    @lru_cache(None)
    def mk(pr, jr, mr):
        b = None
        for j in range(n):
            if pr[j] < 3:
                m, d = jobs[j][pr[j]]
                t = max(jr[j], mr[m]) + d
                q = max(
                    t,
                    mk(
                        pr[:j] + (pr[j] + 1,) + pr[j + 1 :],
                        jr[:j] + (t if pr[j] < 2 else 0,) + jr[j + 1 :],
                        mr[:m] + (t,) + mr[m + 1 :],
                    ),
                )
                if b is None or q < b:
                    b = q
        return b or 0

    z = (0,) * n
    T = mk(z, z, (0,) * J["machines"])
    pr, jr, mr = (z, z, (0,) * J["machines"])
    o = []
    for _ in range(3 * n):
        for j in range(n):
            if pr[j] < 3:
                m, d = jobs[j][pr[j]]
                t = max(jr[j], mr[m]) + d
                s = (
                    pr[:j] + (pr[j] + 1,) + pr[j + 1 :],
                    jr[:j] + (t if pr[j] < 2 else 0,) + jr[j + 1 :],
                    mr[:m] + (t,) + mr[m + 1 :],
                )
                if t <= T and mk(*s) <= T:
                    o.append(j)
                    pr, jr, mr = s
                    break
    return f"{T}|{','.join(map(str, o))}"


def feedback_alphabet(data):
    J = files(data)["observations.json"]
    p = 251
    best = (0,)
    for a in range(p):
        for T in range(5, 11):
            C = [Counter() for _ in range(T)]
            for m, c in J["probes"]:
                for i in range(1, len(m)):
                    C[i % T][(c[i] - m[i] - a * c[i - 1]) % p] += 1
            s = sum((x.most_common(1)[0][1] for x in C))
            if s > best[0]:
                best = (s, a, T, [x.most_common(1)[0][0] for x in C])
    _, a, T, k = best
    z = Counter(((c[0] - m[0]) % p for m, c in J["probes"])).most_common(2)
    t = J["target"]
    o = [(t[0] - z[0][0]) % p] + [(t[i] - k[i % T] - a * t[i - 1]) % p for i in range(1, len(t))]
    a1 = bytes(o).rstrip(b"\x00").decode("latin1")
    assert ck(a1, J["answer_sha256"])
    return a1


def single_pass_itinerary(data):
    J = files(data)["itinerary.json"]
    K = J["costs"]
    n = len(K)
    need = [0] * n
    for a, b in J["precedence"]:
        need[b] |= 1 << a
    F = (1 << n) - 1

    @lru_cache(None)
    def go(v, S):
        if S == F:
            return 0 if v == n - 1 else 10**9
        if v == n - 1:
            return 10**9
        return min(
            [
                K[v][u] + go(u, S | 1 << u)
                for u in range(n)
                if not S >> u & 1 and K[v][u] is not None and (need[u] & ~S == 0)
            ]
            or [10**9]
        )

    v, S = (0, 1)
    T = go(0, 1)
    P = [0]
    c = 0
    while v != n - 1:
        for u in range(n):
            if (
                not S >> u & 1
                and K[v][u] is not None
                and (need[u] & ~S == 0)
                and (c + K[v][u] + go(u, S | 1 << u) == T)
            ):
                c += K[v][u]
                v = u
                S |= 1 << u
                P.append(u)
                break
    return f"{T}|{','.join(map(str, P))}"


def clockwork_oracle_scrambled_register_bus(data):
    f = files(data)
    J = f["calibration.json"]
    P = f["program.json"]
    TR = [
        (bytes.fromhex(t["before"]), t["instructions"], bytes.fromhex(t["exported_after"]))
        for t in J["compound_traces"]
    ]
    pm, m = fit(TR, J["registers"], P["instructions"])
    s = rev(m, P["instructions"], unexp(bytes.fromhex(P["exported_terminal"]), pm))
    a1 = s.hex() + "|" + ",".join(map(str, pm)) + "|" + ",".join((f"{k}:{v}" for k, v in sorted(m.items())))
    return a1


def mixed_radix(data):
    J = files(data)["observations.json"]
    B = J["bases"]
    n = len(B)

    def dg(x):
        o = []
        for b in B:
            o.append(x % b)
            x //= b
        return o

    Q = [(dg(x), d) for x, d in J["probes"]]
    q = [max(range(n), key=lambda i: sum((a[i] == d[j] for a, d in Q))) for j in range(n)]
    d = unexp(J["target"], q)
    x = 0
    w = 1
    for v, b in zip(d, B):
        x += v * w
        w *= b
    a2 = str(x)
    assert ck(a2, J["answer_sha256"])
    return a2


def erased_stripes(data):
    f = files(data)
    c = f["card.json"]
    S = {}
    for n in f:
        if n.startswith("shards"):
            d = base64.b64decode(f[n]["base64"])
            if zlib.crc32(d[:-4]) == int.from_bytes(d[-4:], "big"):
                S[int.from_bytes(d[:2], "big"), d[2]] = d[3:-4]
    o = b""
    for s in range(c["stripes"]):
        ms = [l for l in range(7) if (s, l) not in S]
        for l in ms:
            S[s, l] = bytes(
                reduce(lambda a, b: [x ^ y for x, y in zip(a, b)], [S[s, k] for k in range(7) if k != l])
            )
        o += b"".join((S[s, l] for l in range(6)))
    o = o[: c["size"]]
    return o[256:304].decode()


def weighted_syntax(data):
    J = files(data)["parse.json"]
    t = J["terminals"]
    n = len(t)
    B = {}
    for L in range(1, n + 1):
        for i in range(n - L + 1):
            if L == 1:
                B[i, i + 1] = {s: (J["leaf_costs"][s][t[i]], f"{s}({t[i]})") for s in J["symbols"]}
                continue
            r = {}
            for k in range(i + 1, i + L):
                for p, a, b, w in J["rules"]:
                    if a in B[i, k] and b in B[k, i + L]:
                        x, y = (B[i, k][a], B[k, i + L][b])
                        q = (w + x[0] + y[0], f"{p}({x[1]},{y[1]})")
                        if p not in r or q < r[p]:
                            r[p] = q
            B[i, i + L] = r
    q = B[0, n][J["root"]]
    return f"{q[0]}|{q[1]}"


def lane_permutation(data):
    f = files(data)
    c = f["card.json"]
    Q = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in c["calibration"]]
    w = c["width"]
    ln = []
    W = [None] * w
    for j in range(w):
        n, i, m = max(
            (
                (lambda t: (t[1], i, t[0]))(Counter((a[i] ^ b[j] for a, b in Q)).most_common(1)[0])
                for i in range(w)
            )
        )
        W[i] = bytes((x ^ m for x in base64.b64decode(f[f"lanes/{j}.bin"]["base64"])))
    o = bytes((W[i % w][i // w] for i in range(w * len(W[0]))))[: c["size"]]
    return o[256:304].decode()


def archive_of_echoes_broken_directory(data):
    f = files(data)
    c = f["directory-card.json"]
    B = defaultdict(set)
    for n in f:
        if not n.startswith("frag"):
            continue
        d = base64.b64decode(f[n]["base64"])
        for rv in "AB":
            if rv == "A":
                pt, od, L, crc = struct.unpack("<BBHI", d[:8])
            else:
                crc, od, pt, L = struct.unpack(">IBBH", d[:8])
            if L != len(d) - 8 or L % 2:
                continue
            k = (pt ^ od * 29) & 255
            q = bytes((x ^ k for x in d[8:]))
            o2 = bytearray()
            for a, b in zip(q[::2], q[1::2]):
                if rv == "B":
                    a, b = (b, a)
                if a == 0:
                    break
                o2 += bytes([b]) * a
            else:
                p = 0
                r = bytearray()
                for x in o2:
                    p ^= x
                    r.append(p)
                if zlib.crc32(r) == crc:
                    B[od].add((pt, crc, bytes(r)))
    N = c["blocks"]
    sols = 0
    ans = None
    fw = [{0}]
    layers = []
    tags = {0}
    for i in range(N):
        l = [b for b in B[i % 8] if b[0] in tags]
        layers.append(l)
        tags = {b[1] & 255 for b in l}
    need = None
    for i in range(N - 1, -1, -1):
        layers[i] = [
            b for b in layers[i] if (b[1] == c["terminal_crc32"] if need is None else b[1] & 255 in need)
        ]
        need = {b[0] for b in layers[i]}
    sys.setrecursionlimit(5000)

    def dfs(i, tag, h, acc):
        nonlocal ans, sols
        if ans is not None:
            return
        if i == N:
            sols += 1
            if h.hexdigest() == c["archive_sha256"]:
                ans = b"".join(acc)
            return
        for b in layers[i]:
            if b[0] == tag:
                h2 = h.copy()
                h2.update(b[2])
                dfs(i + 1, b[1] & 255, h2, acc + [b[2]])

    dfs(0, 0, hashlib.sha256(), [])
    return ans.decode()


def serial_operators(data):
    J = files(data)["observations.json"]
    p = J["p"]
    D = defaultdict(list)
    M = {}
    for l, x, y in J["probes"]:
        D[l].append((x, y))
    for l, v in D.items():
        c = Counter()
        for i in range(len(v)):
            for j in range(i):
                a = (v[i][1] - v[j][1]) * pow(v[i][0] - v[j][0], -1, p) % p
                c[a, (v[i][1] - a * v[i][0]) % p] += 1
        M[l] = c.most_common(1)[0][0]
    x = J["terminal"]
    for l in reversed(J["program"]):
        a, b = M[l]
        x = (x - b) * pow(a, -1, p) % p
    a1 = str(x)
    assert ck(a1, J["answer_sha256"])
    return a1


def adjacent_powers(data):
    J = files(data)["observations.json"]
    inv = {c: b for a, b, c in J["probes"]}
    a2 = ",".join((str(inv[t]) for t in J["target"]))
    assert ck(a2, J["answer_sha256"])
    return a2


def broken_telegraph_lost_codebook(data):
    J = files(data)["telegraph.json"]
    PL = J["partial_lengths"]
    miss = sorted((k for k in PL if PL[k] is None))
    tb = [int(x) for x in J["transmitted_bits"]]
    n = len(tb)
    L = J["lanes"]
    pos = []
    for l in range(L):
        pos += list(range(l, n, L))
    W = [[(s, k) for k in J["burst_lengths"] for s in range(a, b - k + 1)] for a, b in J["burst_windows"]]
    res = []
    for pm in sorted(set(permutations(J["erased_length_multiset"]))):
        q = dict(PL)
        q.update(zip(miss, pm))
        code = {}
        v = 0
        pl = None
        for ln, ch in sorted(((l, c) for c, l in q.items())):
            if pl is not None:
                v <<= ln - pl
            code[ln, v] = ch
            v += 1
            pl = ln
        if sum((2.0 ** (-l) for l in q.values())) > 1.0001:
            continue
        for a in W[0]:
            for b in W[1]:
                t = tb[:]
                for s, k in (a, b):
                    for i in range(s, s + k):
                        t[i] ^= 1
                o = [0] * n
                for i, x in enumerate(t):
                    o[pos[i]] = x
                r = ""
                v = 0
                ln = 0
                for x in o:
                    v = v << 1 | x
                    ln += 1
                    if (ln, v) in code:
                        r += code[ln, v]
                        v = ln = 0
                    elif ln > 16:
                        break
                if ln == 0 and len(r) == J["plaintext_length"] and (zlib.crc32(r.encode()) == J["crc32"]):
                    res.append((r, a, b, pm))
    r, a, b, pm = res[0]
    a1 = f"{r}|{a[0]}:{a[1]},{b[0]}:{b[1]}|" + ",".join((f"{c}:{l}" for c, l in zip(miss, pm)))
    return a1


def nonlinear_parity(data):
    J = files(data)["logic-samples.json"]
    E = J["examples"]
    mon = [0] + [1 << i for i in range(8)] + [1 << i | 1 << j for i, j in combinations(range(8), 2)]
    ex = lambda x: sum(((x & m == m) << i for i, m in enumerate(mon)))
    F = []
    for j in range(8):
        c, x = gf2_robust([ex(a) for a, _ in E], [b >> j & 1 for _, b in E], 37, 6000, int(len(E) * 0.97))
        F.append(x)
    S = [sum((par(ex(x) & F[j]) << j for j in range(8))) for x in range(256)]
    m = bytes((S.index(c) for c in J["ciphertext"]))
    return m.decode() + "|" + bytes(S).hex()


def polyform_foundry(data):
    J = files(data)["foundry.json"]
    w, h = (J["width"], J["height"])
    holes = {tuple(x) for x in J["holes"]}
    full = {(x, y) for x in range(w) for y in range(h)} - holes
    PC = J["pieces"]
    opt = {}
    for i, c in PC.items():
        s = set()
        for r in range(8):
            q = [(x, y) for x, y in c]
            if r & 4:
                q = [(-x, y) for x, y in q]
            for _ in range(r & 3):
                q = [(-y, x) for x, y in q]
            for dx in range(-9, 18):
                for dy in range(-9, 18):
                    z = frozenset(((x + dx, y + dy) for x, y in q))
                    if z <= full and tuple(J["anchors"][i]) in z:
                        s.add(z)
        opt[i] = s
    sols = []

    def go(rem, free, acc):
        if not rem:
            if not free:
                sols.append(dict(acc))
            return
        b = None
        for i in rem:
            o = [z for z in opt[i] if z <= free]
            if b is None or len(o) < len(b[1]):
                b = (i, o)
            if len(o) < 2:
                break
        for z in b[1]:
            go([j for j in rem if j != b[0]], free - z, acc + [(b[0], z)])

    go(list(PC), frozenset(full), [])
    s = sols[0]
    a1 = "|".join(
        (
            f"{i}:" + ",".join((f"{x}.{y}" for x, y in sorted(s[i], key=lambda t: (t[1], t[0]))))
            for i in sorted(s)
        )
    )
    return a1


def integer_lifts(data):
    J = files(data)["observations.json"]
    t = [int(v) for v in J["terminal"]]
    for i, j, c in reversed(J["operations"]):
        t[i] -= c * t[j] ** 2
    a2 = ",".join(map(str, t))
    assert ck(a2, J["answer_sha256"])
    return a2


def transposed_bitplanes(data):
    f = files(data)
    c = f["card.json"]
    S = c["samples"]
    pl = [None] * 8
    for j in range(8):
        d = base64.b64decode(f[f"planes/{j}.rle"]["base64"])
        b = []
        for i in range(0, len(d), 5):
            b += [d[i]] * int.from_bytes(d[i + 1 : i + 5], "little")
        n, i, m = max(
            ((sum((a >> i & 1 ^ e >> j & 1 == m for a, e in S)), i, m) for i in range(8) for m in (0, 1))
        )
        pl[i] = [x ^ m for x in b]
    o = bytes((sum((pl[i][k] << i for i in range(8))) for k in range(len(pl[0]))))[: c["size"]]
    return o[256:304].decode()


def root_register(data):
    J = files(data)["observations.json"]
    p = J["p"]
    x = np.arange(p, dtype=np.int64)
    v = np.zeros(p, np.int64)
    for a in reversed(J["coefficients"]):
        v = (v * x + a) % p
    a2 = ",".join(map(str, np.nonzero(v == 0)[0].tolist()))
    assert ck(a2, J["answer_sha256"])
    return a2


def calibration_film(data):
    f = files(data)
    c = f["card.json"]
    d = base64.b64decode(f["film.ppm"]["base64"])
    w, h = (c["width"], c["height"])
    d = d[-w * h * 3 :]
    pr = {x["nibble"]: sorted(x["samples"])[1] for x in c["calibration"]}
    nb = []
    for y in range(h):
        r = [d[(y * w + x) * 3] for x in range(w)]
        r = [min(pr, key=lambda n: abs(pr[n] - v)) for v in r]
        s = c["row_left_shifts"][y] % w
        nb += r[w - s :] + r[: w - s]
    o = bytes((nb[i] * 16 + nb[i + 1] for i in range(0, len(nb), 2)))[: c["size"]]
    return o[256:304].decode()


def blackout_timetable(data):
    f = files(data)
    J = f["gate-experiments.json"]
    N = f["network.json"]
    S = {}
    for G in J["gates"]:
        r = []
        for p in range(J["period_range"][0], J["period_range"][1] + 1):
            for a in range(p):
                for s in range(1, p):
                    k = sum((((t - a) % p < s) != bool(b) for t, b in G["observations"]))
                    if k == G["faults"]:
                        r.append((p, a, s))
        S[G["gate"]] = r[0]
    E = defaultdict(list)
    for e in N["edges"]:
        E[e[1]].append(e)
    start, end = (N["nodes"][0], N["nodes"][-1])
    cp = N["checkpoints"]

    def solve(mode):
        lab = defaultdict(list)
        cur = []
        best = None

        def grant(n, mask, v):
            if v == 0 and (mode == 0 and n == cp[0] or (mode == 1 and n in cp and (mask == 0))):
                return 1
            return v

        st = (0, 0, 0, 0, (start,), "", start, 0, 0, 0, 0)
        import heapq

        cur = [st]
        cnt = 0
        while cur:
            l = heapq.heappop(cur)
            toll, t, en, rk, path, vid, n, mask, cols, last, v = l
            cnt += 1
            if best and (toll, t) > best[:2]:
                continue
            key = (n, mask, cols, last, v)
            if any(
                (
                    q[0] <= toll
                    and q[1] <= t
                    and (q[2] <= en)
                    and (q[3] <= rk)
                    and ((q[4], q[5]) <= (path, vid))
                    for q in lab[key]
                )
            ):
                continue
            lab[key].append(l)
            if n == end:
                if mask == 3 and bin(cols).count("1") == 4 and (v == 2):
                    c = (toll, t, path, vid)
                    if best is None or c < best:
                        best = c
                continue
            for id, _, to, tl, du, e2, r2, co, gt in E[n]:
                e3, r3 = (en + e2, rk + r2)
                if e3 > N["energy"] or r3 > N["risk"]:
                    continue
                p, a, s = S[gt]
                dp = t
                while (dp - a) % p >= s:
                    dp += 1
                ar = dp + du
                if ar > N["deadline"]:
                    continue
                fee = N["change_fee"] if last and last != co + 1 else 0
                m2 = mask | (1 << cp.index(to) if to in cp else 0)
                v2 = grant(to, mask, v)
                heapq.heappush(
                    cur, (toll + tl + fee, ar, e3, r3, path + (to,), vid, to, m2, cols | 1 << co, co + 1, v2)
                )
                if v == 1 and co == N["permit_color"]:
                    heapq.heappush(
                        cur,
                        (
                            toll + max(0, tl - N["permit_discount"]) + fee,
                            ar,
                            e3,
                            r3,
                            path + (to,),
                            id,
                            to,
                            m2,
                            cols | 1 << co,
                            co + 1,
                            2,
                        ),
                    )
        return best

    for mode in (0, 1):
        b = solve(mode)
        if b is None:
            continue
        a2 = (
            ";".join((f"{k}:{p},{a},{s}" for k, (p, a, s) in sorted(S.items())))
            + "|"
            + ">".join(b[2])
            + f"|{b[3]}|{b[0]}|{b[1]}"
        )
        return a2


def parity_cathedral_twin_choirs(data):
    J = files(data)["paired-shares.json"]
    p = J["modulus"]
    R = [(r["x"], *r["unordered_pair"]) for r in J["rows"] if r["unordered_pair"]]
    n = len(R)
    dg = J["degree_each"]
    c, S = ransac(
        [[pow(x, k, p) for k in range(dg + 1)] for x, _, _ in R],
        [(a + b) % p for _, a, b in R],
        p,
        n - J["bad_pairs"],
    )
    ev = lambda P, x: sum((a * pow(x, k, p) for k, a in enumerate(P))) % p
    G = [r for r in R if ev(S, r[0]) == (r[1] + r[2]) % p]
    bad = sorted((r[0] for r in R if r not in G))
    P = solve([[pow(x, k, p) for k in range(2 * dg + 1)] for x, _, _ in G], [a * b % p for _, a, b in G], p)
    assert P
    D = [0] * (2 * dg + 1)
    for i, a in enumerate(S):
        for j, b in enumerate(S):
            D[i + j] += a * b
    D = [(d - 4 * q) % p for d, q in zip(D, P)]
    r = next((x for x in range(p) if x * x % p == D[-1]))
    Q = [0] * (dg + 1)
    Q[dg] = r
    iv = pow(2 * r, -1, p)
    for k in range(dg - 1, -1, -1):
        t = D[dg + k] - sum((Q[i] * Q[dg + k - i] for i in range(k + 1, dg) if k < dg + k - i <= dg))
        Q[k] = t * iv % p
    h = pow(2, -1, p)
    A = [(s + q) * h % p for s, q in zip(S, Q)]
    B = [(s - q) * h % p for s, q in zip(S, Q)]
    A, B = sorted([A, B])
    a1 = "|".join((",".join(map(str, t)) for t in (A, B, bad)))
    return a1


def scarred_inscription(data):
    J = files(data)["inscriptions.json"]
    AL = J["alphabet"]
    L = J["original_length"]

    def ed(a, b):
        d = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            q = [i]
            for j, y in enumerate(b, 1):
                q.append(min(d[j] + 1, q[-1] + 1, d[j - 1] + (x != y)))
            d = q
        return d[-1]

    out = {}
    for r in J["records"]:
        C = r["copies"]
        ok = None
        for c in C:
            cur = c
            sc = sum((ed(cur, q) for q in C))
            while 1:
                nb = (
                    [cur[:i] + x + cur[i + 1 :] for i in range(len(cur)) for x in AL]
                    + [cur[:i] + cur[i + 1 :] for i in range(len(cur))]
                    + [cur[:i] + x + cur[i:] for i in range(len(cur) + 1) for x in AL]
                )
                b = min(((sum((ed(z, q) for q in C)), abs(len(z) - L), z) for z in set(nb)))
                if b[0] >= sc:
                    break
                sc, _, cur = b
                if zlib.crc32(cur.encode()) == r["crc32"]:
                    ok = cur
                    break
            if ok:
                break
            for z in nb:
                if len(z) == L and zlib.crc32(z.encode()) == r["crc32"]:
                    ok = z
            if ok:
                break
        assert ok and all((ed(ok, q) <= 2 for q in C))
        out[r["index"]] = ok
    return "".join((out[k] for k in sorted(out)))


def frozen_recurrence(data):
    J = files(data)["recurrence.json"]
    p = J["modulus"]
    o = J["order"]
    T = J["traces"]
    n = len(T)
    c, x = ransac([t[:o][::-1] for t in T], [t[o] for t in T], p, int(n * 0.78), 3000)

    def run(s, k):
        s = list(s)
        for _ in range(k):
            s.append(sum((a * b for a, b in zip(x, s[::-1]))) % p)
        return s[o:]

    a1 = ",".join(map(str, x)) + "|" + ",".join(map(str, run(J["terminal_seed"], J["forecast_count"])))
    return a1


def cipher_cages(data):
    J = files(data)["cages.json"]
    N = J["size"]
    C = [(c["cells"], c["sum"]) for c in J["cages"]]
    cg = {}
    for i, (cl, s) in enumerate(C):
        for z in cl:
            cg[z] = i
    G = [0] * (N * N)
    sols = []
    R = [0] * N
    Cc = [0] * N
    rem = [s for _, s in C]
    emp = [len(c) for c, _ in C]

    def put(z, v):
        G[z] = v
        R[z // N] |= 1 << v
        Cc[z % N] |= 1 << v
        if z in cg:
            rem[cg[z]] -= v
            emp[cg[z]] -= 1

    def un(z):
        v = G[z]
        G[z] = 0
        R[z // N] ^= 1 << v
        Cc[z % N] ^= 1 << v
        if z in cg:
            rem[cg[z]] += v
            emp[cg[z]] += 1

    def cand(z):
        r = []
        for v in range(1, N + 1):
            if (R[z // N] | Cc[z % N]) >> v & 1:
                continue
            if z in cg:
                q = rem[cg[z]] - v
                e = emp[cg[z]] - 1
                if not e <= q <= N * e:
                    continue
            r.append(v)
        return r

    for z, v in J["givens"]:
        put(z, v)

    def go():
        b = None
        for z in range(N * N):
            if not G[z]:
                c = cand(z)
                if b is None or len(c) < len(b[1]):
                    b = (z, c)
                if len(c) < 2:
                    break
        if b is None:
            sols.append("".join(map(str, G)))
            return len(sols) > 1
        for v in b[1]:
            put(b[0], v)
            if go():
                return True
            un(b[0])

    go()
    return sols[0]


def two_half_rounds(data):
    J = files(data)["observations.json"]
    for hi in (0, 1):
        sp = (lambda x: (x >> 4, x & 15)) if hi == 0 else lambda x: (x & 15, x >> 4)
        F = defaultdict(Counter)
        G = defaultdict(Counter)
        for x, y in J["probes"]:
            l, r = sp(x)
            a, b = sp(y)
            F[r][l ^ a] += 1
            G[a][r ^ b] += 1
        if len(F) < 16 or len(G) < 16:
            continue
        F = {k: c.most_common(1)[0][0] for k, c in F.items()}
        G = {k: c.most_common(1)[0][0] for k, c in G.items()}
        o = []
        for y in J["target"]:
            a, b = sp(y)
            r = b ^ G[a]
            l = a ^ F[r]
            o.append(l << 4 | r if hi == 0 else r << 4 | l)
        s = bytes(o).rstrip(b"\x00").decode("latin1")
        if ck(s, J["answer_sha256"]):
            a1 = s
    return a1


def phase_mesh(data):
    J = files(data)["phase-mesh.json"]
    p = J["modulus"]
    A = defaultdict(dict)
    for r in J["readings"]:
        A[r["a"]][r["b"]] = r["delta"]
        A[r["b"]][r["a"]] = -r["delta"] % p
    N = J["nodes"]
    r0, v0 = J["anchor"]
    ph = {
        n: (
            0
            if n == r0
            else Counter([A[r0][n]] + [(A[r0][m] + A[m][n]) % p for m in N if m not in (r0, n)]).most_common(
                1
            )[0][0]
        )
        for n in N
    }
    for _ in range(20):
        for n in N:
            if n != r0:
                ph[n] = Counter(((ph[m] + A[m][n]) % p for m in N if m != n)).most_common(1)[0][0]
    ph = {n: (v + v0) % p for n, v in ph.items()}
    bad = sorted((r["id"] for r in J["readings"] if (ph[r["b"]] - ph[r["a"]] - r["delta"]) % p))
    return ",".join((str(ph[n]) for n in N)) + "|" + ",".join(bad)


def matching_vault(data):
    f = files(data)
    Lr = f["left-register.json"]["records"]
    J = f["right-register.json"]
    cal = J["calibration"]
    n = 5
    T = []
    for j in range(n):
        b = max(
            (
                (lambda t: (t[1], i, s, t[0]))(Counter((r[j] - s * l[i] for l, r in cal)).most_common(1)[0])
                for i in range(n)
                for s in (1, -1)
            )
        )
        T.append(b[1:])
    o = []
    used = set()
    for l in sorted(Lr, key=lambda r: r["id"]):
        e = [s * l["signature"][i] + k for i, s, k in T]
        m = [r["id"] for r in J["records"] if sum((a == b for a, b in zip(e, r["signature"]))) >= 4]
        assert len(m) == 1
        o.append(f"{l['id']}:{m[0]}")
        used |= set(m)
    assert len(used) == len(Lr)
    a1 = ",".join(o)
    return a1


def trellis_echo(data):
    f = files(data)
    TR = f["known-experiments.json"]["training"]
    C = f["capture.json"]
    M = []
    for c in range(3):
        b = (0,)
        for m in range(1, 32):
            k = t = 0
            for tr in TR:
                h = 0
                for q, bit in enumerate(tr["input"]):
                    x = h << 1 | int(bit)
                    h = x & 15
                    k += par(x & m) ^ int(tr["output"][3 * q + c])
                    t += 1
            for pol, s in ((0, t - k), (1, k)):
                b = max(b, (s, m, pol))
        M.append(b[1:])
    E = [tuple((par(x & m) ^ p for m, p in M)) for x in range(32)]
    r = [int(x) for x in C["encoded"]]
    INF = 10**9
    cost = [0] + [INF] * 15
    bk = []
    for q in range(len(r) // 3):
        y = r[3 * q : 3 * q + 3]
        nc = [INF] * 16
        b = [None] * 16
        for h in range(16):
            if cost[h] < INF:
                for bit in (0, 1):
                    x = h << 1 | bit
                    d = cost[h] + sum((a != z for a, z in zip(E[x], y)))
                    if d < nc[x & 15]:
                        nc[x & 15] = d
                        b[x & 15] = (h, bit)
        cost = nc
        bk.append(b)
    s = 0
    bits = []
    for b in reversed(bk):
        s, bit = b[s]
        bits.append(bit)
    bits = bits[::-1][:-4]
    by = bytes((int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, len(bits), 8)))
    return by[:-4].decode() + "|" + ",".join((str(m) for m, _ in M)) + "|" + "".join((str(p) for _, p in M))


def projection_calc(data):
    J = files(data)["projection.json"]
    w, h = (J["width"], J["height"])
    P = 1000003
    MS = J["measurements"]
    fx = []
    fb = []
    for r in range(h):
        fx.append([int(i // w == r) for i in range(w * h)])
        fb.append(J["row_totals"][r])
    for c in range(w - 1):
        fx.append([int(i % w == c) for i in range(w * h)])
        fb.append(J["column_totals"][c])
    rng = random.Random(0)
    k = w * h - len(fx)
    while 1:
        s = rng.sample(MS, k)
        x = solve(fx + [m["mask"] for m in s], fb + [m["reading"] for m in s], P)
        if x is None or max(x) > J["max_cell"]:
            continue
        bad = sorted((m["id"] for m in MS if sum((a * b for a, b in zip(m["mask"], x))) != m["reading"]))
        if len(bad) <= J["faults"]:
            break
    a1 = "".join(map(str, x)) + "|" + ",".join(bad)
    return a1


def state_echo(data):
    f = files(data)
    J = f["compound-traces.json"]
    R = f["recording.json"]
    S = J["states"]
    A = J["input_symbols"]
    T = J["traces"]
    O = {}
    for t in T:
        assert O.setdefault((t["start"], t["inputs"][0]), t["outputs"][0]) == t["outputs"][0]
    V = defaultdict(Counter)
    for t in T:
        for u in S:
            if len(t["inputs"]) > 1:
                V[t["start"], t["inputs"][0]][u] += O[u, t["inputs"][1]] == t["outputs"][1]
            else:
                V[t["start"], t["inputs"][0]][u] += 3 * (t["end"] == u)

    def ch(N):
        e = 0
        d = Counter()
        for t in T:
            s = t["start"]
            for i, (c, o) in enumerate(zip(t["inputs"], t["outputs"])):
                if O[s, c] != o:
                    d[i] += 1
                s = N[s, c]
            e += s != t["end"]
        return (e, d)

    N = {k: v.most_common(1)[0][0] for k, v in V.items()}
    best = ch(N)
    while best[0]:
        im = False
        for k in N:
            for u in S:
                q = dict(N)
                q[k] = u
                z = ch(q)
                if (z[0], sum(z[1].values())) < (best[0], sum(best[1].values())):
                    N, best, im = (q, z, True)
        if not im:
            break
    s = R["initial"]
    o = ""
    for y in R["encoded"]:
        c = [a for a in A if O[s, a] == y]
        assert len(c) == 1
        o += c[0]
        s = N[s, c[0]]
    tb = "\n".join((f"{s},{a},{O[s, a]},{N[s, a]}" for s in sorted(S) for a in A))
    return o + "|" + hashlib.sha256(tb.encode()).hexdigest()


def threefold_budget(data):
    J = files(data)["budgets.json"]
    I = J["items"]
    n = len(I)

    def sums(v):
        a = np.zeros(1, np.int32)
        for x in v:
            a = np.concatenate([a, a + x])
        return a

    ok = np.ones(1 << n, bool)
    for d in range(3):
        ok &= sums([i["costs"][d] for i in I]) <= J["budgets"][d]
    v = np.where(ok, sums([i["value"] for i in I]), -1)
    m = v.max()
    c = [sorted((I[i]["id"] for i in range(n) if s >> i & 1)) for s in np.nonzero(v == m)[0].tolist()]
    a1 = f"{m}|{','.join(min(c))}"
    return a1


def ghost_instrument_coupled_sensors(data):
    f = files(data)
    C = f["calibration.json"]
    A = f["instrument-a.json"]
    B = f["instrument-b.json"]
    P = 1000003
    pm = [
        max(range(8), key=lambda i: sum((q["canonical"][i] == q["sensor_b"][j] for q in C["feature_pairs"])))
        for j in range(8)
    ]
    Q = C["quantum"]
    gb = [
        (G, b)
        for G in C["gain_options"]
        for b in range(-65, 66)
        if sum(((G * r["level"] + b) // Q * Q != r["reading"] for r in C["gain_calibration"]))
        == C["gain_faults"]
    ]
    R = A["rows"]
    rem = R
    mods = []
    rng = random.Random(0)
    for _ in range(400000):
        s = rng.sample(R, 9)
        x = solve([[1] + r["features"] for r in s], [r["reading"] for r in s], P)
        if not x:
            continue
        x = [a - P if a > P // 2 else a for a in x]
        if max(map(abs, x)) > 27:
            continue
        if x in mods:
            continue
        bad = [
            r["id"] for r in R if x[0] + sum((a * b for a, b in zip(x[1:], r["features"]))) != r["reading"]
        ]
        if len(bad) > 32:
            continue
        mods.append(x)
        if len(bad) == A["bad_count"]:
            for G, b in gb:
                bb = []
                for r in B["rows"]:
                    z = x[0] + sum((x[1 + pm[j]] * r["features"][j] for j in range(8)))
                    if (G * z + b) // Q * Q != r["reading"]:
                        bb.append(r["id"])
                if len(bb) == B["bad_count"]:
                    a2 = (
                        ",".join(map(str, x))
                        + "|"
                        + ",".join(map(str, pm))
                        + f"|{G},{b}|"
                        + ",".join(sorted(bad + bb))
                    )
                    return a2


def unglossed_register(data):
    f = files(data)
    J = f["compound-lexicon.json"]
    L = f["long-inscription.json"]
    S = J["symbols"]
    D = {s: None for s in S}
    ex = [(e["gloss"], e["encoded"]) for e in J["examples"]]

    def prop(D):
        while 1:
            ch = False
            for gl, e in ex:
                ac = [set(), set(), set()]
                for i in (2, 3, 4):
                    for j in (2, 3, 4):
                        if 2 <= len(e) - i - j <= 4:
                            p = (e[:i], e[i : i + j], e[i + j :])
                            if all((D[s] is None or q in D[s] for s, q in zip(gl, p))) and all(
                                ((gl[a] == gl[b]) == (p[a] == p[b]) for a in range(3) for b in range(a))
                            ):
                                for a, q in zip(ac, p):
                                    a.add(q)
                for s, a in zip(gl, ac):
                    n = a if D[s] is None else D[s] & a
                    if n != D[s]:
                        D[s] = n
                        ch = True
                    if not n:
                        return False
            for s in S:
                if D[s] and len(D[s]) == 1:
                    q = next(iter(D[s]))
                    for t in S:
                        if t != s and D[t]:
                            n = {z for z in D[t] if not (z.startswith(q) or q.startswith(z))}
                            if n != D[t]:
                                D[t] = n
                                ch = True
                            if not n:
                                return False
            if not ch:
                return True

    def dec(D):
        inv = {next(iter(v)): k for k, v in D.items()}
        o = ""
        e = L["encoded"]
        i = 0
        while i < len(e):
            for n in (2, 3, 4):
                if e[i : i + n] in inv:
                    o += inv[e[i : i + n]]
                    i += n
                    break
            else:
                return None
        return o if len(o) == L["symbol_count"] and zlib.crc32(o.encode()) == L["crc32"] else None

    def go(D):
        if not prop(D):
            return None
        m = [s for s in S if len(D[s]) > 1]
        if not m:
            return (dec(D), D) if dec(D) else None
        s = min(m, key=lambda s: len(D[s]))
        for q in D[s]:
            E = dict(D)
            E[s] = {q}
            r = go(E)
            if r:
                return r

    o, D = go(D)
    a1 = o + "|" + ",".join((next(iter(D[s])) for s in S))
    return a1


def state_bus(data):
    J = files(data)["observations.json"]
    M = {(s, o): (i, n) for s, i, o, n in J["probes"]}
    s = 0
    a = ""
    for y in J["target"]:
        i, s = M[s, y]
        a += str(i)
    assert ck(a, J["answer_sha256"])
    return a


def overlapping_export(data):
    J = files(data)["observations.json"]
    S = {}
    for st, r, f in J["records"]:
        for i, v in enumerate(f):
            assert S.setdefault((st + (i + r) % 16) % 101, v) == v
    a1 = ",".join((str(S[i]) for i in J["indices"]))
    assert ck(a1, J["answer_sha256"])
    return a1


def unwritten_parities(data):
    J = files(data)["parity-card.json"]
    W = J["width"]
    n = W * W
    K = {int(k): v for k, v in J["known"].items()}
    rows = [1 << k for k in K] + [sum((1 << c for c in q["cells"])) for q in J["parities"]]
    rhs = list(K.values()) + [q["parity"] for q in J["parities"]]
    x, r = gf2_solve(rows, rhs, n)
    s = "".join((str(x >> i & 1) for i in range(n)))
    return s


def coupled_placement(data):
    J = files(data)["placement.json"]
    n = len(J["sites"])
    inp = f"{n}\n" + "\n".join(
        (
            " ".join((str(-1 if v is None else v) for v in r))
            for M in (J["distance"], J["interaction"], J["placement"])
            for r in M
        )
    )
    r = subprocess.run([build_qap()], input=inp, capture_output=True, text=True).stdout.split()
    a1 = r[0]
    return a1


def differential_stream(data):
    f = files(data)
    c = f["card.json"]
    B = {}
    for k in f:
        if k.startswith("blocks"):
            d = base64.b64decode(f[k]["base64"])
            s, pc, L, crc = struct.unpack(">HIHI", d[:12])
            q = d[12:]
            if len(q) != L:
                continue
            key = (pc ^ s * 41) & 255
            p = 0
            o = bytearray()
            for x in q:
                p ^= x ^ key
                o.append(p)
            if zlib.crc32(o) == crc:
                B[s] = (pc, crc, bytes(o))
    p = 0
    o = b""
    for s in sorted(B):
        assert B[s][0] == p
        p = B[s][1]
        o += B[s][2]
    return o[256:304].decode()


def feedback_cell(data):
    J = files(data)["observations.json"]
    p = J["p"]
    Q = J["probes"]
    c, x = ransac([q[:2] for q in Q], [q[2] for q in Q], p, len(Q), 2000)
    a, b = x
    s = J["terminal"]
    for u in reversed(J["inputs"]):
        s = (s - b * u) * pow(a, -1, p) % p
    a1 = str(s)
    assert ck(a1, J["answer_sha256"])
    return a1


def sequence_alignment(data):
    J = files(data)["alignment.json"]
    A, B = (J["first"], J["second"])
    n, m = (len(A), len(B))
    T = [[None] * (m + 1) for _ in range(n + 1)]
    T[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            o = []
            if i < n:
                o.append(T[i + 1][j] + J["deletion"][A[i]])
            if j < m:
                o.append(T[i][j + 1] + J["insertion"][B[j]])
            if i < n and j < m:
                o.append(T[i + 1][j + 1] + J["substitution"][A[i]][B[j]])
            T[i][j] = min(o)
    i = j = 0
    o = ""
    while (i, j) != (n, m):
        if i < n and T[i][j] == T[i + 1][j] + J["deletion"][A[i]]:
            o += "D"
            i += 1
        elif j < m and T[i][j] == T[i][j + 1] + J["insertion"][B[j]]:
            o += "I"
            j += 1
        else:
            o += "M"
            i += 1
            j += 1
    return f"{T[0][0]}|{o}"


def network_projection(data):
    J = files(data)["network.json"]
    n = len(J["nodes"])
    N = J["nodes"]
    L = J["label_calibration"]
    P = 1000003
    pm = [max(range(n), key=lambda i: sum((a[i] == b[j] for a, b in L))) for j in range(n)]
    assert sorted(pm) == list(range(n))
    T = J["probe_tests"]
    A = {}
    for j in range(n):
        c, x = ransac(
            [t["probe"] for t in T],
            [t["measured"][j] for t in T],
            P,
            len(T) - J["max_corrupt_per_channel"],
            3000,
        )
        assert set(x) <= {0, 1}
        A[pm[j]] = x
    assert all((A[i][j] == A[j][i] for i in range(n) for j in range(n))) and (
        not any((A[i][i] for i in range(n)))
    )
    a1 = (
        ",".join((f"{N[i]}>{N[j]}" for i in range(n) for j in range(i + 1, n) if A[i][j]))
        + "|"
        + ",".join(map(str, pm))
    )
    return a1


def reservoir_relay(data):
    J = files(data)["reservoir.json"]
    s = min_cost_flow.SimpleMinCostFlow()
    E = J["edges"]
    for e in E:
        s.add_arc_with_capacity_and_unit_cost(e[1], e[2], e[3], e[4])
    s.set_node_supply(0, J["demand"])
    s.set_node_supply(J["nodes"] - 1, -J["demand"])
    assert s.solve() == s.OPTIMAL
    a2 = f"{s.optimal_cost()}|" + ",".join(
        sorted((f"{e[0]}:{s.flow(i)}" for i, e in enumerate(E) if s.flow(i)))
    )
    return a2


def sable_grammar_fractured_dialects(data):
    J = files(data)["parallel-corpus.json"]
    NS = defaultdict(Counter)
    VS = defaultdict(Counter)
    PS = Counter()
    VX = defaultdict(Counter)
    NX = defaultdict(Counter)
    isn = lambda x: x[:2] in ("qu", "za")
    for e in J["examples"]:
        G = e["gloss"]
        for x in e["utterance"].split():
            if isn(x):
                i = 0 if x[:2] == "qu" else 3
                if G[i] != "?":
                    NS[x[2:]][G[i], G[i + 1]] += 1
            elif G[2] != "?":
                VS[x][G[2], G[5]] += 1
    assert all((len(c) == 1 for c in list(NS.values()) + list(VS.values())))
    o1 = []
    for q in J["queries"]:
        w = q.split()
        s = next((x for x in w if x[:2] == "qu"))
        o = next((x for x in w if x[:2] == "za"))
        v = next((x for x in w if not isn(x)))
        a, b, c = [t.most_common(1)[0][0] for t in (NS[s[2:]], VS[v], NS[o[2:]])]
        o1.append("-".join([a[0], a[1], b[0], c[0], c[1], b[1]]).lower())
    a1 = "|".join(o1)
    return a1


def stripe_morgue(data):
    f = files(data)
    G = defaultdict(list)
    for k in f:
        if k.startswith("shards/"):
            d = base64.b64decode(f[k]["base64"])
            G[d[:10]].append((k[7:-4], d[10], struct.unpack(">20H", d[11:51])))
    p = 257
    bad = []
    ch = {}
    for t, sh in G.items():
        n = len(sh)
        ok = None
        for s in combinations(sh, 8):
            cs = solve([[pow(x[1], k, p) for k in range(8)] for x in s], [x[2][0] for x in s], p)
            if cs is None:
                continue
            m = [x for x in sh if sum((a * pow(x[1], k, p) for k, a in enumerate(cs))) % p == x[2][0]]
            if len(m) >= n - 2:
                ok = m
                break
        bad += [x[0] for x in sh if x not in ok]
        M = [[pow(x[1], k, p) for k in range(8)] for x in ok]
        col = [solve(M, [x[2][c] for x in ok], p) for c in range(20)]
        b = bytes((col[c][k] for k in range(8) for c in range(20)))
        L = b[1]
        assert zlib.crc32(b[: 2 + L]) == int.from_bytes(b[2 + L : 6 + L], "big"), b
        ch[b[0]] = b[2 : 2 + L].decode()
    return "".join((ch[k] for k in sorted(ch))) + "|" + ",".join(sorted(bad))


def fractional_press(data):
    J = files(data)["press.json"]
    W = J["weights"]
    tot = sum(W)
    v = Fr(int(J["tag_hex"], 16), 1 << J["denominator_power"])
    cu = [0]
    for w in W:
        cu.append(cu[-1] + w)
    o = ""
    for _ in range(J["length"]):
        k = next((i for i in range(len(W)) if cu[i] <= v * tot < cu[i + 1]))
        o += J["alphabet"][k]
        v = (v * tot - cu[k]) / W[k]
    a1 = o
    return a1


def prism_matrix(data):
    f = files(data)
    J = f["calibration.json"]
    C = f["capture.json"]
    p = J["modulus"]
    L = J["channel_labels"]
    S = J["samples"]
    n = 6
    pm = [
        max(range(n), key=lambda i: sum((q["canonical"][i] == q["exported"][j] for q in L))) for j in range(n)
    ]
    assert sorted(pm) == list(range(n))
    rng = random.Random(0)
    while 1:
        s = rng.sample(S, n + 1)
        M = [solve([q["stimulus"] + [1] for q in s], [q["exported"][j] for q in s], p) for j in range(n)]
        if None in M:
            continue
        bad = [
            q["id"]
            for q in S
            if any(
                (
                    (sum((a * b for a, b in zip(M[j], q["stimulus"] + [1]))) - q["exported"][j]) % p
                    for j in range(n)
                )
            )
        ]
        if len(bad) <= J["sample_faults"]:
            break
    pv = C["initial_feedback"]
    o = ""
    for b in C["blocks"]:
        x = solve([m[:n] for m in M], [(b[j] - M[j][n]) % p for j in range(n)], p)
        o += "".join((C["alphabet"][(a - q) % p] for a, q in zip(x, pv)))
        pv = [0] * n
        for j in range(n):
            pv[pm[j]] = b[j]
    return o + "|" + ",".join(sorted(bad))


def postfix_scriptorium(data):
    J = files(data)["experiments.json"]
    OP = {
        "ADD": lambda a, b: a + b,
        "SUB": lambda a, b: a - b,
        "MUL": lambda a, b: a * b,
        "XOR": lambda a, b: a ^ b,
        "ROL": lambda a, b: a << b % 8 | a >> 8 - b % 8,
        "MIX": lambda a, b: 3 * a + 5 * b,
    }

    def ev(e, m):
        s = []
        for t in e:
            if isinstance(t, str):
                b = s.pop()
                a = s.pop()
                s.append(OP[m[t]](a, b) & 255)
            else:
                s.append(t)
        return s[0]

    r = max(
        (
            (
                sum(
                    (
                        ev(c["expression"], dict(zip(J["operators"], q))) == c["result"]
                        for c in J["calibration"]
                    )
                ),
                q,
            )
            for q in permutations(OP)
        )
    )
    m = dict(zip(J["operators"], r[1]))
    s = bytes((ev(e, m) for e in J["program"]))
    a1 = s.decode() + "|" + ",".join((f"{k}:{m[k]}" for k in sorted(m)))
    return a1


def spectrum_card(data):
    f = files(data)
    C = f["terminal-card.json"]

    def wv(b):
        w = wave.open(io.BytesIO(base64.b64decode(b)))
        return (w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float))

    fs, tr = wv(f["training.wav"]["base64"])
    _, rx = wv(f["recording.wav"]["base64"])
    F = C["nominal_frequency_candidates"]
    ts = C["training_symbols"]
    D = len(tr) / len(ts)
    k = D / C["nominal_training_samples"]
    D = int(D)

    def spec(x, F, k):
        t = np.arange(len(x)) / fs
        return np.array([abs(np.exp(-2j * np.pi * q / k * t) @ x) / len(x) for q in F])

    for kk in (k, 1 / k):
        cb = {}
        mr = []
        for i, ch in enumerate(ts):
            p = spec(tr[i * D : (i + 1) * D], F, kk)
            o = np.argsort(p)[::-1]
            cb[ch] = tuple(sorted((F[j] for j in o[:2])))
            mr.append(p[o[1]] / p[o[2]])
        if len(set(cb.values())) == 32 and min(mr) > 1.5:
            break
    AL = C["alphabet"]
    N = 6 + C["payload_symbols"] + 7
    t = np.arange(len(rx)) / fs
    CS = np.array([np.concatenate([[0], np.cumsum(rx * np.exp(-2j * np.pi * q / kk * t))]) for q in F])
    ix = np.array([[F.index(v) for v in cb[c]] for c in AL])
    best = []
    for d in C["actual_duration_delta_candidates"]:
        for A, B in (
            (D, D + d),
            (D + d, D),
            (D - d, D),
            (D, D - d),
            (D - d // 2, D - d // 2 + d),
            (D - d // 2 + d, D - d // 2),
            (D - d, D + d),
            (D + d, D - d),
        ):
            ed = np.concatenate([[0], np.cumsum([A if i % 2 == 0 else B for i in range(N)])])
            for st in range(0, 601, 4):
                e = ed + st
                if e[-1] > len(rx):
                    continue
                P = abs(CS[:, e[1:]] - CS[:, e[:-1]]) / (e[1:] - e[:-1])
                sc = P[ix].sum(1)
                w = sc.argmax(0)
                best.append((sc.max(0).sum(), A, B, st, "".join((AL[j] for j in w))))
    best.sort(reverse=True)
    for b in best[:3000]:
        s = b[4]
        if s[:6] == C["sync"]:
            c = 0
            for ch in s[-7:]:
                c = c * 32 + AL.index(ch)
            if c == zlib.crc32(s[6:70].encode()):
                a2 = s[6:70] + "|" + ",".join((f"{cb[c][0]}/{cb[c][1]}" for c in AL))
                return a2
                break


def field_of_mirrors(data):
    f = files(data)
    J = f["bench.json"]
    K = f["mirrors.json"]
    lo, hi = J["prime_interval"]
    c = max(
        (
            (sum(((a * b + q - r) % p == 0 and r < p for a, b, q, r in J["register_tests"])), p)
            for p in range(lo, hi + 1)
            if all((p % d for d in range(2, 260)))
        )
    )
    p = c[1]
    c, x = ransac(
        [[a, 1] for a, _ in J["tag_calibration"]],
        [t for _, t in J["tag_calibration"]],
        p,
        len(J["tag_calibration"]) - 3,
    )
    G, Bi = x
    R = [((r["tag"] - Bi) * pow(G, -1, p) % p, *r["pair"]) for r in K["rows"] if r["pair"]]
    n = len(R)
    dg = K["degree"]
    c, S = ransac(
        [[pow(x, k, p) for k in range(dg + 1)] for x, _, _ in R],
        [(a + b) % p for _, a, b in R],
        p,
        n - K["corrupted_pairs"],
    )
    ev = lambda P, x: sum((a * pow(x, k, p) for k, a in enumerate(P))) % p
    Gd = [r for r in R if ev(S, r[0]) == (r[1] + r[2]) % p]
    bad = sorted((r[0] for r in R if r not in Gd))
    P = solve([[pow(x, k, p) for k in range(2 * dg + 1)] for x, _, _ in Gd], [a * b % p for _, a, b in Gd], p)
    assert P
    D = [0] * (2 * dg + 1)
    for i, a in enumerate(S):
        for j, b in enumerate(S):
            D[i + j] += a * b
    D = [(d - 4 * q) % p for d, q in zip(D, P)]
    r = next((x for x in range(p) if x * x % p == D[-1]))
    Q = [0] * (dg + 1)
    Q[dg] = r
    iv = pow(2 * r, -1, p)
    for k in range(dg - 1, -1, -1):
        Q[k] = (D[dg + k] - sum((Q[i] * Q[dg + k - i] for i in range(k + 1, dg)))) * iv % p
    h = pow(2, -1, p)
    A = [(s + q) * h % p for s, q in zip(S, Q)]
    B = [(s - q) * h % p for s, q in zip(S, Q)]
    A, B = sorted([A, B])
    a1 = "|".join([f"{p},{G},{Bi}"] + [",".join(map(str, t)) for t in (A, B, bad)])
    return a1


def balanced_severance(data):
    J = files(data)["partition.json"]
    n = J["vertices"]
    best = None
    qs = [(sum((1 << v for v in q["vertices"])), q["left_count"]) for q in J["quotas"]]
    E = J["edges"]
    for c in combinations(range(1, n), J["left_size"] - 1):
        m = 1 | sum((1 << v for v in c))
        if all(((m & q).bit_count() == k for q, k in qs)):
            w = sum((e[2] for e in E if (m >> e[0] ^ m >> e[1]) & 1))
            t = (w, (0,) + c)
            if best is None or t < best:
                best = t
    return f"{best[0]}|{','.join(map(str, best[1]))}"


def subset_transcript(data):
    J = files(data)["observations.json"]
    W = J["weights"]
    n = len(W)
    h = n // 2

    def en(r):
        L = [(0, 0, 0, 0)]
        for i in r:
            L += [(s + W[i], c + (i + 1) ** 3, k + 1, m | 1 << i) for s, c, k, m in L]
        return L

    D = {}
    for s, c, k, m in en(range(h)):
        D.setdefault((s, c, k), []).append(m)
    R = []
    for s, c, k, m in en(range(h, n)):
        for q in D.get((J["sum"] - s, J["check"] - c, 15 - k), []):
            R.append(m | q)
    for m in R:
        a = ",".join((str(i) for i in range(n) if m >> i & 1))
        if ck(a, J["answer_sha256"]):
            a1 = a
    return a1


def reversible_loom(data):
    J = files(data)["loom.json"]
    w = J["width"]
    M = (1 << w) - 1
    rl = lambda x, k: (x << k | x >> w - k) & M if k % w else x

    def F(rule, b):
        l = rl(b, 1)
        r = rl(b, w - 1)
        o = 0
        for i in range(8):
            if rule >> i & 1:
                o |= (l if i & 4 else ~l) & (b if i & 2 else ~b) & (r if i & 1 else ~r)
        return o & M

    sol = []
    for rule in range(256):
        cand = None
        for c in J["calibration"]:
            a, b = c["initial"]
            for _ in range(c["steps"]):
                a, b = (b, a ^ F(rule, b))
            k = {k for k in range(w) if [rl(a, k), rl(b, k)] == c["exported"]}
            cand = k if cand is None else cand & k
            if not cand:
                break
        if cand:
            sol.append((rule, cand))
    for rule, ks in sol:
        for k in ks:
            a, b = [rl(x, (w - k) % w) for x in J["exported_terminal"]]
            for _ in range(J["main_steps"]):
                a, b = (b ^ F(rule, a), a)
            for kk in (k,):
                return f"{rule},{kk},{a},{b}"


def carry_cipher(data):
    J = files(data)["observations.json"]
    p = J["p"]
    sols = []
    for a in range(1, p):
        for S0 in range(p):
            x, y = J["probes"][0]
            b = (y[0] - a * x[0] - S0) % p
            ok = True
            for x, y in J["probes"]:
                S = S0
                for u, v in zip(x, y):
                    if (a * u + b + S - v) % p:
                        ok = False
                        break
                    S = (3 * S + 5 * u + v) % p
                if not ok:
                    break
            if ok and b:
                sols.append((a, b, S0))
    a, b, S = sols[0]
    o = []
    for v in J["target"]:
        u = (v - b - S) * pow(a, -1, p) % p
        o.append(u)
        S = (3 * S + 5 * u + v) % p
    a1 = bytes(o).rstrip(b"\x00").decode("latin1")
    assert ck(a1, J["answer_sha256"])
    return a1


def fragmented_seating(data):
    J = files(data)["seating.json"]
    N = J["names"]
    C = J["constraints"]
    n = len(N)
    sols = []

    def ok(P, q):
        for c in C:
            if q in (c["a"], c["b"]) and c["a"] in P and (c["b"] in P):
                x, y = (P[c["a"]], P[c["b"]])
                d = abs(x - y)
                k = c["kind"]
                v = c["value"]
                if not {"distance": d == v, "before": x < y, "parity": d % 2 == v, "gap": d >= v}[k]:
                    return False
        return True

    def go(i, P, used):
        if i == n:
            sols.append(sorted(P, key=P.get))
            return
        for s in range(n):
            if not used >> s & 1:
                P[N[i]] = s
                if ok(P, N[i]):
                    go(i + 1, P, used | 1 << s)
                del P[N[i]]

    go(0, {}, 0)
    return ",".join(sols[0])


def latent_channel(data):
    J = files(data)["automaton.json"]
    T, E, O = (J["transition_cost"], J["emission_cost"], J["observations"])
    n = len(T)
    m = len(O)
    B = [[10**9] * n for _ in range(m)]
    B[m - 1][J["terminal"]] = 0
    for t in range(m - 2, -1, -1):
        for i in range(n):
            B[t][i] = min((T[i][j] + E[j][O[t + 1]] + B[t + 1][j] for j in range(n)))
    s = J["start"]
    o = ""
    c = 0
    for t in range(m):
        v = [T[s][j] + E[j][O[t]] + B[t][j] for j in range(n)]
        j = v.index(min(v))
        if t == 0:
            tot = min(v)
        s = j
        o += J["states"][j]
    a1 = f"{tot}|{o}"
    return a1


def column_cipher(data):
    J = files(data)["observations.json"]
    from collections import defaultdict

    pm = []
    sub = {}
    for j in range(7):
        r = []
        for i in range(7):
            D = defaultdict(set)
            for a, b in J["probes"]:
                for k in range(0, len(a), 7):
                    D[a[k + i]].add(b[k + j])
            if all((len(v) == 1 for v in D.values())):
                r.append(i)
                dd = D
        assert len(r) == 1
        pm.append(r[0])
        for k, v in dd.items():
            assert sub.setdefault(k, min(v)) == min(v)
    inv = {v: k for k, v in sub.items()}
    a = ""
    for k in range(0, len(J["target"]), 7):
        q = [0] * 7
        for j in range(7):
            q[pm[j]] = inv[J["target"][k + j]]
        a += "".join(q)
    a = a[: J["length"]]
    assert ck(a, J["answer_sha256"])
    return a


def congruence_matrix(data):
    J = files(data)["observations.json"]
    X = [0] * 5
    M = 1
    for t in J["tables"]:
        p = t["p"]
        c, x = ransac([r[:5] for r in t["rows"]], [r[5] for r in t["rows"]], p, len(t["rows"]) - 3, 20000)
        X = [a + M * ((b - a) * pow(M, -1, p) % p) for a, b in zip(X, x)]
        M *= p
    a1 = ",".join(map(str, X))
    assert ck(a1, J["answer_sha256"])
    return a1


SOLVERS = {
    "Interaction Ghost": interaction_ghost,
    "Exponent Ledger": exponent_ledger,
    "Rotated Bit Bus": rotated_bit_bus,
    "Binary Lattice": binary_lattice,
    "Split Codeword": split_codeword,
    "Reordered Alphabet": reordered_alphabet,
    "Interference Spectrum": interference_spectrum,
    "Quiet Carrier: Overlapping Frames": quiet_carrier_overlapping_frames,
    "Numbered Shares": numbered_shares,
    "Circular Multiplication": circular_multiplication,
    "Rational Refraction": rational_refraction,
    "Affine Transport": affine_transport,
    "Composite Register": composite_register,
    "Triangular Function": triangular_function,
    "Resonance Kernel": resonance_kernel,
    "Packed Oracle": packed_oracle,
    "Sheared Codebook": sheared_codebook,
    "Locked Circuit: Clockwork Labyrinth": locked_circuit_clockwork_labyrinth,
    "Textile Codec": textile_codec,
    "Projective Alphabet": projective_alphabet,
    "Serpentine Film": serpentine_film,
    "Black Pendulum: Phantom Clock": black_pendulum_phantom_clock,
    "Residue Chronicle": residue_chronicle,
    "Factory Interlock": factory_interlock,
    "Feedback Alphabet": feedback_alphabet,
    "Single-Pass Itinerary": single_pass_itinerary,
    "Clockwork Oracle: Scrambled Register Bus": clockwork_oracle_scrambled_register_bus,
    "Mixed Radix": mixed_radix,
    "Erased Stripes": erased_stripes,
    "Weighted Syntax": weighted_syntax,
    "Lane Permutation": lane_permutation,
    "Archive of Echoes: Broken Directory": archive_of_echoes_broken_directory,
    "Serial Operators": serial_operators,
    "Adjacent Powers": adjacent_powers,
    "Broken Telegraph: Lost Codebook": broken_telegraph_lost_codebook,
    "Nonlinear Parity": nonlinear_parity,
    "Polyform Foundry": polyform_foundry,
    "Integer Lifts": integer_lifts,
    "Transposed Bitplanes": transposed_bitplanes,
    "Root Register": root_register,
    "Calibration Film": calibration_film,
    "Blackout Timetable": blackout_timetable,
    "Parity Cathedral: Twin Choirs": parity_cathedral_twin_choirs,
    "Scarred Inscription": scarred_inscription,
    "Frozen Recurrence": frozen_recurrence,
    "Cipher Cages": cipher_cages,
    "Two Half-Rounds": two_half_rounds,
    "Phase Mesh": phase_mesh,
    "Matching Vault": matching_vault,
    "Trellis Echo": trellis_echo,
    "Projection Calc": projection_calc,
    "State Echo": state_echo,
    "Threefold Budget": threefold_budget,
    "Ghost Instrument: Coupled Sensors": ghost_instrument_coupled_sensors,
    "Unglossed Register": unglossed_register,
    "State Bus": state_bus,
    "Overlapping Export": overlapping_export,
    "Unwritten Parities": unwritten_parities,
    "Coupled Placement": coupled_placement,
    "Differential Stream": differential_stream,
    "Feedback Cell": feedback_cell,
    "Sequence Alignment": sequence_alignment,
    "Network Projection": network_projection,
    "Reservoir Relay": reservoir_relay,
    "Sable Grammar: Fractured Dialects": sable_grammar_fractured_dialects,
    "Stripe Morgue": stripe_morgue,
    "Fractional Press": fractional_press,
    "Prism Matrix": prism_matrix,
    "Postfix Scriptorium": postfix_scriptorium,
    "Spectrum Card": spectrum_card,
    "Field of Mirrors": field_of_mirrors,
    "Balanced Severance": balanced_severance,
    "Subset Transcript": subset_transcript,
    "Reversible Loom": reversible_loom,
    "Carry Cipher": carry_cipher,
    "Fragmented Seating": fragmented_seating,
    "Latent Channel": latent_channel,
    "Column Cipher": column_cipher,
    "Congruence Matrix": congruence_matrix,
}


def decrypt(blobs, seq, previous):
    c = blobs[seq - 1]
    k = hashlib.shake_256(b"CR" + struct.pack(">I", seq) + previous.encode()).digest(len(c))
    return zlib.decompress(bytes(a ^ b for a, b in zip(c, k)))


def puzzles(rec):
    q, tlv = rec.find(b"SPEC"), []
    while q < len(rec):
        n = struct.unpack(">I", rec[q + 4 : q + 8])[0]
        tlv.append(rec[q + 8 : q + 8 + n])
        q += 8 + n
    for spec, data in zip(tlv[::2], tlv[1::2]):
        yield spec.decode().split("\n")[0], json.loads(data)


def main():
    sec = load(sys.argv[1] if len(sys.argv) > 1 else "Clockwork_Requiem2.cvm")
    key = recover_dispatch(sec)
    print("[+] dispatch", key)
    blobs, p, v = [], 0, sec[b"ARCV"]
    while p < len(v):
        n = struct.unpack(">I", v[p : p + 4])[0]
        blobs.append(v[p + 4 : p + 4 + n])
        p += 4 + n
    for seq in range(1, len(blobs)):
        answers = []
        for title, data in puzzles(decrypt(blobs, seq, key)):
            answers.append(SOLVERS[title](data))
            print(f"[{seq:02d}] {title}: {answers[-1][:48]}", flush=True)
        key = "\n".join(answers)
    print(decrypt(blobs, len(blobs), key).decode())


if __name__ == "__main__":
    main()
