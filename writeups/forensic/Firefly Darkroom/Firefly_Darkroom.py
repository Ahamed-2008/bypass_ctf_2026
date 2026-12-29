#!/usr/bin/env python3
"""Firefly Darkroom - full solver.

pip install numpy pillow ortools
python3 Firefly_Darkroom.py Firefly_Darkroom.bmp [-v]
"""

import base64, hashlib, hmac, html, io, itertools, json, random, re, struct, sys, zlib
from collections import Counter, defaultdict
from fractions import Fraction as Q
import numpy as np
from PIL import Image

VERBOSE = "-v" in sys.argv


def log(*a, **k):
    if VERBOSE:
        print(*a, **k)


# ---- layer 1: panels -> token -> inner BMP ----
def layer1(raw):
    off = struct.unpack("<I", raw[10:14])[0]
    w, h = struct.unpack("<ii", raw[18:26])
    end = off + (w * 3 + 3) // 4 * 4 * abs(h)
    t = raw[end:]
    assert t[:8] == b"SNTRAIL1"
    n = struct.unpack("<I", t[8:12])[0]
    j = json.loads(t[12 : 12 + n])
    c = t[12 + n :]
    A = np.asarray(Image.open(io.BytesIO(raw[:end])).convert("RGB")).astype(int)
    N = 23
    out = b""
    r, col = np.mgrid[:N, :N]
    for p in j["panels"]:
        k = p["panel"]
        R = A[:, 48 * k : 48 * k + 23]
        S = A[:, 48 * k + 25 : 48 * k + 48]
        best = []
        for f in (0, 1):
            for t in range(4):
                F = lambda M: np.rot90(M, t)[:, ::-1] if f else np.rot90(M, t)
                ir, ic = F(r), F(col)
                inv = {(ir[y, x], ic[y, x]): (y, x) for y in range(N) for x in range(N)}
                sh = [
                    ((a[2] - inv[a[0], a[1]][0]) % N, (a[3] - inv[a[0], a[1]][1]) % N)
                    for a in p["anchors"]
                ]
                s = max(set(sh), key=sh.count)
                best.append((sh.count(s), f, t, s))
        hits, f, t, s = max(best)
        assert hits == len(p["anchors"])
        M = np.roll(S, (-s[0], -s[1]), (0, 1))
        M = M[:, ::-1] if f else M
        M = np.rot90(M, -t)
        res = []
        for pm in itertools.permutations(range(3)):
            D = (M[:, :, pm] - R) % 256
            o = [int(np.bincount(D[:, :, i].ravel()).argmax()) for i in range(3)]
            res.append((sum(int((D[:, :, i] == o[i]).sum()) for i in range(3)), pm, o))
        m, pm, o = max(res)
        D = (M[:, :, pm] - R - np.array(o)) % 256
        v = [int(D[a, b, (a + b) % 3]) for a, b in p["readout_positions"]]
        assert set(v) <= {1, 255}
        log("panel", k, "flip", f, "rot", t, "shift", s, "perm", pm, "offset", o)
        out += int("".join("1" if x == 1 else "0" for x in v), 2).to_bytes(len(v) // 8, "big")
    token = out.hex()
    a = j["archive"]
    K = hashlib.sha256(token.encode()).digest()
    nonce = bytes.fromhex(a["nonce"])
    ks = b"".join(
        hmac.new(K, nonce + struct.pack(">I", i), hashlib.sha256).digest()
        for i in range(len(c) // 32 + 1)
    )
    d = zlib.decompress(bytes(x ^ y for x, y in zip(c, ks)))
    assert hashlib.sha256(d).hexdigest() == a["sha256"]
    print("[+] token", token)
    return d


# ---- layer 2: blue channel -> dispatch, packets ----
def layer2(d):
    A = np.asarray(Image.open(io.BytesIO(d)).convert("RGB")).astype(int)
    b = A[:, 128:, 2] != A[:, :128, 2]
    bits = ""
    t = d[54 + 256 * 128 * 3 :]
    assert t[:4] == b"BMF3"
    n = struct.unpack(">I", t[4:8])[0]
    ctl = json.loads(t[8 : 8 + n])
    p = 8 + n
    P = []
    for r in range(ctl["count"]):
        y = 4 + 6 * r
        bits += "".join(str(int(b[y, 3 + 5 * k]) ^ int(b[y, 1])) for k in range(24))
    m = int(bits, 2).to_bytes(len(bits) // 8, "big")
    assert zlib.crc32(m) == ctl["dispatch_crc"]
    while p + 4 <= len(t):
        l = struct.unpack(">I", t[p : p + 4])[0]
        P.append(t[p + 4 : p + 4 + l])
        p += 4 + l
    print("[+] dispatch", m.decode())
    return m, P


def decrypt(i, c, prev):
    k = hashlib.shake_256(b"SN" + struct.pack(">I", i) + prev).digest(len(c))
    return zlib.decompress(bytes(a ^ b for a, b in zip(c, k))).decode()


def parse(t):
    return [
        (
            re.search(r"<h2>(.*?)</h2>", a, re.S).group(1),
            html.unescape(re.search(r"<pre>(.*?)</pre>", a, re.S).group(1)),
            [
                json.loads(x)
                for x in re.findall(r'<script type="application/json">(.*?)</script>', a, re.S)
            ],
        )
        for a in re.findall(r"<article>(.*?)</article>", t, re.S)
    ]


# ---- layer 3: 18 records, each returns its two canonical answers ----
def stage1(D):
    """Fragmented Seating / Projection Calc"""
    from ortools.sat.python import cp_model

    j = D[0][2][0][0]["json"]
    N = j["names"]
    sols = []
    C = j["constraints"]

    def ok(p):
        for c in C:
            a, b = p[c["a"]], p[c["b"]]
            d = abs(a - b)
            k = c["kind"]
            v = c["value"]
            if (
                k == "before"
                and not a < b
                or k == "distance"
                and d != v
                or k == "parity"
                and d % 2 != v
                or k == "gap"
                and d < v
            ):
                return False
        return True

    log(set(c["kind"] for c in C))
    for q in itertools.permutations(range(10)):
        p = dict(zip(N, q))
        if ok(p):
            sols.append(",".join(sorted(N, key=p.get)))
    log(sols)
    j = D[1][2][0][0]["json"]
    M = cp_model.CpModel()
    g = [M.NewIntVar(0, j["max_cell"], "") for _ in range(36)]
    for r in range(6):
        M.Add(sum(g[r * 6 : r * 6 + 6]) == j["row_totals"][r])
        M.Add(sum(g[r::6]) == j["column_totals"][r])
    B = []
    for q in j["measurements"]:
        b = M.NewBoolVar("")
        B.append(b)
        M.Add(sum(a * x for a, x in zip(q["mask"], g)) == q["reading"]).OnlyEnforceIf(b.Not())
    log({k: v for k, v in j.items() if k not in ("measurements",)})
    M.Add(sum(B) <= 7)
    S = cp_model.CpSolver()
    S.parameters.max_time_in_seconds = 200
    s = S.Solve(M)
    log(S.StatusName(s))
    a2 = (
        "".join(str(S.Value(x)) for x in g)
        + "|"
        + ",".join(sorted(q["id"] for q, b in zip(j["measurements"], B) if S.Value(b)))
    )
    log(a2)
    log(len(D))
    return [sols[0], a2]


def stage2(D):
    """Calibration Film / Composite Register"""
    J = {x["name"]: x for x in D[0][2][0]}
    c = J["card.json"]["json"]
    f = base64.b64decode(J["film.ppm"]["base64"])
    px = f[-3 * c["width"] * c["height"] :]
    cal = {q["nibble"]: sorted(q["samples"])[1] for q in c["calibration"]}
    nib = []
    for r in range(c["height"]):
        R = [px[3 * (r * c["width"] + x)] for x in range(c["width"])]
        s = c["row_left_shifts"][r] % c["width"]
        R = R[-s:] + R[:-s] if s else R
        nib += [min(cal, key=lambda n: abs(cal[n] - v)) for v in R]
    b = bytes(nib[i] * 16 + nib[i + 1] for i in range(0, len(nib), 2))[: c["size"]]
    log(hashlib.sha256(b).hexdigest() == c["archive_sha256"], b)
    a1 = b[256:304].decode()
    j = D[1][2][0][0]["json"]
    p = 257
    pr = j["probes"]

    def solve(A, y):
        n = len(A)
        M = [list(r) + [v] for r, v in zip(A, y)]
        for i in range(n):
            k = next((k for k in range(i, n) if M[k][i] % p), None)
            if k is None:
                return None
            M[i], M[k] = M[k], M[i]
            v = pow(M[i][i], -1, p)
            M[i] = [x * v % p for x in M[i]]
            for k in range(n):
                if k != i and M[k][i]:
                    q = M[k][i]
                    M[k] = [(x - q * z) % p for x, z in zip(M[k], M[i])]
        return [r[-1] for r in M]

    rows = []
    for o in range(6):
        best = (0,)
        for _ in range(3000):
            s = random.sample(pr, 7)
            w = solve([x + [1] for x, y in s], [y[o] for x, y in s])
            if w is None:
                continue
            g = sum((sum(a * b for a, b in zip(w, x + [1])) - y[o]) % p == 0 for x, y in pr)
            if g > best[0]:
                best = (g, w)
            if g >= 25:
                break
        log(best)
        rows.append(best[1])
    out = []
    for t in j["target"]:
        out += solve([w[:6] for w in rows], [(v - w[6]) % p for v, w in zip(t, rows)])
    log(out)
    a2 = bytes(out).rstrip(b"\0").decode()
    log(a2, hashlib.sha256(a2.encode()).hexdigest() == j["answer_sha256"])
    return [a1, a2]


def stage3(D):
    """Unwritten Parities / Walking Survey"""
    j = D[0][2][0][0]["json"]
    # gauss
    unk = [i for i in range(169) if str(i) not in j["known"]]
    rows = []
    for q in j["parities"]:
        m = 0
        p = q["parity"]
        for c in q["cells"]:
            if c in unk:
                m ^= 1 << unk.index(c)
            else:
                p ^= j["known"][str(c)]
        rows.append(m | p << 63)
    n = len(unk)
    piv = {}
    for i in range(n):
        k = next((r for r in rows if r >> i & 1), None)
        if k is None:
            log("free", i)
            continue
        rows.remove(k)
        rows = [r ^ k if r >> i & 1 else r for r in rows]
        piv = {a: (b ^ k if b >> i & 1 else b) for a, b in piv.items()}
        piv[i] = k
    log(n, len(piv), set(rows))
    g = [0] * 169
    for k, x in j["known"].items():
        g[int(k)] = x
    for i, r in piv.items():
        g[unk[i]] = r >> 63 & 1
    a1 = "".join(map(str, g))
    log(zlib.crc32(a1.encode()) == j["checksum"])
    j = D[1][2][0][0]["json"]
    B = j["base"]
    H, W = len(B), len(B[0])
    d = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    for rot in range(4):
        for f in (1, -1):
            for y0 in range(H):
                for x0 in range(W):
                    x, y = x0, y0
                    bad = B[y][x] != j["observations"][0]
                    for mv, o in zip(j["moves"], j["observations"][1:]):
                        a, b = d[(f * mv + rot) % 4]
                        x += a
                        y += b
                        if not (0 <= x < W and 0 <= y < H):
                            bad = 99
                            break
                        bad += B[y][x] != o
                        if bad > 7:
                            break
                    if bad <= 7:
                        a2 = f"{x0},{y0}|{x},{y}"
                        t = hashlib.sha256(a2.encode()).hexdigest() == j["answer_sha256"]
                        log(bad, a2, t)
                        if t:
                            A2 = a2
    return [a1, A2]


def stage4(D):
    """Anonymous Scans / Overlapping Export"""
    j = D[0][2][0][0]["json"]
    G = j["global"]
    out = []
    for s in sorted(j["scans"], key=lambda s: s["id"]):
        P_ = s["points"]
        r = []
        for pm in itertools.permutations(range(3)):
            for sg in itertools.product((1, -1), repeat=3):
                c = Counter(tuple(g[i] - sg[i] * p[pm[i]] for i in range(3)) for g in G for p in P_)
                t, n = c.most_common(1)[0]
                r.append((n, pm, sg, t))
        r.sort(reverse=True)
        log(s["id"], r[:2])
        n, pm, sg, t = r[0]
        out.append(s["id"] + ":" + ",".join(map(str, pm + sg + t)))
    a1 = ";".join(out)
    j = D[1][2][0][0]["json"]
    for sgn in (1, -1):
        c = {}
        ok = True
        for st, rot, f in j["records"]:
            for i in range(16):
                k = (st + i) % 101
                v = f[(i - sgn * rot) % 16]
                if c.setdefault(k, v) != v:
                    ok = False
        if all(i in c for i in j["indices"]):
            a2 = ",".join(str(c[i]) for i in j["indices"])
            t = hashlib.sha256(a2.encode()).hexdigest() == j["answer_sha256"]
            log(ok, t, a2)
            if t:
                return [a1, a2]


def stage5(D):
    """Broken Datum / Network Projection"""
    J = {x["name"]: x["json"] for x in D[0][2][0]}
    cp = J["control-points.json"]
    sv = J["surveys.json"]
    T = {}
    bad = []
    for f in sorted({t["frame"] for t in cp["ties"]}):
        r = []
        ties = [t for t in cp["ties"] if t["frame"] == f]
        for pm in ((0, 1), (1, 0)):
            for sg in itertools.product((1, -1), repeat=2):
                for sc in cp["scales"]:
                    g = lambda t: tuple(
                        t["global"][i] - sc * sg[i] * t["local"][pm[i]] for i in (0, 1)
                    )
                    t0, n = Counter(map(g, ties)).most_common(1)[0]
                    r.append((n, pm, sg, sc, t0, [t["id"] for t in ties if g(t) != t0]))
        r.sort(reverse=True)
        log(f, r[:3])
        T[f] = r[0]
        bad += r[0][5]
    L = sv["limit"]
    cnt = np.zeros((2 * L + 1, 2 * L + 1), np.uint8)
    X, Y = np.meshgrid(np.arange(-L, L + 1), np.arange(-L, L + 1), indexing="ij")
    S = []
    for s in sv["stations"]:
        _, pm, sg, sc, t, _ = T[s["frame"]]
        g = [sc * sg[i] * s["local"][pm[i]] + t[i] for i in (0, 1)]
        S.append((s["id"], g, s["square_range"]))
        cnt += (X - g[0]) ** 2 + (Y - g[1]) ** 2 == s["square_range"]
    top = np.argsort(cnt.ravel())[-5:]
    log([(int(cnt.ravel()[i]), divmod(int(i), 2 * L + 1)) for i in top])
    c = np.argwhere(cnt == 19)
    log(c - L)
    x, y = (int(v) - L for v in c[0])
    br = sorted(i for i, g, q in S if (x - g[0]) ** 2 + (y - g[1]) ** 2 != q)
    a1 = f"{x},{y}|{','.join(sorted(bad))}|{','.join(br)}"
    j = D[1][2][0][0]["json"]
    pm = Counter(tuple(a.index(v) if v in a else -1 for v in b) for a, b in j["label_calibration"])
    log(pm.most_common(3))
    pm = pm.most_common(1)[0][0]
    A = np.array([q["probe"] for q in j["probe_tests"]])
    M = np.array([q["measured"] for q in j["probe_tests"]])
    rng = np.random.default_rng(0)
    n = 25
    adj = np.zeros((n, n), int)
    for k in range(n):
        b = 0
        for _ in range(20000):
            s = rng.choice(75, 25, replace=False)
            try:
                w = np.linalg.solve(A[s], M[s, k])
            except:
                continue
            w = np.rint(w)
            if ((w < 0) | (w > 1)).any():
                continue
            g = (A @ w == M[:, k]).sum()
            if g > b:
                b = g
                W = w
            if b >= 69:
                break
        log(b, end=" ")
        adj[pm[k]] = W
    log((adj == adj.T).all(), adj.trace())
    N = j["nodes"]
    a2 = (
        ",".join(f"{N[a]}>{N[b]}" for a in range(n) for b in range(a + 1, n) if adj[a, b])
        + "|"
        + ",".join(map(str, pm))
    )
    log(a1, a2, len(D))
    return [a1, a2]


def stage6(D):
    """Relative Datum / Rotated Bit Bus"""
    J = {x["name"]: x["json"] for x in D[0][2][0]}
    cp = J["relative-control.json"]
    sv = J["beacon-ranges.json"]
    T = {"F0": ((0, 1, 2), (1, 1, 1), 1, (0, 0, 0))}

    def ap(t, p):
        pm, sg, sc, o = t
        return tuple(sc * sg[i] * p[pm[i]] + o[i] for i in range(3))

    log(Counter((t["a"], t["b"]) for t in cp["ties"]))
    while len(T) < 5:
        for t in cp["ties"]:
            for a, b in (("a", "b"), ("b", "a")):
                if t[a] in T and t[b] not in T:
                    fa, fb = t[a], t[b]
                    pts = []
                    for u in cp["ties"]:
                        for x, y in (("a", "b"), ("b", "a")):
                            if u[x] == fa and u[y] == fb:
                                pts.append((ap(T[fa], u[x + "_local"]), u[y + "_local"]))
                    r = []
                    for pm in itertools.permutations(range(3)):
                        for sg in itertools.product((1, -1), repeat=3):
                            for sc in cp["scales"]:
                                o, n = Counter(
                                    tuple(g[i] - sc * sg[i] * l[pm[i]] for i in range(3))
                                    for g, l in pts
                                ).most_common(1)[0]
                                r.append((n, (pm, sg, sc, o)))
                    r.sort(reverse=True)
                    log(fa, fb, len(pts), r[:2])
                    T[fb] = r[0][1]
    bad = sorted(
        t["id"] for t in cp["ties"] if ap(T[t["a"]], t["a_local"]) != ap(T[t["b"]], t["b_local"])
    )
    log(bad, Counter(b[:2] for b in bad))
    S = [
        (s["id"], np.array(ap(T[s["frame"]], s["local"])), s["squared_range"])
        for s in sv["stations"]
    ]
    C = np.array([s[1] for s in S])
    Q = np.array([s[2] for s in S])
    rng = np.random.default_rng(1)
    F = Counter()
    for _ in range(30000):
        s = rng.choice(35, 4, replace=False)
        A = 2 * (C[s[1:]] - C[s[0]])
        b = (C[s[1:]] ** 2).sum(1) - (C[s[0]] ** 2).sum() - Q[s[1:]] + Q[s[0]]
        try:
            x = np.rint(np.linalg.solve(A, b)).astype(int)
        except:
            continue
        if abs(x).max() > 10**6:
            continue
        n = int((((C - x) ** 2).sum(1) == Q).sum())
        if n >= 5:
            F[tuple(map(int, x)), n] += 1
    log(F)
    x = next(k[0] for k in F if k[1] == 17 and max(map(abs, k[0])) <= 1500)
    br = sorted(s[0] for s in S if ((s[1] - np.array(x)) ** 2).sum() != s[2])
    a1 = ",".join(map(str, x)) + "|" + ",".join(bad) + "|" + ",".join(br)
    log(a1)
    j = D[1][2][0][0]["json"]
    src = []
    for o in range(32):
        r = []
        for i in range(32):
            for m in (0, 1):
                r.append((sum(((y >> o) & 1) == ((x >> i & 1) ^ m) for x, y in j["probes"]), i, m))
        r.sort(reverse=True)
        src.append(r[0])
        assert r[1][0] < 55
    log([s[0] for s in src])
    a2 = (
        b"".join(
            sum(((t >> o & 1) ^ m) << i for o, (n, i, m) in enumerate(src)).to_bytes(4, "little")
            for t in j["target"]
        )
        .rstrip(b"\0")
        .decode()
    )
    log(a2, hashlib.sha256(a2.encode()).hexdigest() == j["answer_sha256"])
    return [a1, a2]


def stage7(D):
    """Mosaic of Salt / Shifted Scanlines"""
    J = D[0][2][0]
    card = J[0]["json"]
    ids = []
    E = []
    for x in J[1:]:
        d = base64.b64decode(x["base64"])
        w = np.frombuffer(d[-24 * 24 * 3 :], np.uint8).reshape(24, 24, 3).astype(int)
        ids.append(x["name"][6:-4])
        e = []
        for k in range(4):
            r = np.rot90(w, -k)
            e.append(
                [r[0, 1:23], r[1:23, 23], r[23, 1:23][::-1], r[1:23, 0][::-1]]
            )  # clockwise T R B L
        E.append(e)
    n = 49
    st = [(t, k) for t in range(n) for k in range(4)]
    dark = np.array([[E[t][k][s].max() <= 6 for s in range(4)] for t, k in st])
    T = np.array([[E[t][k][s] for s in range(4)] for t, k in st])
    Hc = np.array([np.abs(T[:, 3] - T[i, 1][::-1]).sum((1, 2)) for i in range(196)])
    Vc = np.array([np.abs(T[:, 0] - T[i, 2][::-1]).sum((1, 2)) for i in range(196)])
    th = card["threshold"]
    Hk = (Hc <= th) & ~dark[:, 1][:, None] & ~dark[:, 3][None]
    Vk = (Vc <= th) & ~dark[:, 2][:, None] & ~dark[:, 0][None]
    log(Hk.sum(1).mean(), dark.sum() / 4)
    tile = np.array([t for t, k in st])
    sols = []

    def go(p, pl, free):
        if p == 49:
            sols.append(list(pl))
            return
        r, c = divmod(p, 7)
        m = free.copy()
        for s, b in ((0, r == 0), (1, c == 6), (2, r == 6), (3, c == 0)):
            m &= dark[:, s] == b
        if p == 0:
            m &= tile == ids.index(card["anchor"])
        if c:
            m &= Hk[pl[-1]]
        if r:
            m &= Vk[pl[p - 7]]
        for i in np.flatnonzero(m):
            go(p + 1, pl + [i], free & (tile != tile[i]))
            if len(sols) > 5:
                return

    go(0, [], np.ones(196, bool))
    log(len(sols))
    a1 = ",".join(f"{ids[st[i][0]]}:{st[i][1]}" for i in sols[0])
    log(a1)
    j = D[1][2][0][0]["json"]
    out = ""
    for a, b, c in j["scans"]:
        r = []
        for q in (b, c):
            for s in range(32):
                r.append((sum(u == v for u, v in zip(a[s + 1 :] + a[: s + 1], q)), s))
        r.sort(reverse=True)
        out += j["alphabet"][r[0][1]]
    log(out, hashlib.sha256(out.encode()).hexdigest() == j["answer_sha256"])
    return [a1, out]


def stage8(D):
    """Interference Spectrum / Scarred Inscription"""
    from ortools.sat.python import cp_model

    j = D[0][2][0][0]["json"]
    n = len(j["costs"])
    M = cp_model.CpModel()
    b = [[M.NewBoolVar("") for _ in range(4)] for _ in range(n)]
    for v in b:
        M.AddExactlyOne(v)
    for u, v in j["edges"]:
        for c in range(4):
            M.AddBoolOr([b[u][c].Not(), b[v][c].Not()])
    cost = sum(j["costs"][i][c] * b[i][c] for i in range(n) for c in range(4))
    S = cp_model.CpSolver()
    M.Minimize(cost)
    assert S.Solve(M) == cp_model.OPTIMAL
    o = int(S.ObjectiveValue())
    M.Add(cost == o)
    s = ""
    for i in range(n):
        M.Minimize(sum(c * b[i][c] for c in range(4)))
        assert S.Solve(M) == cp_model.OPTIMAL
        v = int(S.ObjectiveValue())
        M.Add(b[i][v] == 1)
        s += str(v)
    a1 = f"{o}|{s}"
    log(a1)
    j = D[1][2][0][0]["json"]
    A = j["alphabet"]
    L = j["original_length"]

    def dist(a, b):
        p = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            q = [i]
            for k, y in enumerate(b, 1):
                q.append(min(p[k] + 1, q[-1] + 1, p[k - 1] + (x != y)))
            p = q
        return p[-1]

    res = {}
    for r in j["records"]:
        c = max(r["copies"], key=len)
        base = (
            {c[:i] + c[i + 1 :] for i in range(len(c))}
            if len(c) == L + 1
            else {c[:i] + x + c[i:] for i in range(L) for x in A}
        )
        f = set()
        for w in base:
            for i in range(L):
                for x in A:
                    z = w[:i] + x + w[i + 1 :]
                    if zlib.crc32(z.encode()) == r["crc32"] and all(
                        dist(z, q) <= 2 for q in r["copies"]
                    ):
                        f.add(z)
        log(r["index"], f)
        res[r["index"]] = f.pop()
    return [a1, "".join(res[k] for k in sorted(res))]


def stage9(D):
    """Matching Vault / Anonymous Landmarks"""
    J = {x["name"]: x["json"] for x in D[0][2][0]}
    L = J["left-register.json"]["records"]
    R = J["right-register.json"]
    T = []
    for o in range(5):
        r = []
        for i in range(5):
            for s in (1, -1):
                t, n = Counter(b[o] - s * a[i] for a, b in R["calibration"]).most_common(1)[0]
                r.append((n, i, s, t))
        r.sort(reverse=True)
        T.append(r[0])
        log(r[:2])
    out = []
    for l in L:
        v = [s * l["signature"][i] + t for n, i, s, t in T]
        m = [(sum(x == y for x, y in zip(v, r["signature"])), r["id"]) for r in R["records"]]
        m.sort(reverse=True)
        assert m[0][0] >= 4 > m[1][0], m[:3]
        out.append(l["id"] + ":" + m[0][1])
    a1 = ",".join(sorted(out))
    log(a1)
    j = D[1][2][0][0]["json"]
    best = (0,)
    for sw in (0, 1):
        for sx in (1, -1):
            for sy in (1, -1):
                for k in (2, 3, 4, 5):
                    q = [
                        (
                            b[0],
                            *(
                                k * z
                                for z in ((sx * b[2], sy * b[1]) if sw else (sx * b[1], sy * b[2]))
                            ),
                        )
                        for b in j["base"]
                    ]
                    ((t, n),) = Counter(
                        (p[0] - x, p[1] - y) for p in j["plate"] for _, x, y in q
                    ).most_common(1)
                    if n > best[0]:
                        pl = {tuple(p) for p in j["plate"]}
                        best = (
                            n,
                            ",".join(sorted(i for i, x, y in q if (x + t[0], y + t[1]) in pl)),
                        )
    log(best, hashlib.sha256(best[1].encode()).hexdigest() == j["answer_sha256"])
    return [a1, best[1]]


def stage10(D):
    """Serpentine Film / Glass Orchard"""
    j = D[0][2][0][0]["json"]
    g = []
    for y, r, m in sorted(j["rows"]):
        r = [v ^ m ^ 17 for v in r]
        g += r[::-1] if y % 2 else r
    a1 = "".join(j["alphabet"][g[i] % 32] for i in j["indices"])
    log(a1, hashlib.sha256(a1.encode()).hexdigest() == j["answer_sha256"])
    J = {x["name"]: x for x in D[1][2][0]}
    card = next(x["json"] for x in D[1][2][0] if "json" in x)
    fid = next(v for k, v in card.items() if "fid" in k.lower() or "color" in k.lower())
    log(fid)
    if isinstance(fid, dict):
        fid = list(fid.values())
    fr = {}
    for p in range(4):
        im = [
            np.asarray(
                Image.open(io.BytesIO(base64.b64decode(J[f"plate-{p}-{t}.bmp"]["base64"]))).convert(
                    "RGB"
                )
            )[:, :, ::-1].astype(int)
            for t in ("exposed", "reference")
        ]
        X = im[0] ^ im[1]
        H, W = X.shape[:2]
        pts = [[tuple(map(int, q[::-1])) for q in np.argwhere((im[1] == c).all(2))] for c in fid]
        log(p, [len(q) for q in pts])
        for o, a, b in itertools.product(*pts):
            u = (a[0] - o[0], a[1] - o[1])
            v = (b[0] - o[0], b[1] - o[1])
            if (
                u[0] * v[0] + u[1] * v[1]
                or sum(map(abs, u)) != sum(map(abs, v))
                or 0 not in u
                or u == (0, 0)
            ):
                continue
            for c in range(3):
                bits = ""
                for y in range(1, 16):
                    for x in range(1, 16):
                        px, py = o[0] + x * u[0] + y * v[0], o[1] + x * u[1] + y * v[1]
                        if not (0 <= px < W and 0 <= py < H):
                            break
                        bits += str(X[py, px, (x + 2 * y + c) % 3] & 1)
                if len(bits) < 208:
                    continue
                for bo in (0,):
                    f = int(bits[:208], 2).to_bytes(26, "big")
                    if zlib.crc32(f[:22]) == int.from_bytes(f[22:], "big"):
                        log(p, o, u, v, c, f)
                        fr.setdefault(f[0], []).append(f[2:22])
    crcs = [v for v in card.values() if isinstance(v, int)]
    for q in itertools.product(*(fr.get(i, []) for i in range(3))):
        m = b"".join(q)
        log(m, zlib.crc32(m), crcs)
        if zlib.crc32(m) in crcs:
            return [a1, m.decode()]


def stage11(D):
    """Interaction Ghost / Sequence Alignment"""
    j = D[0][2][0][0]["json"]
    F = np.array([r["features"] for r in j["rows"]], float)
    y = np.array([r["output"] for r in j["rows"]])
    n = len(y)
    rng = np.random.default_rng(0)
    B = {}
    for a, b in itertools.combinations(range(6), 2):
        A = np.c_[np.ones(n), F, F[:, a] * F[:, b]]
        best = 0
        for _ in range(40):
            ix = np.array([rng.choice(n, 8, replace=False) for _ in range(100)])
            try:
                w = np.linalg.solve(A[ix], y[ix][:, :, None])[:, :, 0]
            except:
                continue
            w = np.rint(w)
            ok = (abs(w) <= j["bound"]).all(1)
            c = (w @ A.T == y).sum(1) * ok
            i = c.argmax()
            if c[i] > best:
                best = c[i]
                B[a, b] = (
                    int(best),
                    w[i].astype(int).tolist(),
                    [r["id"] for r, g in zip(j["rows"], w[i] @ A.T == y) if not g],
                )
    r = sorted(((v, k) for k, v in B.items()), reverse=True)
    log([(v[0], k) for v, k in r[:4]])
    v, k = r[0]
    a1 = f"{k[0]},{k[1]}|{','.join(map(str,v[1]))}|{','.join(sorted(v[2]))}"
    log(a1)
    j = D[1][2][0][0]["json"]
    a, b = j["first"], j["second"]
    S, De, I = j["substitution"], j["deletion"], j["insertion"]
    n, m = len(a), len(b)
    C = [[10**9] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for k in range(m, -1, -1):
            if i == n and k == m:
                C[i][k] = 0
                continue
            o = []
            if i < n:
                o.append(De[a[i]] + C[i + 1][k])
            if k < m:
                o.append(I[b[k]] + C[i][k + 1])
            if i < n and k < m:
                o.append(S[a[i]][b[k]] + C[i + 1][k + 1])
            C[i][k] = min(o)
    i = k = 0
    s = ""
    while i < n or k < m:
        if i < n and De[a[i]] + C[i + 1][k] == C[i][k]:
            s += "D"
            i += 1
        elif k < m and I[b[k]] + C[i][k + 1] == C[i][k]:
            s += "I"
            k += 1
        else:
            s += "M"
            i += 1
            k += 1
    return [a1, f"{C[0][0]}|{s}"]


def stage12(D):
    """Trajectory Forge / Circular Multiplication"""
    j = D[0][2][0][0]["json"]
    F = sorted(j["frames"], key=lambda f: f["tick"])
    x0, y0 = j["anchored_position"]
    G = [(f["tick"], {tuple(p) for p in f["points"]}) for f in F]
    log([k for k in j])
    sol = []

    def pos(p, t):
        vx, vy, ax, ay = p
        return (x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2)

    R = range(-20, 21)
    Q = range(-3, 4)
    for p in itertools.product(R, R, Q, Q):
        if all(pos(p, t) in s for t, s in G):
            sol.append(p)
    log(sol)
    p = sol[0]
    a1 = f"{x0},{y0},{','.join(map(str,p))}|" + ";".join("%d,%d" % pos(p, t) for t, _ in G)
    log(a1)
    j = D[1][2][0][0]["json"]
    p = 257
    n = 17

    def solve(A, Y):
        M = [list(r) + [v] for r, v in zip(A, Y)]
        for i in range(n):
            k = next((k for k in range(i, n) if M[k][i] % p), None)
            if k is None:
                return None
            M[i], M[k] = M[k], M[i]
            v = pow(M[i][i], -1, p)
            M[i] = [x * v % p for x in M[i]]
            for k in range(n):
                if k != i and M[k][i]:
                    q = M[k][i]
                    M[k] = [(x - q * z) % p for x, z in zip(M[k], M[i])]
        return [r[-1] for r in M]

    circ = lambda x: [[x[(i - k) % n] for k in range(n)] for i in range(n)]
    c = Counter(tuple(solve(circ(x), y) or ()) for x, y in j["probes"])
    log(c.most_common(2))
    k = list(c.most_common(1)[0][0])
    o = sum((solve(circ(k), t) for t in j["target"]), [])
    log(o)
    a2 = bytes(o).rstrip(b"\0").decode()
    log(a2, hashlib.sha256(a2.encode()).hexdigest() == j["answer_sha256"])
    return [a1, a2]


def stage13(D):
    """Cold Constellation / Binary Lattice"""
    J = {x["name"]: x["json"] for x in D[0][2][0]}
    cat = {s[0]: s[1] + 1j * s[2] for s in J["catalog.json"]["stars"]}
    pl = J["plate.json"]
    C = np.array(list(cat.values()))
    N = list(cat)
    Z = np.array([a + 1j * b for a, b in pl["fiducials"]])
    O = np.array([a + 1j * b for a, b in pl["detected_stars"]])
    cd = pl["possible_fiducial_ids"]
    lo, hi = pl["scale_bounds"]
    tol = pl["matching_tolerance"]
    H = []
    for rf in (0, 1):
        f = np.conj if rf else (lambda x: x)
        K = f(np.array([cat[i] for i in cd]))
        A = f(C)
        for i in range(60):
            for k in range(60):
                if i == k:
                    continue
                m = (Z[1] - Z[0]) / (K[k] - K[i])
                if not lo * 0.98 <= abs(m) <= hi * 1.02:
                    continue
                t = Z[0] - m * K[i]
                d = abs(m * K + t - Z[:, None])
                g = d.argmin(1)
                if d.min(1).max() > 25 or len(set(g)) < 5:
                    continue
                src = K[g]
                dst = Z
                for _ in range(8):
                    M = np.c_[src, np.ones(len(src))]
                    m, t = np.linalg.lstsq(M, dst, rcond=None)[0]
                    e = abs(m * A + t - O[:, None])
                    w = e.argmin(1)
                    ok = e.min(1) <= tol
                    src = np.r_[K[g], A[w[ok]]]
                    dst = np.r_[Z, O[ok]]
                H.append(
                    (
                        int(ok.sum()),
                        float(abs(m * K[g] + t - Z).max()),
                        abs(m),
                        rf,
                        sorted(cd[x] for x in g),
                        sorted({N[x] for x in w[ok]}),
                        round(float(e.min(1)[ok].max()), 2),
                        np.sort(e.min(1))[40:46].round(1),
                    )
                )
    H.sort(key=lambda h: -h[0])
    for h in H[:4]:
        log(h)
    h = H[0]
    log(len(h[5]))
    a1 = ",".join(h[5]) + "|" + ",".join(h[4])
    j = D[1][2][0][0]["json"]
    T = [(a | 1 << 20, b) for a, b in j["traces"]]
    random.seed(1)

    def solve(rows, n):
        rows = rows[:]
        pv = {}
        for v in rows:
            for b, r in pv.items():
                if v[0] >> b & 1:
                    v = (v[0] ^ r[0], v[1] ^ r[1])
            if v[0] == 0:
                continue
            b = v[0].bit_length() - 1
            for q in pv:
                if pv[q][0] >> b & 1:
                    pv[q] = (pv[q][0] ^ v[0], pv[q][1] ^ v[1])
            pv[b] = v
        return sum(1 << b for b in pv if pv[b][1]) if len(pv) == n else None

    ms = []
    for o in range(20):
        for _ in range(100000):
            w = solve([(a, b >> o & 1) for a, b in random.sample(T, 23)], 21)
            if w is None:
                continue
            g = sum(bin(a & w).count("1") % 2 == (b >> o & 1) for a, b in T)
            if g >= 86:
                break
        log(g, end=" ")
        ms.append(w)
    r = []
    for c in j["capture"]:
        r.append(
            "%05x" % solve([(w & 0xFFFFF, (c >> o & 1) ^ (w >> 20)) for o, w in enumerate(ms)], 20)
        )
    a2 = ",".join(r)
    log(a2)
    return [a1, a2]


def stage14(D):
    """Phase Mesh / Three-Plane Watermark"""
    j = D[0][2][0][0]["json"]
    p = j["modulus"]
    d = defaultdict(dict)
    for r in j["readings"]:
        d[r["a"]][r["b"]] = r["delta"]
        d[r["b"]][r["a"]] = -r["delta"] % p
    a0, v0 = j["anchor"]
    ph = {a0: v0}
    N = j["nodes"]
    for n in N:
        if n == a0:
            continue
        c = Counter(
            (v0 + d[a0][n]) % p if k == n else (v0 + d[a0][k] + d[k][n]) % p for k in N if k != a0
        )
        ph[n] = c.most_common(1)[0][0]
    for _ in range(10):
        for n in N:
            if n != a0:
                ph[n] = Counter((ph[k] + d[k][n]) % p for k in N if k != n).most_common(1)[0][0]
    bad = sorted(r["id"] for r in j["readings"] if (ph[r["b"]] - ph[r["a"]] - r["delta"]) % p)
    log(len(bad), j["faults"])
    a1 = ",".join(str(ph[n]) for n in N) + "|" + ",".join(bad)
    j = D[1][2][0][0]["json"]
    b = base64.b64decode(j["rgb"])
    for sw in (0, 1):
        s = ""
        for f in j["fiducials"]:
            x, y = f[::-1] if sw else f
            o = 3 * (y * 32 + x)
            s += str((b[o] ^ b[o + 1] ^ b[o + 2]) & 1)
        a2 = int(s, 2).to_bytes(48, "big").decode("latin1")
        t = hashlib.sha256(a2.encode()).hexdigest() == j["answer_sha256"]
        log(a2, t)
        if t:
            return [a1, a2]


def stage15(D):
    """Perspective Survey / Hidden Dendrite"""
    j = D[0][2][0][0]["json"]
    P = [(x, y, Q(u), Q(v)) for x, y, u, v in j["control"]]

    def solve(M):
        n = len(M)
        M = [list(map(Q, r)) for r in M]
        for i in range(n):
            k = next((k for k in range(i, n) if M[k][i]), None)
            if k is None:
                return None
            M[i], M[k] = M[k], M[i]
            v = M[i][i]
            M[i] = [x / v for x in M[i]]
            for k in range(n):
                if k != i and M[k][i]:
                    q = M[k][i]
                    M[k] = [x - q * z for x, z in zip(M[k], M[i])]
        return [r[-1] for r in M]

    def ap(h, x, y):
        w = h[6] * x + h[7] * y + 101
        return w and ((h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w)

    random.seed(0)
    best = (0,)
    for _ in range(500):
        R = []
        for x, y, u, v in random.sample(P, 4):
            R += [
                [x, y, 1, 0, 0, 0, -u * x, -u * y, 101 * u],
                [0, 0, 0, x, y, 1, -v * x, -v * y, 101 * v],
            ]
        h = solve(R)
        if h is None:
            continue
        g = sum(ap(h, x, y) == (u, v) for x, y, u, v in P)
        if g > best[0]:
            best = (g, h)
    log(best[0], list(map(str, best[1])))
    t = tuple(map(Q, j["photograph"]))
    a1 = None
    for x in range(1, 12):
        for y in range(1, 12):
            if ap(best[1], x, y) == t:
                a1 = f"{x},{y}"
    log(a1, hashlib.sha256(a1.encode()).hexdigest() == j["answer_sha256"])
    j = D[1][2][0][0]["json"]
    d = defaultdict(list)
    for a, b, h in j["replicates"]:
        d[tuple(sorted((a, b)))].append(h)
    m = {k: Counter(v).most_common(1)[0] for k, v in d.items()}
    log(len(d), Counter(v[1] for v in m.values()))
    cl = {l: frozenset([l]) for l in j["leaves"]}
    out = []
    for h in sorted({v[0] for v in m.values()}):
        ps = [k for k, v in m.items() if v[0] == h]
        a, b = ps[0]
        A, B = cl[a], cl[b]
        assert A != B and len(ps) == len(A) * len(B)
        for l in A | B:
            cl[l] = A | B
        out.append(f"{h}:{','.join(sorted(A|B))}")
    log(len(out))
    return [a1, ";".join(out)]


def stage16(D):
    """Sheared Codebook / Stripe Morgue"""
    J = {x["name"]: x["json"] for x in D[0][2][0]}
    c = J["capture.json"]
    t = J["codebook-calibration.json"]

    def enc(n):
        a, b, cc, d = [n >> i & 1 for i in (3, 2, 1, 0)]
        return [a ^ b ^ d, a ^ cc ^ d, a, b ^ cc ^ d, b, cc, d]

    pm = []
    po = []
    for o in range(7):
        r = sorted(
            (
                (sum(w[o] == enc(n)[i] ^ m for n, w in t["training"]), i, m)
                for i in range(7)
                for m in (0, 1)
            ),
            reverse=True,
        )
        log(r[:2], end=" ")
        pm.append(r[0][1])
        po.append(r[0][2])
    W = c["word_count"]
    tag = {x["tag"]: x["actual_plane"] for x in t["plane_tags"]}
    pl = {tag[g]: c["bits"][i * W : i * W + W] for i, g in enumerate(c["planes"])}
    nb = []
    for w in range(W):
        v = [0] * 7
        for o in range(7):
            v[pm[o]] = int(pl[o][w]) ^ po[o]
        e = [(sum(a != b for a, b in zip(enc(n), v)), n) for n in range(16)]
        nb.append(min(e)[1])
    b = bytes(nb[i] * 16 + nb[i + 1] for i in range(0, W, 2))
    log(sorted(pm), b, zlib.crc32(b[:-4]) == int.from_bytes(b[-4:], "big"))
    a1 = b[:-4].decode() + "|" + ",".join(map(str, pm)) + "|" + "".join(map(str, po))
    p = 257
    g = defaultdict(list)
    for x in D[1][2][0]:
        if "base64" in x:
            q = base64.b64decode(x["base64"])
            g[q[:10]].append((x["name"][7:-4], q[10], struct.unpack(">20H", q[11:51])))
    log(Counter(map(len, g.values())))

    def interp(pts, k=8):
        M = [[pow(x, i, p) for i in range(k)] + list(y) for _, x, y in pts]
        for i in range(k):
            s = next(s for s in range(i, k) if M[s][i])
            M[i], M[s] = M[s], M[i]
            v = pow(M[i][i], -1, p)
            M[i] = [z * v % p for z in M[i]]
            for s in range(k):
                if s != i and M[s][i]:
                    q = M[s][i]
                    M[s] = [(a - q * b) % p for a, b in zip(M[s], M[i])]
        return [r[k:] for r in M]

    ch = {}
    bad = []
    for G, s in g.items():
        for comb in itertools.combinations(s, 8):
            cf = interp(comb)
            br = [
                i
                for i, x, y in s
                if any(
                    sum(cf[k][z] * pow(x, k, p) for k in range(8)) % p != y[z] for z in range(20)
                )
            ]
            if len(br) == 2:
                if max(map(max, cf)) > 255:
                    continue
                f = bytes(sum(cf, []))
                n = f[1]
                assert zlib.crc32(f[: 2 + n]) == int.from_bytes(f[2 + n : 6 + n], "big")
                ch[f[0]] = f[2 : 2 + n]
                bad += br
                break
        else:
            log("fail", G)
    log(sorted(ch))
    return [a1, b"".join(ch[k] for k in sorted(ch)).decode() + "|" + ",".join(sorted(bad))]


def stage17(D):
    """Coupled Placement / Transposed Bitplanes"""
    j = D[0][2][0][0]["json"]
    d, P, I = j["distance"], j["placement"], j["interaction"]
    n = 11
    order = sorted(range(n), key=lambda i: sum(v is not None for v in P[i]))
    best = [10**9, []]
    mn = [min(v for v in P[i] if v is not None) for i in order]
    suf = [sum(mn[k:]) for k in range(n + 1)]
    pos = {}

    def go(k, c, used):
        if c + suf[k] > best[0]:
            return
        if k == n:
            a = [pos[i] for i in range(n)]
            if c < best[0]:
                best[0] = c
                best[1] = [a]
            else:
                best[1].append(a)
            return
        i = order[k]
        o = []
        for s in range(n):
            if P[i][s] is None or used >> s & 1:
                continue
            o.append((c + P[i][s] + sum(I[i][q] * d[s][pos[q]] for q in order[:k]), s))
        for v, s in sorted(o):
            pos[i] = s
            go(k + 1, v, used | 1 << s)

    go(0, 0, 0)
    log(best)
    a1 = ",".join(map(str, best[1][0])) + f"|{best[0]}"
    J = {x["name"]: x for x in D[1][2][0]}
    c = J["card.json"]["json"]
    m = []
    for k in range(8):
        r = sorted(
            (
                (sum((b >> k & 1) == (a >> i & 1) ^ q for a, b in c["samples"]), i, q)
                for i in range(8)
                for q in (0, 1)
            ),
            reverse=True,
        )
        m.append(r[0])
        log(r[0], r[1][0], end=" ")
    pl = []
    for k in range(8):
        b = base64.b64decode(J[f"planes/{k}.rle"]["base64"])
        s = []
        for o in range(0, len(b), 5):
            s += [b[o]] * struct.unpack("<I", b[o + 1 : o + 5])[0]
        pl.append(s)
    log([len(s) for s in pl])
    for rev in (0, 1):
        Q = pl[::-1] if rev else pl
        o = bytes(sum((Q[k][z] ^ m[k][2]) << m[k][1] for k in range(8)) for z in range(c["size"]))
        if hashlib.sha256(o).hexdigest() == c["archive_sha256"]:
            return [a1, o[256:304].decode()]


def stage18(D):
    """Polyform Foundry / Fracture Plane"""
    j = D[0][2][0][0]["json"]
    W, H = j["width"], j["height"]
    holes = {tuple(c) for c in j["holes"]}
    cells = {(x, y) for x in range(W) for y in range(H)} - holes
    log(len(cells), sum(map(len, j["pieces"].values())))
    opts = {}
    for i, s in j["pieces"].items():
        a = tuple(j["anchors"][i])
        S = set()
        for f in (1, -1):
            for k in range(4):
                q = [(x * f, y) for x, y in s]
                for _ in range(k):
                    q = [(-y, x) for x, y in q]
                for c in q:
                    t = frozenset((x + a[0] - c[0], y + a[1] - c[1]) for x, y in q)
                    if t <= cells and not any(
                        tuple(b) in t for z, b in j["anchors"].items() if z != i
                    ):
                        S.add(t)
        opts[i] = list(S)
    log({k: len(v) for k, v in opts.items()})
    sols = []

    def go(rem, o, sol):
        if not o:
            if not rem:
                sols.append(dict(sol))
            return
        c = min(rem, key=lambda c: sum(c in t for v in o.values() for t in v)) if rem else None
        if c is None:
            return
        for i, v in o.items():
            for t in v:
                if c in t:
                    sol[i] = t
                    go(
                        rem - t,
                        {k: [u for u in w if not u & t] for k, w in o.items() if k != i},
                        sol,
                    )
                    del sol[i]

    go(cells, opts, {})
    log(len(sols))
    a1 = "|".join(
        i + ":" + ",".join(f"{x}.{y}" for x, y in sorted(sols[0][i], key=lambda c: c[::-1]))
        for i in sorted(sols[0])
    )
    log(a1)
    j = D[1][2][0][0]["json"]
    n = j["vertices"]
    w = j["diagonal_cost"]
    F = {}
    for L in range(1, n):
        for a in range(n - L):
            b = a + L
            if L == 1:
                F[a, b] = (0, ())
                continue
            r = min(
                (F[a, k][0] + F[k, b][0], tuple(sorted(F[a, k][1] + F[k, b][1])))
                for k in range(a + 1, b)
            )
            if L < n - 1:
                r = (r[0] + w[a][b], tuple(sorted(r[1] + ((a, b),))))
            F[a, b] = r
    r = F[0, n - 1]
    log(len(r[1]))
    return [a1, f"{r[0]}|" + ",".join(f"{a}-{b}" for a, b in r[1])]


STAGES = [
    stage1,
    stage2,
    stage3,
    stage4,
    stage5,
    stage6,
    stage7,
    stage8,
    stage9,
    stage10,
    stage11,
    stage12,
    stage13,
    stage14,
    stage15,
    stage16,
    stage17,
    stage18,
]


def main():
    sys.setrecursionlimit(5000)
    path = next((a for a in sys.argv[1:] if not a.startswith("-")), "Firefly_Darkroom.bmp")
    prev, P = layer2(layer1(open(path, "rb").read()))
    for i, (f, c) in enumerate(zip(STAGES, P), 1):
        prev = "\n".join(f(parse(decrypt(i, c, prev)))).encode()
        decrypt(i + 1, P[i], prev)  # inflates only if both answers are right
        print(f"[+] record {i:02d} ok - {f.__doc__}", flush=True)
    print("[+] FLAG:", decrypt(19, P[18], prev))


if __name__ == "__main__":
    main()
