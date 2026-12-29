import base64
import collections
import functools
import hashlib
import heapq
import itertools
import json
import math
import random
import struct
import sys
import time
import zlib
from fractions import Fraction as Fr

import numpy as np
from ortools.sat.python import cp_model

sys.setrecursionlimit(100000)
SECTOR = 512


def read_sectors(path):
    data = open(path, "rb").read()
    return [data[i : i + SECTOR] for i in range(0, len(data), SECTOR)]


def recover_dispatch(sectors):
    tail = sectors[0][6:38]
    offsets = {0: collections.Counter(), 1: collections.Counter()}
    links = {}
    fragments = {0: [], 1: []}
    for s in sectors:
        if s[:4] == b"CLK2":
            medium, reference, local = struct.unpack(">BII", s[4:13])
            offsets[medium][local - reference] += 1
        elif s[:4] == b"HIX2":
            seq, tick = struct.unpack(">HI", s[4:10])
            links[s[50:82]] = (seq, tick, s[10:18], s[18:50])
        elif s[:4] == b"PLF2":
            medium, local = struct.unpack(">BI", s[4:9])
            if zlib.crc32(s[:25]) == struct.unpack(">I", s[25:29])[0]:
                fragments[medium].append((local, s[9:25]))
    drift = {m: c.most_common(1)[0][0] for m, c in offsets.items()}

    chain = []
    digest = tail
    while digest in links:
        chain.append((digest, *links[digest]))
        digest = links[digest][3]
    chain.reverse()

    parts = {}
    for digest, seq, tick, record_id, prev in chain:
        near = {
            m: [f for local, f in fragments[m] if abs(local - tick - drift[m]) < 60] for m in (0, 1)
        }
        for a, b in itertools.product(near[0], near[1]):
            payload = bytes(x ^ y for x, y in zip(a + b, prev))
            body = struct.pack(">HI", seq, tick) + record_id + prev + payload
            if hashlib.sha256(body).digest() == digest:
                break
        else:
            raise ValueError(f"no fragment pair for sequence {seq}")
        if payload[:1] == b"D":
            parts[payload[1]] = payload[3 : 3 + payload[2]]
    key = zlib.decompress(b"".join(parts[i] for i in sorted(parts))).decode()
    return key, drift, len(chain)


def collect_objects(sectors):
    objects = collections.defaultdict(dict)
    totals = {}
    for s in sectors:
        if s[:4] != b"PLX4":
            continue
        obj, index, total, size = struct.unpack(">4H", s[4:12])
        end = 12 + size
        if end + 4 > SECTOR or zlib.crc32(s[:end]) != struct.unpack(">I", s[end : end + 4])[0]:
            continue
        objects[obj][index] = s[12:end]
        totals[obj] = total
    return {o: b"".join(objects[o][i] for i in range(totals[o])) for o in totals}


def open_layer(number, blob, key):
    stream = hashlib.shake_256(b"PI" + struct.pack(">I", number) + key.encode())
    return zlib.decompress(bytes(a ^ b for a, b in zip(blob, stream.digest(len(blob)))))


def parse_layer(raw):
    records = []
    o = 4
    while o < len(raw):
        header_len, count = struct.unpack(">II", raw[o : o + 8])
        o += 8
        header = json.loads(raw[o : o + header_len])
        o += header_len
        files = {}
        for _ in range(count):
            name_len, size = struct.unpack(">HI", raw[o : o + 6])
            o += 6
            name = raw[o : o + name_len].decode()
            o += name_len
            files[name] = raw[o : o + size]
            o += size
        records.append((header["record"], files))
    return records


def ok(s, o):
    return hashlib.sha256(s.encode()).hexdigest() == o["answer_sha256"]


def rc(s):
    return s.translate(str.maketrans("ACGT", "TGCA"))[::-1]


def can(s):
    return min(s, rc(s))


def J(fs, k=None):
    return json.loads(fs[k] if k else next(iter(fs.values())))


def gauss(M, p):
    M = [r[:] for r in M]
    n = len(M)
    m = len(M[0]) - 1
    piv = []
    r = 0
    for c in range(m):
        q = next((i for i in range(r, n) if M[i][c] % p), None)
        if q is None:
            continue
        M[r], M[q] = (M[q], M[r])
        iv = pow(M[r][c], -1, p)
        M[r] = [a * iv % p for a in M[r]]
        for i in range(n):
            if i != r and M[i][c]:
                f = M[i][c]
                M[i] = [(a - f * b) % p for a, b in zip(M[i], M[r])]
        piv.append(c)
        r += 1
        if r == n:
            break
    x = [0] * m
    for i, c in enumerate(piv):
        x[c] = M[i][m]
    return x


def bw(pts, k, e, p):
    M = [
        [pow(x, j, p) for j in range(k + e)]
        + [-y * pow(x, j, p) % p for j in range(e)]
        + [y * pow(x, e, p) % p]
        for x, y in pts
    ]
    s = gauss(M, p)
    Q = s[: k + e]
    E = s[k + e :] + [1]
    out = [0] * k
    for i in range(k - 1, -1, -1):
        c = Q[i + e]
        out[i] = c
        for j in range(e + 1):
            Q[i + j] = (Q[i + j] - c * E[j]) % p
    assert not any(Q)
    return out


def trajectory(fs):
    T = J(fs)
    F = [(f["tick"], {tuple(p) for p in f["points"]}) for f in T["frames"]]
    p0 = tuple(T["anchored_position"])
    S = []
    vb, ab = (T["velocity_bounds"], T["acceleration_bounds"])
    R = lambda b: range(b[0], b[1] + 1)
    X = [{q[0] for q in f} for _, f in F]
    for vx in R(vb):
        for ax in R(ab):
            xs = [p0[0] + vx * t + ax * t * (t - 1) // 2 for t, _ in F]
            if not all((x in s for x, s in zip(xs, X))):
                continue
            for vy in R(vb):
                for ay in R(ab):
                    ys = [p0[1] + vy * t + ay * t * (t - 1) // 2 for t, _ in F]
                    if all(((x, y) in f for x, y, (_, f) in zip(xs, ys, F))):
                        S.append((vx, vy, ax, ay, list(zip(xs, ys))))
    assert len(S) == 1
    vx, vy, ax, ay, P = S[0]
    return f"{p0[0]},{p0[1]},{vx},{vy},{ax},{ay}|" + ";".join((f"{x},{y}" for x, y in P))


def column(fs):
    O = J(fs)
    n = 7
    cols = []
    m0 = {}
    for j in range(n):
        c = []
        for i in range(n):
            m = {}
            g = True
            for p, q in O["probes"]:
                for b in range(0, len(p), n):
                    if m.setdefault(p[b + i], q[b + j]) != q[b + j]:
                        g = False
            if g and len(set(m.values())) == len(m):
                c.append((i, m))
        assert len(c) == 1
        cols.append(c[0][0])
        m0.update(c[0][1])
    inv = {b: a for a, b in m0.items()}
    t = O["target"]
    o = ""
    for b in range(0, len(t), n):
        r = [""] * n
        for j in range(n):
            r[cols[j]] = inv[t[b + j]]
        o += "".join(r)
    return o[: O["length"]]


def bus1(fs):
    b = J(fs)
    st = 0
    a = ""
    M = {(s, o): (i, n) for s, i, o, n in b["probes"]}
    for x in b["target"]:
        i, st = M[st, x]
        a += str(i)
    return a


def serp(fs):
    b = J(fs)
    g = {}
    for y, px, m in b["rows"]:
        r = [p ^ m ^ 17 for p in px]
        g[y] = r[::-1] if y % 2 else r
    fl = sum((g[y] for y in sorted(g)), [])
    return "".join((b["alphabet"][fl[i] & 31] for i in b["indices"]))


def severance(fs):
    b = J(fs)
    best = None
    n = b["vertices"]
    Q = [(set(q["vertices"]), q["left_count"]) for q in b["quotas"]]
    for c in itertools.combinations(range(1, n), b["left_size"] - 1):
        s = set(c) | {0}
        if any((len(s & q) != k for q, k in Q)):
            continue
        w = sum((e[2] for e in b["edges"] if (e[0] in s) != (e[1] in s)))
        if best is None or w < best[0]:
            best = (w, (0,) + c)
    return f"{best[0]}|{','.join(map(str, best[1]))}"


def cargo(fs):
    b = J(fs)
    W = b["weights"]
    C = b["capacity"]
    n = len(W)
    bad = {tuple(sorted(e)) for e in b["incompatibilities"]}
    fits = lambda S: sum((W[i] for i in S)) <= C and (
        not any((p in bad for p in itertools.combinations(S, 2)))
    )
    dead = set()

    def rec(rem, k):
        if not rem:
            return []
        if k == 0 or sum((W[i] for i in rem)) > k * C or (rem, k) in dead:
            return None
        for S in sorted(
            (
                (rem[0],) + t
                for r in range(0, len(rem))
                for t in itertools.combinations(rem[1:], r)
                if sum((W[i] for i in t)) <= C and fits((rem[0],) + t)
            )
        ):
            x = rec(tuple((i for i in rem if i not in S)), k - 1)
            if x is not None:
                return [S] + x
        dead.add((rem, k))
        return None

    k = 1
    while (r := rec(tuple(range(n)), k)) is None:
        k += 1
    return f"{len(r)}|" + ";".join((",".join(map(str, s)) for s in r))


def overlap(fs):
    b = J(fs)
    for sg in (1, -1):
        c = {}
        g = True
        for st, rot, v in b["records"]:
            r = rot * sg % len(v)
            v = v[-r:] + v[:-r] if r else v
            for i, x in enumerate(v):
                if c.setdefault((st + i) % 101, x) != x:
                    g = False
        if g:
            s = ",".join((str(c.get(i)) for i in b["indices"]))
            if ok(s, b):
                return s


def mirror(fs):
    b = J(fs)
    X = [(0, 1)]
    for p, s, q, u, v, t2, t3 in b["rows"]:
        r = [
            x
            for x in range(p)
            if (x * x - s * x + q) % p == 0
            and (u * x * x + v * x - t2) % p == 0
            and ((x**3 + 3 * x + 5 - t3) % p == 0)
        ]
        X = [(x + M * ((y - x) * pow(M, -1, p) % p), M * p) for x, M in X for y in r]
    return next((str(x) for x, _ in X if ok(str(x), b)))


def shares(fs):
    b = J(fs)
    X = {((x * x + 17 * x + 9) % b["p"], (x**3 + 3 * x) % b["p"]): x for x in range(1, 101)}
    return ",".join(map(str, bw([(X[u, v], y) for u, v, y in b["shares"]], 12, 9, b["p"])))


def radix(fs):
    b = J(fs)
    B = b["bases"]
    n = len(B)

    def dg(v):
        r = []
        for q in B:
            r.append(v % q)
            v //= q
        return r

    P = [(dg(v), d) for v, d in b["probes"]]
    d = [0] * n
    for j in range(n):
        c = [i for i in range(n) if all((u[i] == z[j] for u, z in P))]
        assert len(c) == 1
        d[c[0]] = b["target"][j]
    v = 0
    for q, x in zip(B[::-1], d[::-1]):
        v = v * q + x
    return str(v)


def stripe(fs):
    c = json.loads(fs["rack-card.json"])
    p = c["field"]
    d = c["degree"] + 1
    nc = c["value_columns"]
    T = c["classification_tag_bytes"]
    G = collections.defaultdict(list)
    for k, v in fs.items():
        if k.startswith("shards/"):
            G[v[:T]].append((k[7:-4], v[T], struct.unpack(">%dH" % nc, v[T + 1 :])))
    bad = []
    ch = []
    for g, sh in G.items():
        for s in itertools.combinations(sh, d):
            V = [[pow(x[1], j, p) for j in range(d)] for x in s]
            co = [gauss([V[i] + [s[i][2][k]] for i in range(d)], p) for k in range(nc)]
            B = [
                x[0]
                for x in sh
                if any(
                    (
                        sum((co[k][j] * pow(x[1], j, p) for j in range(d))) % p != x[2][k]
                        for k in range(nc)
                    )
                )
            ]
            if len(B) <= c["corrupt_per_group"]:
                break
        else:
            raise Exception("stripe")
        bad += B
        f = bytes((co[k][j] for j in range(d) for k in range(nc)))
        l = f[1]
        assert zlib.crc32(f[: 2 + l]) == struct.unpack(">I", f[2 + l : 6 + l])[0]
        ch.append((f[0], f[2 : 2 + l].decode()))
    ch.sort()
    assert [c[0] for c in ch] == list(range(len(ch)))
    return "".join((c[1] for c in ch)) + "|" + ",".join(sorted(bad))


def grammar(fs):
    o = J(fs)
    E = o["examples"]
    ten = ["present", "past", "future"]
    collections.Counter()

    def cp(ws):
        a = min(ws)
        b = max(ws)
        i = 0
        while i < min(len(a), len(b)) and a[i] == b[i]:
            i += 1
        return a[:i]

    order = {}
    for t in ten:
        W = [e["utterance"].split() for e in E if e["gloss"][5] == t]
        info = []
        for s in range(3):
            ws = [w[s] for w in W]
            info.append((cp(ws), cp([w[::-1] for w in ws])[::-1]))
        order[t] = info
    vs = {t: max(range(3), key=lambda s: len(order[t][s][1]) - len(order[t][s][0])) for t in ten}
    ts = {t: order[t][vs[t]][1] for t in ten}
    pf = collections.Counter((order[t][s][0] for t in ten for s in range(3) if s != vs[t]))
    P = [x for x, _ in pf.most_common(2)]
    res = []
    for sp, op in (P, P[::-1]):
        try:
            suf = {}
            for num in ("one", "many"):
                ws = []
                for e in E:
                    for w in e["utterance"].split():
                        if (
                            w.startswith(sp)
                            and (not any((w.endswith(x) for x in ts.values())))
                            and (e["gloss"][1] == num)
                        ):
                            ws.append(w)
                        if (
                            w.startswith(op)
                            and (not any((w.endswith(x) for x in ts.values())))
                            and (e["gloss"][4] == num)
                        ):
                            ws.append(w)
                suf[num] = cp([w[::-1] for w in ws])[::-1]
            if not all(suf.values()):
                continue
            N = {}
            V = {}

            def parse(u, t=None):
                w = u.split()
                for t in ten:
                    v = w[vs[t]]
                    if v.endswith(ts[t]):
                        r = [w[i] for i in range(3) if i != vs[t]]
                        s = [x for x in r if x.startswith(sp)]
                        q = [x for x in r if x.startswith(op)]
                        if len(s) == 1 and len(q) == 1:
                            z = []
                            for x, pp in ((s[0], sp), (q[0], op)):
                                nm = [n for n in suf if x.endswith(suf[n])]
                                assert len(nm) == 1
                                z.append((x[len(pp) :], nm[0]))
                            return (z[0], v[: -len(ts[t])], z[1], t)
                raise Exception("parse " + u)

            def put(d, k, v):
                if v != "?":
                    assert d.setdefault(k, v) == v

            for e in E:
                s, v, q, t = parse(e["utterance"])
                g = e["gloss"]
                assert (s[1], q[1], t) == (g[1], g[4], g[5])
                put(N, s[0], g[0])
                put(N, q[0], g[3])
                put(V, v, g[2])
            o_ = []
            for u in o["queries"]:
                s, v, q, t = parse(u)
                o_.append("-".join([N[s[0]], s[1], V[v], N[q[0]], q[1], t]))
            res.append("|".join(o_))
        except (AssertionError, KeyError):
            pass
    assert len(res) == 1
    return res[0]


def bitbus(fs):
    b = J(fs)
    P = b["probes"]
    o = b""
    mp = []
    for j in range(32):
        q = [
            (sum((x >> i & 1 ^ k == y >> j & 1 for x, y in P)), i, k)
            for i in range(32)
            for k in (0, 1)
        ]
        mp.append(max(q)[1:])
    for y in b["target"]:
        o += struct.pack("<I", sum(((y >> j & 1 ^ k) << i for j, (i, k) in enumerate(mp))))
    return o.rstrip(b"\x00").decode()


def inventory(fs):
    b = J(fs)
    I = sorted(b["items"], key=lambda x: x["id"])
    h = len(I) // 2
    A = collections.defaultdict(list)
    S = []

    def en(R):
        r = [(0, 0, 0, 0)]
        for i in R:
            r += [
                (m + I[i]["mass"], f + I[i]["flux"], c + (1 << 5 * I[i]["class"]), s | 1 << i)
                for m, f, c, s in r
            ]
        return r

    for m, f, c, s in en(range(h)):
        A[m, f].append((c, s))
    T = sum((v << 5 * i for i, v in enumerate(b["class_counts"])))
    for m, f, c, s in en(range(h, len(I))):
        for c2, s2 in A.get((b["total_mass"] - m, b["total_flux"] - f), ()):
            if c + c2 == T:
                S.append(s | s2)
    assert len(S) == 1
    return ",".join((I[i]["id"] for i in range(len(I)) if S[0] >> i & 1))


def viterbi(b):
    T = b["transition_cost"]
    E = b["emission_cost"]
    O = b["observations"]
    n = len(T)
    INF = 10**9
    C = [[INF] * n for _ in O]
    C[-1][b["terminal"]] = 0
    for t in range(len(O) - 2, -1, -1):
        for i in range(n):
            C[t][i] = min((T[i][j] + E[j][O[t + 1]] + C[t + 1][j] for j in range(n)))
    p = b["start"]
    tot = 0
    s = ""
    for t in range(len(O)):
        c = [T[p][j] + E[j][O[t]] + C[t][j] for j in range(n)]
        if t == 0:
            tot = min(c)
        p = c.index(min(c))
        s += b["states"][p]
    return f"{tot}|{s}"


def press(b):
    W = b["weights"]
    S = sum(W)
    v = Fr(int(b["tag_hex"], 16), 2 ** b["denominator_power"])
    s = ""
    for _ in range(b["length"]):
        x = v * S
        c = 0
        for i, w in enumerate(W):
            if c <= x < c + w:
                break
            c += w
        s += b["alphabet"][i]
        v = (x - c) / w
    return (s, zlib.crc32(s.encode()) == b["crc32"])


def bmp(b):
    (o,) = struct.unpack("<I", b[10:14])
    w, h = struct.unpack("<ii", b[18:26])
    H = abs(h)
    st = (w * 3 + 3) // 4 * 4
    return [
        [tuple(b[o + (y if h < 0 else H - 1 - y) * st + x * 3 :][:3]) for x in range(w)]
        for y in range(H)
    ]


def orchard(fs):
    c = json.loads(fs["plate-card.json"])
    F = [tuple(x) for x in c["fiducial_bgr"]]
    fr = []
    for p in range(4):
        E = bmp(fs[f"plate-{p}-exposed.bmp"])
        R = bmp(fs[f"plate-{p}-reference.bmp"])
        H = len(R)
        W = len(R[0])
        P = [[(x, y) for y in range(H) for x in range(W) if R[y][x] == f] for f in F]
        for o in P[0]:
            for a in P[1]:
                for b in P[2]:
                    u = (a[0] - o[0], a[1] - o[1])
                    v = (b[0] - o[0], b[1] - o[1])
                    if u[0] * v[0] + u[1] * v[1] or u[0] ** 2 + u[1] ** 2 != v[0] ** 2 + v[1] ** 2:
                        continue
                    pt = [
                        (o[0] + i * u[0] + j * v[0], o[1] + i * u[1] + j * v[1], i, j)
                        for j in range(1, 16)
                        for i in range(1, 16)
                    ]
                    if not all((0 <= x < W and 0 <= y < H for x, y, _, _ in pt)):
                        continue
                    for off in range(3):
                        bits = "".join(
                            (
                                str(
                                    (
                                        E[y][x][(i + 2 * j + off) % 3]
                                        ^ R[y][x][(i + 2 * j + off) % 3]
                                    )
                                    & 1
                                )
                                for x, y, i, j in pt
                            )
                        )
                        for q in [0]:
                            d = int(bits[:208], 2).to_bytes(26, "big")
                            if zlib.crc32(d[:22]) == struct.unpack(">I", d[22:])[0]:
                                fr.append(d)
    for t in itertools.permutations(fr, 3):
        m = b"".join((x[2:22] for x in t))
        if [x[0] for x in t] == [0, 1, 2] and zlib.crc32(m) == c["combined_crc32"]:
            return m.decode()


def tele(b):
    TX = b["transmitted_bits"]
    n = len(TX)
    la = b["lanes"]
    N = b["plaintext_length"]
    crc = b["crc32"]
    miss = sorted((k for k, v in b["partial_lengths"].items() if v is None))
    order = [i for l in range(la) for i in range(l, n, la)]
    bursts = lambda w: [(s, k) for k in b["burst_lengths"] for s in range(w[0], w[1] - k + 1)]
    for perm in sorted(set(itertools.permutations(b["erased_length_multiset"]))):
        len_ = dict(b["partial_lengths"])
        len_.update(zip(miss, perm))
        c = 0
        pl = 0
        code = {}
        bad = False
        for ch in sorted(len_, key=lambda c: (len_[c], c)):
            c <<= len_[ch] - pl
            pl = len_[ch]
            if c >> pl:
                bad = True
            code[format(c, "0%db" % pl)] = ch
            c += 1
        if bad:
            continue
        for b1 in bursts(b["burst_windows"][0]):
            for b2 in bursts(b["burst_windows"][1]):
                t = [int(x) for x in TX]
                for s, k in (b1, b2):
                    for i in range(s, s + k):
                        t[i] ^= 1
                o = [0] * n
                for i, p in enumerate(order):
                    o[p] = t[i]
                s = ""
                cur = ""
                for x in o:
                    cur += "01"[x]
                    if cur in code:
                        s += code[cur]
                        cur = ""
                    elif len(cur) > 16:
                        break
                if not cur and len(s) == N and (zlib.crc32(s.encode()) == crc):
                    return (
                        s
                        + "|"
                        + ",".join((f"{a}:{k}" for a, k in (b1, b2)))
                        + "|"
                        + ",".join((f"{m}:{len_[m]}" for m in miss))
                    )


def planes(fs):
    c = json.loads(fs["card.json"])
    n = c["size"]
    sm = c["samples"]
    mp = {}
    for e in range(8):
        best = max(
            (
                (sum((a >> s & 1 ^ p == b >> e & 1 for a, b in sm)), s, p)
                for s in range(8)
                for p in (0, 1)
            )
        )
        mp[e] = best
    P = []
    for i in range(8):
        r = fs[f"planes/{i}.rle"]
        b = []
        for o in range(0, len(r), 5):
            b += [r[o]] * struct.unpack("<I", r[o + 1 : o + 5])[0]
        P.append(b)
    for rev in (0, 1):
        out = bytearray(n)
        for e in range(8):
            _, s, p = mp[e]
            pl = P[7 - e if rev else e]
            for j in range(n):
                out[j] |= (pl[j] ^ p) << s
        if hashlib.sha256(out).hexdigest() == c["archive_sha256"]:
            return bytes(out)


def affine(fs):
    c = json.loads(fs["card.json"])
    x = fs["capture.bin"]
    m, b = max(
        ((m, b) for m in range(1, 256, 2) for b in range(256)),
        key=lambda t: sum((t[0] * a + t[1] & 255 == y for a, y in c["calibration"])),
    )
    iv = pow(m, -1, 256)
    p = c["initial_feedback"]
    o = bytearray()
    for y in x:
        o.append(iv * (y - b) & 255 ^ p)
        p = y
    return (bytes(o), hashlib.sha256(o).hexdigest() == c["archive_sha256"])


def mosaic(fs):
    c = json.loads(fs["mural-card.json"])
    n = c["size"]
    E = {}
    for k, v in fs.items():
        if not k.endswith("ppm"):
            continue
        h = v.split(b"\n", 3)
        w, hh = map(int, h[1].split())
        a = np.frombuffer(h[3], np.uint8).reshape(hh, w, 3).astype(int)
        E[k[6:-4]] = [a[0, 1:-1], a[1:-1, -1], a[-1, 1:-1][::-1], a[1:-1, 0][::-1]]
    ids = sorted(E)
    S = [(i, k) for i in range(len(ids)) for k in range(4)]
    dark = [[bool((e <= 6).all()) for e in E[i]] for i in ids]
    A = np.array([[e for e in E[i]] for i in ids])
    F = A.reshape(-1, 22 * 3)
    Rv = A[:, :, ::-1].reshape(-1, 66)
    M = np.abs(F[:, None] - Rv[None]).sum(2) <= c["threshold"]
    dk = np.array(dark).reshape(-1)
    M[dk] = False
    M[:, dk] = False
    N = len(S)

    def ed(st, s):
        i, k = S[st]
        return i * 4 + (s - k) % 4

    e = np.array([[ed(st, s) for s in range(4)] for st in range(N)])
    Rt = M[e[:, 1]][:, e[:, 3]]
    Dn = M[e[:, 2]][:, e[:, 0]]
    tile = np.array([s[0] for s in S])
    dom = np.ones((n * n, N), bool)
    for p in range(n * n):
        r, q = divmod(p, n)
        for s, out in ((0, r == 0), (1, q == n - 1), (2, r == n - 1), (3, q == 0)):
            dom[p] &= dk[e[:, s]] == out
    dom[0] &= np.array([ids[i] == c["anchor"] for i, _ in S])
    sols = []

    def prop(dom):
        ch = True
        while ch:
            ch = False
            for p in range(n * n):
                r, q = divmod(p, n)
                d = dom[p]
                if q < n - 1:
                    d = d & Rt[:, dom[p + 1]].any(1)
                if q > 0:
                    d = d & Rt[dom[p - 1]].any(0)
                if r < n - 1:
                    d = d & Dn[:, dom[p + n]].any(1)
                if r > 0:
                    d = d & Dn[dom[p - n]].any(0)
                if not d.any():
                    return False
                if (d != dom[p]).any():
                    dom[p] = d
                    ch = True
                t = np.unique(tile[d])
                if len(t) == 1:
                    for z in range(n * n):
                        if z != p and (dom[z] & (tile == t[0])).any():
                            dom[z] &= tile != t[0]
                            ch = True
                            if not dom[z].any():
                                return False
        return True

    nodes = [0]

    def rec(dom):
        nodes[0] += 1
        if not prop(dom) or len(sols) > 1:
            return
        c_ = dom.sum(1)
        if c_.max() == 1:
            sols.append([int(np.argmax(d)) for d in dom])
            return
        p = min((x for x in range(n * n) if c_[x] > 1), key=lambda x: c_[x])
        for v in np.flatnonzero(dom[p]):
            d2 = dom.copy()
            d2[p] = False
            d2[p, v] = True
            rec(d2)

    rec(dom)
    return ",".join((f"{ids[S[v][0]]}:{S[v][1]}" for v in sols[0]))


def transit(b):
    N = b["nodes"]
    cp = b["checkpoints"]
    colors = set((e[7] for e in b["edges"]))
    full = sum((1 << c for c in colors))
    out = collections.defaultdict(list)
    rin = collections.defaultdict(list)
    for e in b["edges"]:
        out[e[1]].append(e)
        rin[e[2]].append(e)
    all((e[1] < e[2] for e in b["edges"]))

    def lb(i, minus=0):
        D = {n: 10**9 for n in N}
        D[N[-1]] = 0
        for _ in N:
            for e in b["edges"]:
                D[e[1]] = min(D[e[1]], D[e[2]] + e[i])
        return D

    LT, LD, LE, LR = (lb(3), lb(4), lb(5), lb(6))

    def step(s, e):
        n, col, mask, stage, v, cost, t, en, ri = s
        d = t
        w = 0
        while (d - e[9]) % e[8] >= e[10]:
            d += 1
            w += 1
            if w > e[8]:
                return
        fee = b["change_fee"] if col is not None and col != e[7] else 0
        t2 = d + e[4]
        en2 = en + e[5]
        ri2 = ri + e[6]
        m = e[2]
        if t2 + LD[m] > b["deadline"] or en2 + LE[m] > b["energy"] or ri2 + LR[m] > b["risk"]:
            return
        st = stage
        if st == 0 and m == cp[0]:
            st = 1
        elif st == 1 and m == cp[1]:
            st = 2
        yield ((m, e[7], mask | 1 << e[7], st, v, cost + fee + e[3], t2, en2, ri2), None)
        if stage >= 1 and v is None and (e[7] == b["permit_color"]):
            yield (
                (
                    m,
                    e[7],
                    mask | 1 << e[7],
                    st,
                    e[0],
                    cost + fee + max(0, e[3] - b["permit_discount"]),
                    t2,
                    en2,
                    ri2,
                ),
                e[0],
            )

    start = (N[0], None, 0, 0, None, 0, 0, 0, 0)
    F = collections.defaultdict(list)
    best = (10**9, 0)
    H = [(0, 0, start[1:] and 0, start)]
    c = 0
    while H:
        co, _, _, s = heapq.heappop(H)
        if co > best[0]:
            break
        k = (s[0], s[1], s[2], s[3], s[4] is not None)
        m = s[5:]
        if any((all((x <= y for x, y in zip(f, m))) for f in F[k])):
            continue
        F[k].append(m)
        if s[0] == N[-1] and s[2] == full and (s[3] == 2) and s[4]:
            best = min(best, (s[5], s[6]))
            continue
        for e in out[s[0]]:
            for s2, _ in step(s, e):
                c += 1
                heapq.heappush(H, (s2[5], s2[6], c, s2))
    B = []
    opt = best
    disc = b["permit_discount"]

    def dfs(s, path):
        if s[5] + LT[s[0]] - (disc if s[4] is None else 0) > opt[0] or s[6] + LD[s[0]] > opt[1]:
            return
        if s[0] == N[-1]:
            if s[2] == full and s[3] == 2 and s[4] and ((s[5], s[6]) == opt):
                B.append((path, s[4]))
            return
        for e in out[s[0]]:
            for s2, _ in step(s, e):
                dfs(s2, path + (s2[0],))

    dfs(start, (N[0],))
    B.sort()
    p, v = B[0]
    return ">".join(p) + f"|{v}|{opt[0]}|{opt[1]}"


def vault(l, r):
    n = 5
    ax = []
    for j in range(n):
        best = max(
            (
                (
                    collections.Counter((q[j] - s * p[i] for p, q in r["calibration"])).most_common(
                        1
                    )[0][::-1],
                    i,
                    s,
                )
                for i in range(n)
                for s in (1, -1)
            )
        )
        ax.append(best)
    res = []
    used = set()
    for a in sorted(l["records"], key=lambda x: x["id"]):
        t = [s * a["signature"][i] + o for (cnt, o), i, s in ax]
        m = [
            x["id"]
            for x in r["records"]
            if sum((u == v for u, v in zip(t, x["signature"]))) >= n - 1
        ]
        assert len(m) == 1, m
        res.append(a["id"] + ":" + m[0])
        used.add(m[0])
    assert len(used) == len(res)
    return ",".join(res)


def stable(b):
    L = b["left_preferences"]
    R = b["right_preferences"]
    C = b["costs"]
    n = len(L)
    rl = [[p.index(j) for j in range(n)] for p in L]
    rr = [[p.index(j) for j in range(n)] for p in R]
    best = None
    for v in itertools.permutations(range(n)):
        c = sum((C[i][v[i]] for i in range(n)))
        if best and (c, v) >= best:
            continue
        inv = [0] * n
        for i, j in enumerate(v):
            inv[j] = i
        if any(
            (
                rl[i][j] < rl[i][v[i]] and rr[j][i] < rr[j][inv[j]]
                for i in range(n)
                for j in range(n)
            )
        ):
            continue
        best = (c, v)
    return f"{best[0]}|{','.join(map(str, best[1]))}"


def seating(b):
    N = b["names"]
    n = len(N)
    sol = []
    f = {
        "before": lambda a, c, v: a < c,
        "distance": lambda a, c, v: abs(a - c) == v,
        "parity": lambda a, c, v: abs(a - c) % 2 == v,
        "gap": lambda a, c, v: abs(a - c) >= v,
    }

    def rec(i, P):
        if i == n:
            sol.append(dict(P))
            return
        for s in range(n):
            if s in P.values():
                continue
            P[N[i]] = s
            if all(
                (
                    f[c["kind"]](P[c["a"]], P[c["b"]], c["value"])
                    for c in b["constraints"]
                    if N[i] in (c["a"], c["b"]) and c["a"] in P and (c["b"] in P)
                )
            ):
                rec(i + 1, P)
            del P[N[i]]

    rec(0, {})
    return ",".join(sorted(N, key=sol[0].get))


def lattice(b):
    n = b["width"]
    N = 1 << n
    tr = b["traces"]
    M = []
    K = []
    for bit in range(n):
        f = np.zeros(N, np.int32)
        for x, y in tr:
            f[x] += 1 - 2 * (y >> bit & 1)
        h = 1
        while h < N:
            f = f.reshape(-1, 2, h)
            f = np.stack([f[:, 0] + f[:, 1], f[:, 0] - f[:, 1]], 1).reshape(-1)
            h *= 2
        m = int(np.abs(f).argmax())
        M.append(m)
        K.append(int(f[m] < 0))
        np.sort(np.abs(f))[-2:]
        if bit < 3:
            pass
    main = b[[k for k in b if k not in ("width", "traces")][0]]
    A = [M[i] | 1 << n + i for i in range(n)]
    for c in range(n):
        r = next((r for r in range(c, n) if A[r] >> c & 1))
        A[c], A[r] = (A[r], A[c])
        for r in range(n):
            if r != c and A[r] >> c & 1:
                A[r] ^= A[c]
    k = sum((v << i for i, v in enumerate(K)))
    o = []
    for y in main:
        t = y ^ k
        x = 0
        for i in range(n):
            x |= (bin(A[i] >> n & t).count("1") & 1) << i
        o.append("%05x" % x)
    return ",".join(o)


def subset(b, k=15):
    W = b["weights"]
    n = len(W)
    h = n // 2

    def en(ix):
        r = [(0, 0, 0, 0)]
        for i in ix:
            r += [(a + W[i], c + 1, q + (i + 1) ** 3, m | 1 << i) for a, c, q, m in r]
        return r

    A = collections.defaultdict(list)
    for a, c, q, m in en(range(h)):
        A[a, c].append((q, m))
    S = []
    for a, c, q, m in en(range(h, n)):
        for q2, m2 in A.get((b["sum"] - a, k - c), ()):
            ix = ",".join((str(i) for i in range(n) if (m | m2) >> i & 1))
            if q + q2 == b["check"] and ok(ix, b):
                S.append(ix)
    return S[0]


def b32(fs):
    c = json.loads(fs["card.json"])
    mp = {}
    for e in c["examples"]:
        for x, y in zip(e["encoded"], base64.b32encode(bytes.fromhex(e["raw"])).decode()):
            assert mp.setdefault(x, y) == y
    good = {}
    for r in json.loads(fs["records.json"]):
        if zlib.crc32(r["content"].encode()) == r["crc32"]:
            good[r["order"]] = r["content"]
    s = "".join((good[i] for i in sorted(good)))
    s = "".join((mp[x] for x in s))
    s += "=" * (-len(s) % 8)
    x = base64.b32decode(s)
    return x[256:304].decode()


def lexicon(fs):
    c = json.loads(fs["compound-lexicon.json"])
    l = json.loads(fs["long-inscription.json"])
    ex = [(e["gloss"], e["encoded"]) for e in c["examples"]]

    def splits(g, s):
        for a in (2, 3, 4):
            for b in (2, 3, 4):
                if 2 <= len(s) - a - b <= 4:
                    p = (s[:a], s[a : a + b], s[a + b :])
                    if len({*zip(g, p)}) == len(set(g)):
                        yield p

    Sp = [list(splits(g, s)) for g, s in ex]
    dom = {}
    ch = True
    while ch:
        ch = False
        for i, (g, s) in enumerate(ex):
            n = [p for p in Sp[i] if all((x in dom.get(q, (x,)) for q, x in zip(g, p)))]
            if len(n) < len(Sp[i]):
                Sp[i] = n
                ch = True
            for k, q in enumerate(g):
                d = {p[k] for p in n}
                o = dom.get(q)
                nd = d if o is None else o & d
                if nd != o:
                    dom[q] = nd
                    ch = True
    amb = sorted((k for k in dom if len(dom[k]) > 1))
    sol = []
    pre = lambda a, b: a.startswith(b) or b.startswith(a)

    def rec(D, i):
        if i == len(amb):
            sol.append(dict(D))
            return
        q = amb[i]
        for v in dom[q]:
            if any((pre(v, w) for w in D.values())):
                continue
            D[q] = v
            if all(
                (
                    any((all((D.get(z, x) == x for z, x in zip(g, p))) for p in Sp[j]))
                    for j, (g, s) in enumerate(ex)
                    if q in g
                )
            ):
                rec(D, i + 1)
            del D[q]

    rec({k: next(iter(v)) for k, v in dom.items() if len(v) == 1}, 0)
    order = c.get("symbols") or "".join(sorted(dom))
    for D in sol:
        inv = {v: k for k, v in D.items()}
        s = ""
        cur = ""
        for ch_ in l["encoded"]:
            cur += ch_
            if cur in inv:
                s += inv[cur]
                cur = ""
        if not cur and len(s) == l["symbol_count"] and (zlib.crc32(s.encode()) == l["crc32"]):
            return s + "|" + ",".join((D[q] for q in order))


def stripes(fs):
    c = json.loads(fs["card.json"])
    S = collections.defaultdict(dict)
    for k, v in fs.items():
        if k.endswith(".bin") and zlib.crc32(v[:-4]) == struct.unpack(">I", v[-4:])[0]:
            S[struct.unpack(">H", v[:2])[0]][v[2]] = v[3:-4]
    o = b""
    for s in sorted(S):
        d = S[s]
        for i in range(c["data_lanes"]):
            if i not in d:
                x = bytes(c["block_bytes"])
                for v in d.values():
                    x = bytes((a ^ b for a, b in zip(x, v)))
                d[i] = x
        o += b"".join((d[i] for i in range(c["data_lanes"])))
    o = o[: c["size"]]
    return o[256:304].decode()


def dend(b):
    c = collections.defaultdict(collections.Counter)
    for x, y, h in b["replicates"]:
        c[min(x, y), max(x, y)][h] += 1
    D = {k: v.most_common(1)[0][0] for k, v in c.items()}
    cl = {l: frozenset([l]) for l in b["leaves"]}
    out = []
    for h in sorted(set(D.values())):
        ps = [k for k, v in D.items() if v == h]
        s = frozenset().union(*(cl[x] for p in ps for x in p))
        assert len({cl[x] for x in s}) == 2 and len(ps) == np.prod(
            [len(z) for z in {cl[x] for x in s}]
        )
        out.append(f"{h}:{','.join(sorted(s))}")
        for x in s:
            cl[x] = s
    assert len(out) == len(b["leaves"]) - 1
    return ";".join(out)


def knap(b):
    I = b["items"]
    n = len(I)
    v = np.zeros(1, np.int32)
    c = np.zeros((1, 3), np.int16)
    for it in I:
        v = np.concatenate([v, v + it["value"]])
        c = np.concatenate([c, c + np.array(it["costs"], np.int16)])
    f = (c <= np.array(b["budgets"])).all(1)
    v[~f] = -1
    m = v.max()
    s = min(
        ([I[i]["id"] for i in range(n) if x >> i & 1] for x in map(int, np.flatnonzero(v == m)))
    )
    return f"{m}|{','.join(s)}"


def nono(b):
    n = b["size"]

    def lines(c, tot):
        R = c["runs"]
        nul = [i for i, r in enumerate(R) if r is None]
        miss = tot - sum((r for r in R if r))

        def fills(k, s):
            if k == 0:
                if s == 0:
                    yield []
                return
            for v in range(1, s - k + 2):
                for t in fills(k - 1, s - v):
                    yield ([v] + t)

        res = set()
        for f in fills(len(nul), miss):
            r = R[:]
            for i, v in zip(nul, f):
                r[i] = v

            def place(i, pos, bits):
                if i == len(r):
                    res.add(bits)
                    return
                need = sum(r[i:]) + len(r) - i - 1
                for s in range(pos, n - need + 1):
                    place(i + 1, s + r[i] + 1, bits | (1 << r[i]) - 1 << s)

            place(0, 0, 0)
        return res

    R = [lines(c, c["total"]) for c in b["rows"]]
    C = [lines(c, c["total"]) for c in b["columns"]]
    F = (1 << n) - 1

    def prune():
        ch = True
        while ch:
            ch = False
            for A, B in ((R, C), (C, R)):
                a1 = []
                a0 = []
                for s in A:
                    x = F
                    y = F
                    for v in s:
                        x &= v
                        y &= ~v
                    a1.append(x)
                    a0.append(y)
                for j in range(n):
                    m1 = sum(((a1[i] >> j & 1) << i for i in range(n)))
                    m0 = sum(((a0[i] >> j & 1) << i for i in range(n)))
                    k = {v for v in B[j] if v & m1 == m1 and v & m0 == 0}
                    if len(k) < len(B[j]):
                        B[j] = k
                        ch = True

    prune()
    m = cp_model.CpModel()
    X = [[m.NewBoolVar("") for _ in range(n)] for _ in range(n)]
    for i in range(n):
        m.AddAllowedAssignments(X[i], [[v >> j & 1 for j in range(n)] for v in R[i]])
        m.AddAllowedAssignments(
            [X[r][i] for r in range(n)], [[v >> j & 1 for j in range(n)] for v in C[i]]
        )
    h = n // 2
    for q, (r, c) in enumerate(((0, 0), (0, h), (h, 0), (h, h))):
        m.Add(sum((X[r + i][c + j] for i in range(h) for j in range(h))) == b["quadrants"][q])
    m.Add(sum((X[i][i] for i in range(n))) == b["diagonals"][0])
    m.Add(sum((X[i][n - 1 - i] for i in range(n))) == b["diagonals"][1])
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = 300
    s.Solve(m)
    V = [[s.Value(x) for x in r] for r in X]
    m.AddBoolOr([X[i][j].Not() if V[i][j] else X[i][j] for i in range(n) for j in range(n)])
    return "".join((str(x) for r in V for x in r))


def ham(d):
    b = [d >> 3 & 1, d >> 2 & 1, d >> 1 & 1, d & 1]
    c = [0] * 8
    c[3], c[5], c[6], c[7] = b
    c[1] = c[3] ^ c[5] ^ c[7]
    c[2] = c[3] ^ c[6] ^ c[7]
    c[4] = c[5] ^ c[6] ^ c[7]
    return c[1:]


def shear(fs):
    c = json.loads(fs["capture.json"])
    t = json.loads(fs["codebook-calibration.json"])
    W = c["word_count"]
    H = [ham(d) for d in range(16)]
    mp = []
    for j in range(7):
        q = [
            (sum((H[d][i] ^ p == o[j] for d, o in t["training"])), i, p)
            for i in range(7)
            for p in (0, 1)
        ]
        q.sort()
        mp.append(q[-1][1:])
    tg = {x["tag"]: x["actual_plane"] for x in t["plane_tags"]}
    PL = {}
    for k, g in enumerate(c["planes"]):
        PL[tg[g]] = c["bits"][k * W : k * W + W]
    nb = []
    for w in range(W):
        cw = [0] * 7
        for j, (i, p) in enumerate(mp):
            cw[i] = int(PL[j][w]) ^ p
        nb.append(min(range(16), key=lambda d: sum((a != b for a, b in zip(H[d], cw)))))
    x = bytes((nb[i] << 4 | nb[i + 1] for i in range(0, W, 2)))
    return (
        x[:-4].decode()
        + "|"
        + ",".join((str(i) for i, p in mp))
        + "|"
        + "".join((str(p) for i, p in mp))
    )


def circ_genome(fs):
    b = json.loads(fs["short-reads.json"])
    P = json.loads(fs["paired-reads.json"])["bridges"]
    n = b["length"]
    k = b["k"]
    dp = b["nominal_depth"]
    c = collections.Counter((can(r) for r in b["reads"]))
    M = {x: round(v / dp) for x, v in c.items()}
    M = {x: v for x, v in M.items() if v}
    PR = [(p["left"], p["right"], p["start_distance"]) for p in P]
    strict = collections.defaultdict(list)
    for l, r, d in PR:
        for a, z in ((l, r), (rc(r), rc(l))):
            strict[a].append((d, z))
    sols = []
    cnt = [0]

    def final(seq):
        s = seq[:n]
        d = s + s
        if s[: k - 1] != seq[n : n + k - 1]:
            return
        for l, r, dist in PR:
            if not any(
                (
                    d[i % n : i % n + k] == a and (d + s)[i + dist : i + dist + k] == z
                    for a, z in ((l, r), (rc(r), rc(l)))
                    for i in range(n)
                )
            ):
                return
        sols.append(s)

    rem = dict(M)
    seq = b["anchor"]
    rem[can(seq)] -= 1
    st = [(iter("ACGT"), None)]
    while st:
        it, _ = st[-1]
        for ch in it:
            km = seq[-k + 1 :] + ch
            q = can(km)
            if rem.get(q, 0) <= 0:
                continue
            pos = len(seq) + 1 - k
            bad = False
            for l, r, dist in PR:
                for a, z in ((l, r), (rc(r), rc(l))):
                    if (
                        pos - dist >= 0
                        and seq[pos - dist : pos - dist + k] == a
                        and (km != z)
                        and (M.get(can(a)) == 1)
                    ):
                        bad = True
                    if (
                        km == z
                        and M.get(can(z)) == 1
                        and (pos - dist >= 0)
                        and (seq[pos - dist : pos - dist + k] != a)
                    ):
                        bad = True
            if bad:
                continue
            rem[q] -= 1
            seq += ch
            cnt[0] += 1
            if len(seq) == n + k - 1:
                final(seq)
                rem[q] += 1
                seq = seq[:-1]
                continue
            st.append((iter("ACGT"), q))
            break
        else:
            _, q = st.pop()
            if q:
                rem[q] += 1
                seq = seq[:-1]
        if cnt[0] > 2 * 10**7:
            break
    return sorted(set(sols))


def parity(b):
    n = b["width"] ** 2
    kn = {int(k): v for k, v in b["known"].items()}
    R = []
    for p in b["parities"]:
        r = 0
        v = p["parity"]
        for c in p["cells"]:
            if c in kn:
                v ^= kn[c]
            else:
                r ^= 1 << c
        R.append(r | v << n)
    un = [i for i in range(n) if i not in kn]
    pv = {}
    for c in un:
        q = next((i for i, r in enumerate(R) if r >> c & 1 and i not in pv.values()), None)
        if q is None:
            continue
        for i in range(len(R)):
            if i != q and R[i] >> c & 1:
                R[i] ^= R[q]
        pv[c] = q
    for c, q in pv.items():
        kn[c] = R[q] >> n & 1
    s = "".join((str(kn[i]) for i in range(n)))
    return s


def shop(b):
    J = b["jobs"]
    n = len(J)

    @functools.lru_cache(None)
    def best(c, jr, mr):
        if all((c[i] == len(J[i]) for i in range(n))):
            return max(jr)
        r = 10**9
        for i in range(n):
            if c[i] < len(J[i]):
                r = min(r, best(*step(c, jr, mr, i)))
        return r

    def step(c, jr, mr, i):
        m, d = J[i][c[i]]
        t = max(jr[i], mr[m]) + d
        return (
            c[:i] + (c[i] + 1,) + c[i + 1 :],
            jr[:i] + (t,) + jr[i + 1 :],
            mr[:m] + (t,) + mr[m + 1 :],
        )

    s = ((0,) * n, (0,) * n, (0,) * b["machines"])
    o = best(*s)
    q = []
    while len(q) < sum(map(len, J)):
        for i in range(n):
            if s[0][i] < len(J[i]) and best(*step(*s, i)) == o:
                q.append(i)
                s = step(*s, i)
                break
    return f"{o}|{','.join(map(str, q))}"


def mealy(fs):
    b = json.loads(fs["compound-traces.json"])
    r = json.loads(fs["recording.json"])
    S = b["states"]
    A = b["input_symbols"]
    O = {}
    T = b["traces"]
    for t in T:
        assert O.setdefault((t["start"], t["inputs"][0]), t["outputs"][0]) == t["outputs"][0]
    N = {}
    for it in range(4):
        V = collections.defaultdict(collections.Counter)
        for t in T:
            for z in S:
                w = 0
                if len(t["inputs"]) == 1:
                    w = 3 * (z == t["end"])
                else:
                    w = O[z, t["inputs"][1]] == t["outputs"][1]
                    if N:
                        s = z
                        for i in range(1, len(t["inputs"])):
                            if i > 1:
                                w += O[s, t["inputs"][i]] == t["outputs"][i]
                            s = N[s, t["inputs"][i]]
                        w += s == t["end"]
                V[t["start"], t["inputs"][0]][z] += w
        N = {k: v.most_common(1)[0][0] for k, v in V.items()}
    er = collections.Counter()
    for t in T:
        s = t["start"]
        for i, (a, o) in enumerate(zip(t["inputs"], t["outputs"])):
            er[i, O[s, a] == o] += 1
            s = N[s, a]
        er["end", s == t["end"]] += 1
    s = r["initial"]
    out = ""
    for y in r["encoded"]:
        a = [a for a in A if O[s, a] == y]
        assert len(a) == 1
        out += a[0]
        s = N[s, a[0]]
    tb = "\n".join((f"{s},{a},{O[s, a]},{N[s, a]}" for s in S for a in A))
    return out + "|" + hashlib.sha256(tb.encode()).hexdigest()


def ghost(fs):
    c = json.loads(fs["calibration.json"])
    A = json.loads(fs["instrument-a.json"])
    B = json.loads(fs["instrument-b.json"])
    perm = [
        max(
            range(8),
            key=lambda i: sum((p["canonical"][i] == p["sensor_b"][j] for p in c["feature_pairs"])),
        )
        for j in range(8)
    ]
    q = c["quantum"]
    lo, hi = c["bias_bounds"]
    sc = [
        (sum(((g * r["level"] + b) // q * q == r["reading"] for r in c["gain_calibration"])), g, b)
        for g in c["gain_options"]
        for b in range(lo, hi + 1)
    ]
    mx = max(sc)[0]
    GB = [s[1:] for s in sc if s[0] == mx]
    P = 1000003
    random.seed(1)
    R = A["rows"]
    collections.Counter()
    seen = {}
    for t in range(40000):
        s = random.sample(R, 9)
        x = gauss([[1] + [v % P for v in r["features"]] + [r["reading"] % P] for r in s], P)
        x = [v - P if v > P // 2 else v for v in x]
        if any((abs(v) > 200 for v in x)):
            continue
        x = tuple(x)
        if x in seen:
            continue
        seen[x] = sum(
            (x[0] + sum((a * b for a, b in zip(x[1:], r["features"]))) == r["reading"] for r in R)
        )
        if len([1 for v in seen.values() if v > 12]) >= 2 and t > 20000:
            break
    top = sorted(seen.items(), key=lambda t: -t[1])[:4]
    res = []
    for x, n in top:
        for g, b in GB:
            bad = []
            for r in B["rows"]:
                f = [0] * 8
                for j, i in enumerate(perm):
                    f[i] = r["features"][j]
                m = x[0] + sum((u * v for u, v in zip(x[1:], f)))
                if (g * m + b) // q * q != r["reading"]:
                    bad.append(r["id"])
            res.append((len(bad), x, g, b, bad))
    res.sort()
    good = [r for r in res if r[0] == B["bad_count"]]
    assert len(good) == 1
    _, x, g, b, bad = good[0]
    ba = [
        r["id"]
        for r in R
        if x[0] + sum((u * v for u, v in zip(x[1:], r["features"]))) != r["reading"]
    ]
    assert len(ba) == A["bad_count"]
    return (
        ",".join(map(str, x))
        + "|"
        + ",".join(map(str, perm))
        + f"|{g},{b}|"
        + ",".join(sorted(ba + bad))
    )


def logbook(fs):
    H = json.loads(fs["headers.json"])
    F = {m: json.loads(fs[m + ".json"])["fragments"] for m in ("amber", "obsidian")}
    off = {
        m: collections.Counter(
            (x["raw"] - x["trusted"] for x in H["clock_calibration"] if x["medium"] == m)
        ).most_common(1)[0]
        for m in F
    }
    ix = {m: collections.defaultdict(list) for m in F}
    for m in F:
        for f in F[m]:
            for d in range(-2, 3):
                ix[m][f["raw_time"] - off[m][0] + d].append(f["fragment"])
    V = {}
    for h in H["headers"]:
        for a in ix["amber"][h["time"]]:
            for o in ix["obsidian"][h["time"]]:
                if (
                    hashlib.sha256(
                        f"{h['id']}|{h['sequence']}|{h['time']}|{a + o}|{h['parent']}".encode()
                    ).hexdigest()
                    == h["digest"]
                ):
                    V[h["digest"]] = (h, a + o)
    cur = H["terminal"]
    C = []
    while cur != H["genesis"]:
        C.append(V[cur])
        cur = V[cur][0]["parent"]
    C.reverse()
    return (
        ",".join((c[0]["id"] for c in C))
        + "|"
        + hashlib.sha256("".join((c[1] for c in C)).encode()).hexdigest()
    )


def inter(b):
    P = 1000003
    R = b["rows"]
    n = b["features"]
    len(R) - b["corrupt_rows"]
    random.seed(2)
    prs = list(itertools.combinations(range(n), 2))
    D = {}
    for p in prs:
        D[p] = [
            [1] + r["features"] + [r["features"][p[0]] * r["features"][p[1]]] + [r["output"]]
            for r in R
        ]
    for t in range(3000):
        s = random.sample(range(len(R)), 8)
        for p in prs:
            x = gauss([[v % P for v in D[p][i]] for i in s], P)
            x = [v - P if v > P // 2 else v for v in x]
            if any((abs(v) > b["bound"] for v in x)):
                continue
            bad = [r["id"] for r, d in zip(R, D[p]) if sum((u * v for u, v in zip(x, d))) != d[-1]]
            if len(bad) <= b["corrupt_rows"]:
                return f"{p[0]},{p[1]}|{','.join(map(str, x))}|{','.join(sorted(bad))}"


def road(b):
    C = b["constraints"]
    N = sorted({x for c in C for x in c[:2]})
    random.seed(3)
    bb = None
    adj = collections.defaultdict(list)
    for a, z, d in C:
        adj[a].append((z, d))
        adj[z].append((a, -d))
    for t in range(5000):
        E = C[:]
        random.shuffle(E)
        par = {x: (x, 0) for x in N}

        def f(x):
            o = 0
            while par[x][0] != x:
                o += par[x][1]
                x = par[x][0]
            return (x, o)

        for a, z, d in E:
            ra, oa = f(a)
            rz, oz = f(z)
            if ra != rz:
                par[rz] = (ra, oa + d - oz)
        pos = {x: f(x)[1] for x in N}
        for _ in range(8):
            for x in N:
                pos[x] = collections.Counter((pos[y] - d for y, d in adj[x])).most_common(1)[0][0]
        bad = sum((pos[z] - pos[a] != d for a, z, d in C))
        if bb is None or bad < bb[0]:
            bb = (bad, pos)
        if bad == 6:
            break
    p = bb[1]
    for sg in (1, -1):
        s = ",".join(sorted(N, key=lambda x: sg * p[x]))
        if ok(s, b):
            return s


def mirrors(fs):
    b = json.loads(fs["bench.json"])
    m = json.loads(fs["mirrors.json"])
    lo, hi = b["prime_interval"]
    pr = [p for p in range(lo, hi + 1) if all((p % d for d in range(2, 257)))]
    p = max(pr, key=lambda p: sum(((x * y + z - r) % p == 0 for x, y, z, r in b["register_tests"])))
    T = b["tag_calibration"]
    C = collections.Counter()
    for i in range(len(T)):
        for j in range(i):
            g = (T[i][1] - T[j][1]) * pow(T[i][0] - T[j][0], -1, p) % p
            C[g, (T[i][1] - g * T[i][0]) % p] += 1
    (g, bi), n = C.most_common(1)[0]
    iv = pow(g, -1, p)
    d = m["degree"]
    e = m["corrupted_pairs"]
    X = [(r["tag"] - bi) * iv % p for r in m["rows"]]
    S = bw([(x, sum(r["pair"]) % p) for x, r in zip(X, m["rows"])], d + 1, e, p)
    Q = bw([(x, r["pair"][0] * r["pair"][1] % p) for x, r in zip(X, m["rows"])], 2 * d + 1, e, p)
    ev = lambda c, x: sum((v * pow(x, i, p) for i, v in enumerate(c))) % p
    bad = sorted((x for x, r in zip(X, m["rows"]) if ev(S, x) != sum(r["pair"]) % p))
    bad2 = sorted((x for x, r in zip(X, m["rows"]) if ev(Q, x) != r["pair"][0] * r["pair"][1] % p))
    assert bad == bad2 and len(bad) == e
    D = [-4 * v % p for v in Q]
    for i, u in enumerate(S):
        for j, v in enumerate(S):
            D[i + j] = (D[i + j] + u * v) % p
    l = next((x for x in range(p) if x * x % p == D[2 * d]))
    h = [0] * (d + 1)
    h[d] = l
    i2 = pow(2 * l, -1, p)
    for k in range(d - 1, -1, -1):
        s = D[d + k] - sum((h[i] * h[d + k - i] for i in range(k + 1, d)))
        h[k] = s * i2 % p
    for k in range(2 * d + 1):
        assert sum((h[i] * h[k - i] for i in range(d + 1) if 0 <= k - i <= d)) % p == D[k]
    t = pow(2, -1, p)
    F = sorted([[(s + q) * t % p for s, q in zip(S, h)], [(s - q) * t % p for s, q in zip(S, h)]])
    return (
        f"{p},{g},{bi}|"
        + "|".join((",".join(map(str, v)) for v in F))
        + "|"
        + ",".join(map(str, bad))
    )


def lanes(fs):
    c = json.loads(fs["card.json"])
    w = c["width"]
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in c["calibration"]]
    mp = []
    for j in range(w):
        mp.append(
            max(
                (
                    (collections.Counter((a[i] ^ b[j] for a, b in cal)).most_common(1)[0][::-1], i)
                    for i in range(w)
                )
            )
        )
    la = [fs[f"lanes/{j}.bin"] for j in range(w)]
    n = len(la[0])
    o = bytearray(n * w)
    for j, ((cn, k), i) in enumerate(mp):
        for r in range(n):
            o[r * w + i] = la[j][r] ^ k
    o = bytes(o[: c["size"]])
    return o[256:304].decode()


def film(fs):
    c = json.loads(fs["card.json"])
    v = fs["film.ppm"]
    W, H = (c["width"], c["height"])
    px = v[-W * H * 3 :]
    pr = {x["nibble"]: sorted(x["samples"])[1] for x in c["calibration"]}
    n = []
    for y in range(H):
        r = [min(pr, key=lambda k: abs(pr[k] - px[(y * W + x) * 3])) for x in range(W)]
        s = c["row_left_shifts"][y]
        n += r[-s:] + r[:-s] if s else r
    o = bytes((n[i] << 4 | n[i + 1] for i in range(0, len(n) - 1, 2)))[: c["size"]]
    return o[256:304].decode()


def chron(b):
    E = b["events"]
    n = len(E)
    m = cp_model.CpModel()
    p = {e: m.NewIntVar(0, n - 1, e) for e in E}
    m.AddAllDifferent(list(p.values()))
    for x, y in b["precedence"]:
        m.Add(p[x] < p[y])
    for g in b["groups"]:
        M = sorted(g["members"])
        m.Add(sum((p[e] for e in M)) == g["slot_sum"])
        m.Add(sum(((i + 1) * p[e] for i, e in enumerate(M))) == g["weighted"])
    R = []
    cnt = [0]

    class C(cp_model.CpSolverSolutionCallback):

        def on_solution_callback(s):
            cnt[0] += 1
            o = ",".join(sorted(E, key=lambda e: s.Value(p[e])))
            if zlib.crc32(o.encode()) == b["order_crc32"]:
                R.append(o)

    s = cp_model.CpSolver()
    s.parameters.enumerate_all_solutions = True
    s.parameters.num_workers = 1
    s.parameters.max_time_in_seconds = 200
    s.Solve(m, C())
    return R[0]


def homo(b):
    return next((f"{x},{y}" for x in range(1, 12) for y in range(1, 12) if ok(f"{x},{y}", b)))


def proj(b):
    w, h = (b["width"], b["height"])
    m = cp_model.CpModel()
    X = [m.NewIntVar(0, b["max_cell"], "") for _ in range(w * h)]
    for r in range(h):
        m.Add(sum(X[r * w : r * w + w]) == b["row_totals"][r])
    for c in range(w):
        m.Add(sum(X[c::w]) == b["column_totals"][c])
    B = []
    for q in b["measurements"]:
        z = m.NewBoolVar("")
        m.Add(sum((a * x for a, x in zip(q["mask"], X))) == q["reading"]).OnlyEnforceIf(z.Not())
        B.append(z)
    m.Add(sum(B) <= b["faults"])
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = 400
    s.Solve(m)
    v = [s.Value(x) for x in X]
    bad = sorted(
        (
            q["id"]
            for q in b["measurements"]
            if sum((a * x for a, x in zip(q["mask"], v))) != q["reading"]
        )
    )
    return "".join(map(str, v)) + "|" + ",".join(bad)


def align(b):
    A = b["first"]
    B = b["second"]
    S = b["substitution"]
    D = b["deletion"]
    I = b["insertion"]
    n, m = (len(A), len(B))
    C = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            o = []
            if i < n:
                o.append(D[A[i]] + C[i + 1][j])
            if j < m:
                o.append(I[B[j]] + C[i][j + 1])
            if i < n and j < m:
                o.append(S[A[i]][B[j]] + C[i + 1][j + 1])
            C[i][j] = min(o) if o else 0
    i = j = 0
    s = ""
    while i < n or j < m:
        if i < n and C[i][j] == D[A[i]] + C[i + 1][j]:
            s += "D"
            i += 1
        elif j < m and C[i][j] == I[B[j]] + C[i][j + 1]:
            s += "I"
            j += 1
        else:
            s += "M"
            i += 1
            j += 1
    return f"{C[0][0]}|{s}"


def stream(fs):
    json.loads(fs["card.json"])
    G = {}
    for k, v in fs.items():
        if not k.startswith("blocks"):
            continue
        sq, pc, ln, cr = struct.unpack(">HIHI", v[:12])
        d = v[12:]
        if len(d) != ln:
            continue
        p = 0
        o = bytearray()
        for y in d:
            p = y ^ p ^ (pc ^ sq * 41) & 255
            o.append(p)
        if zlib.crc32(o) == cr:
            G[sq, pc] = (cr, bytes(o))
    s = 0
    p = 0
    o = b""
    while (s, p) in G:
        p, x = G[s, p]
        o += x
        s += 1
    return o[256:304].decode()


def anf(b):
    random.seed(1)
    ex = b["examples"]
    w = b["width"]
    mon = [()] + [(i,) for i in range(w)] + list(itertools.combinations(range(w), 2))
    n = len(mon)
    ft = lambda x: sum((1 << k for k, m in enumerate(mon) if all((x >> i & 1 for i in m))))
    F = [ft(x) for x in range(256)]
    T = [0] * 256
    for bit in range(w):
        R = [(F[x], y >> bit & 1) for x, y in ex]
        best = (999, 0)
        for t in range(6000):
            random.shuffle(R)
            pv = {}
            for f, v in R:
                r = f | v << n
                for p, q in pv.items():
                    if r >> p & 1:
                        r ^= q
                lo = r & (1 << n) - 1
                if lo:
                    p = lo.bit_length() - 1
                    for k in pv:
                        if pv[k] >> p & 1:
                            pv[k] ^= r
                    pv[p] = r
                    if len(pv) == n:
                        break
            c = sum(((q >> n & 1) << p for p, q in pv.items()))
            e = sum((bin(c & f).count("1") & 1 != v for f, v in R))
            best = min(best, (e, c))
            if best[0] <= len(ex) * 0.08:
                break
        for x in range(256):
            T[x] |= (bin(best[1] & F[x]).count("1") & 1) << bit
    m = "".join((chr(T.index(y)) for y in b["ciphertext"]))
    return m + "|" + bytes(T).hex()


def cong(b):
    res = None
    M = 1
    for t in b["tables"]:
        p = t["p"]
        R = t["rows"]
        random.seed(1)
        S = set()
        for c in itertools.combinations(R, 5):
            x = tuple(gauss([list(r) for r in c], p))
            if (
                x not in S
                and sum((sum((u * v for u, v in zip(x, r))) % p != r[5] % p for r in R)) == 3
            ):
                S.add(x)
                break
        x = S.pop()
        res = (
            list(x)
            if res is None
            else [r + M * ((y - r) * pow(M, -1, p) % p) for r, y in zip(res, x)]
        )
        M *= p
    s = ",".join(map(str, res))
    return s


def color(b):
    C = b["costs"]
    n = len(C)
    k = len(C[0])
    N = [set() for _ in C]
    for x, y in b["edges"]:
        N[x].add(y)
        N[y].add(x)
    best = [10**9, None]
    mn = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        mn[i] = mn[i + 1] + min(C[i])
    a = [0] * n

    def rec(i, c):
        lb = c
        for v in range(i, n):
            av = [C[v][q] for q in range(k) if all((a[u] != q for u in N[v] if u < i))]
            if not av:
                return
            lb += min(av)
        if lb >= best[0]:
            return
        if i == n:
            best[:] = [c, a[:]]
            return
        for q in range(k):
            if all((a[u] != q for u in N[i] if u < i)):
                a[i] = q
                rec(i + 1, c + C[i][q])

    rec(0, 0)
    return f"{best[0]}|{''.join(map(str, best[1]))}"


def echoes(fs):
    c = json.loads(fs["directory-card.json"])
    V = collections.defaultdict(set)
    for k, v in fs.items():
        if not k.startswith("frag"):
            continue
        for rev in "AB":
            if rev == "A":
                pt, o, l, cr = struct.unpack("<BBHI", v[:8])
            else:
                cr, o, pt, l = struct.unpack(">IBBH", v[:8])
            d = v[8:]
            if len(d) != l or l % 2:
                continue
            d = bytes((x ^ (pt ^ o * 29) & 255 for x in d))
            r = bytearray()
            bad = False
            for i in range(0, l, 2):
                n, x = (d[i], d[i + 1]) if rev == "A" else (d[i + 1], d[i])
                if n == 0:
                    bad = True
                    break
                r += bytes([x]) * n
            if bad:
                continue
            p = 0
            t = bytearray()
            for x in r:
                p ^= x
                t.append(p)
            if zlib.crc32(t) == cr:
                V[o, pt].add((cr, bytes(t)))
    R = []
    cnt = [0]
    n = c["blocks"]
    good = [None] * n
    good[n - 1] = {c["terminal_crc32"]}
    for i in range(n - 2, -1, -1):
        tags = {
            pt for (o, pt), s in V.items() if o == (i + 1) % 8 for cr, _ in s if cr in good[i + 1]
        }
        good[i] = {cr for (o, pt), s in V.items() if o == i % 8 for cr, _ in s if cr & 255 in tags}

    def rec(i, tag, ac):
        if i == n:
            cnt[0] += 1
            t = b"".join(ac)
            if hashlib.sha256(t).hexdigest() == c["archive_sha256"]:
                R.append(t)
            return
        if R or cnt[0] > 10**6:
            return
        for cr, t in V.get((i % 8, tag), ()):
            if cr in good[i]:
                rec(i + 1, cr & 255, ac + [t])

    rec(0, 0, [])
    return R[0].decode()


def datum(fs):
    c = json.loads(fs["relative-control.json"])
    b = json.loads(fs["beacon-ranges.json"])
    T = {c["global_frame"]: [(0, 1, 0), (1, 1, 0), (2, 1, 0)]}
    ap = lambda f, p: tuple((k * p[j] + t for j, k, t in T[f]))
    pr = collections.defaultdict(list)
    for t in c["ties"]:
        pr[t["a"], t["b"]].append((t["a_local"], t["b_local"], t["id"]))
    bad = []
    while len(T) < len(c["frames"]):
        for (a, z), v in pr.items():
            if (a in T) == (z in T):
                continue
            if a in T:
                kn, new, P = (a, z, [(x, y) for x, y, _ in v])
            else:
                kn, new, P = (z, a, [(y, x) for x, y, _ in v])
            tr = []
            for k in range(3):
                o = []
                for j in range(3):
                    for s in c["scales"]:
                        for sg in (1, -1):
                            ((t, n),) = collections.Counter(
                                (ap(kn, x)[k] - s * sg * y[j] for x, y in P)
                            ).most_common(1)
                            o.append((n, j, s * sg, t))
                o.sort()
                tr.append(o[-1][1:])
            T[new] = tr
    for (a, z), v in pr.items():
        q = [i for x, y, i in v if ap(a, x) != ap(z, y)]
        assert len(q) == 3, q
        bad += q
    S = [(s["id"], ap(s["frame"], s["local"]), s["squared_range"]) for s in b["stations"]]
    P = (1 << 61) - 1
    random.seed(1)
    best = {}
    for t in range(6000):
        q = random.sample(S, 4)
        _, p0, r0 = q[0]
        M = [
            [2 * (p[k] - p0[k]) % P for k in range(3)]
            + [(sum((v * v for v in p)) - r - sum((v * v for v in p0)) + r0) % P]
            for _, p, r in q[1:]
        ]
        x = tuple((v - P if v > P // 2 else v for v in gauss(M, P)))
        if any((abs(v) > 1500 for v in x)) or x in best:
            continue
        best[x] = sum((sum(((u - v) ** 2 for u, v in zip(x, p))) == r for _, p, r in S))
    top = sorted(best.items(), key=lambda t: -t[1])[:3]
    x = top[0][0]
    assert top[0][1] == b["genuine_ranges"]
    br = sorted((i for i, p, r in S if sum(((u - v) ** 2 for u, v in zip(x, p))) != r))
    return ",".join(map(str, x)) + "|" + ",".join(sorted(bad)) + "|" + ",".join(br)


def net(b):
    N = b["nodes"]
    n = len(N)
    lc = b["label_calibration"]
    pm = [max(range(n), key=lambda i: sum((a[i] == z[j] for a, z in lc))) for j in range(n)]
    P = 1000003
    random.seed(1)
    A = [None] * n
    T = b["probe_tests"]
    for j in range(n):
        while A[pm[j]] is None:
            s = random.sample(T, n + 3)
            x = gauss([[v % P for v in t["probe"]] + [t["measured"][j] % P] for t in s[:n]], P)
            if (
                all((v in (0, 1) for v in x))
                and sum(
                    (sum((u * v for u, v in zip(x, t["probe"]))) != t["measured"][j] for t in T)
                )
                <= b["max_corrupt_per_channel"]
            ):
                A[pm[j]] = x
    assert all((A[i][j] == A[j][i] for i in range(n) for j in range(n))) and (
        not any((A[i][i] for i in range(n)))
    )
    return (
        ",".join((f"{N[i]}>{N[j]}" for i in range(n) for j in range(i + 1, n) if A[i][j]))
        + "|"
        + ",".join(map(str, pm))
    )


def aff(b):
    p = b["p"]
    R = b["probes"]
    n = 6
    random.seed(1)
    A = []
    for j in range(n):
        while 1:
            s = random.sample(R, n + 1)
            x = gauss([[1] + r[0] + [r[1][j]] for r in s], p)
            if (
                sum(((x[0] + sum((u * v for u, v in zip(x[1:], r[0])))) % p != r[1][j] for r in R))
                <= 5
            ):
                break
        A.append(x)
    o = []
    for t in b["target"]:
        o += gauss([A[j][1:] + [(t[j] - A[j][0]) % p] for j in range(n)], p)
    while o[-1] == 0:
        o.pop()
    return "".join(map(chr, o))


def circ(b):
    p = b["p"]
    n = 17
    C = collections.Counter()
    for x, y in b["probes"]:
        C[tuple(gauss([[x[(i - k) % n] for k in range(n)] + [y[i]] for i in range(n)], p))] += 1
    k, c = C.most_common(1)[0]
    o = []
    for y in b["target"]:
        o += gauss([[k[(i - j) % n] for j in range(n)] + [y[i]] for i in range(n)], p)
    while o[-1] == 0:
        o.pop()
    return "".join(map(chr, o))


def datum2(fs):
    c = json.loads(fs["control-points.json"])
    b = json.loads(fs["surveys.json"])
    F = collections.defaultdict(list)
    for t in c["ties"]:
        F[t["frame"]].append(t)
    T = {}
    bad = []
    for f, ts in F.items():
        C = collections.Counter()
        for s in c["scales"]:
            for pm in ((0, 1), (1, 0)):
                for sg in itertools.product((1, -1), repeat=2):
                    for t in ts:
                        C[
                            s,
                            pm,
                            sg,
                            tuple((t["global"][k] - s * sg[k] * t["local"][pm[k]] for k in (0, 1))),
                        ] += 1
        (s, pm, sg, o), n = C.most_common(1)[0]
        assert n == c["valid_per_frame"]
        T[f] = lambda p, s=s, pm=pm, sg=sg, o=o: tuple(
            (s * sg[k] * p[pm[k]] + o[k] for k in (0, 1))
        )
        bad += [t["id"] for t in ts if T[f](t["local"]) != tuple(t["global"])]
    S = [(s["id"], T[s["frame"]](s["local"]), s["square_range"]) for s in b["stations"]]
    C = collections.Counter()
    lim = b["limit"]
    for i, p, r in S:
        for x in range(-lim, lim + 1):
            d = r - (x - p[0]) ** 2
            if d < 0:
                continue
            q = math.isqrt(d)
            if q * q == d:
                for y in {p[1] + q, p[1] - q}:
                    if abs(y) <= lim:
                        C[x, y] += 1
    (x, y), n = C.most_common(1)[0]
    return (
        f"{x},{y}|"
        + ",".join(sorted(bad))
        + "|"
        + ",".join(sorted((i for i, p, r in S if (x - p[0]) ** 2 + (y - p[1]) ** 2 != r)))
    )


def textile(fs):
    c = json.loads(fs["archive-card.json"])
    k = json.loads(fs["codec-calibration.json"])
    W = {
        w["index"]: collections.Counter(w["observations"]).most_common(1)[0][0]
        for w in k["witnesses"]
    }
    tab = [W[i] for i in range(len(W))]
    V = []
    for n, v in fs.items():
        if not n.startswith("weaves"):
            continue
        cr, sz, par = struct.unpack(">IHB", v[:7])
        d = v[7:]
        if len(d) % 2 or 0 in d[::2]:
            continue
        ix = b"".join((bytes([d[i + 1]]) * d[i] for i in range(0, len(d), 2)))
        if len(ix) != sz or max(ix) >= len(tab):
            continue
        t = tab[:]
        o = []
        for i in ix:
            x = t.pop(i)
            t.insert(0, x)
            o.append(x)
        order = sorted(range(sz), key=lambda i: o[i])
        for r in range(sz):
            j = order[r]
            s = bytearray()
            for _ in range(sz):
                s.append(o[j])
                j = order[j]
            if zlib.crc32(s) == cr:
                V.append((s[:3].decode(), par, cr, bytes(s)))
                break
    P = c["parts"]
    ix = collections.defaultdict(list)
    for v in set(V):
        ix[v[0], v[1]].append(v)
    R = []

    def rec(i, par, ac):
        if i == P:
            if ac[-1][2] == c["terminal_crc32"]:
                R.append(ac)
            return
        for v in ix.get(("%02d|" % i, par), ()):
            rec(i + 1, v[2] & 255, ac + [v])

    rec(0, 0, [])
    for a in R:
        f = b"".join((v[3] for v in a))
        m = b"".join((v[3][3:] for v in a))
        if c["archive_sha256"] in (
            hashlib.sha256(f).hexdigest(),
            hashlib.sha256(m).hexdigest(),
            hashlib.sha256(b"\n".join((v[3] for v in a))).hexdigest(),
        ):
            return m.decode()


def itin(b):
    C = b["costs"]
    n = len(C)
    pre = [0] * n
    for x, y in b["precedence"]:
        pre[y] |= 1 << x
    full = (1 << n) - 1

    @functools.lru_cache(None)
    def f(u, m):
        if m == full:
            return 0 if u == n - 1 else 10**9
        if u == n - 1:
            return 10**9
        return min(
            (
                C[u][v] + f(v, m | 1 << v)
                for v in range(n)
                if not m >> v & 1 and C[u][v] is not None and (pre[v] & ~m == 0)
            ),
            default=10**9,
        )

    u, m = (0, 1)
    o = [0]
    t = f(0, 1)
    while m != full:
        for v in range(n):
            if (
                not m >> v & 1
                and C[u][v] is not None
                and (pre[v] & ~m == 0)
                and (C[u][v] + f(v, m | 1 << v) == f(u, m))
            ):
                u = v
                m |= 1 << v
                o.append(v)
                break
    return f"{t}|{','.join(map(str, o))}"


def clocks(b):
    G = collections.defaultdict(list)
    for c, x, y in b["tie_points"]:
        G[c].append((x, y))
    Q = {}
    for c, P in G.items():
        best = (0,)
        for q in itertools.combinations(P, 3):
            (x0, y0), (x1, y1), (x2, y2) = q
            if len({x0, x1, x2}) < 3:
                continue
            d1 = Fr(y1 - y0, x1 - x0)
            d2 = Fr(y2 - y1, x2 - x1)
            a = (d2 - d1) / (x2 - x0)
            if a.denominator > 1 or a <= 0:
                continue
            B = d1 - a * (x0 + x1)
            if B.denominator > 1:
                continue
            k = y0 - a * x0 * x0 - B * x0
            n = sum((a * x * x + B * x + k == y for x, y in P))
            best = max(best, (n, int(a), int(B), int(k)))
        Q[c] = best[1:]
    o = []
    for c, y in b["targets"]:
        a, B, k = Q[c]
        x = [x for x in range(100000) if a * x * x + B * x + k == y]
        assert len(x) == 1
        o.append(x[0])
    s = ",".join(map(str, o))
    return s


def ed(a, b):
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        q = [i]
        for j, y in enumerate(b, 1):
            q.append(min(p[j] + 1, q[-1] + 1, p[j - 1] + (x != y)))
        p = q
    return p[-1]


def insc(b):
    n = b["original_length"]
    A = b["alphabet"]
    o = []
    ck = [k for k in b["records"][0] if "crc" in k][0]
    for r in sorted(b["records"], key=lambda r: r["index"]):
        S = set()
        for c in sorted(r["copies"], key=len, reverse=True):
            base = (
                {c[:i] + c[i + 1 :] for i in range(len(c))}
                if len(c) == n + 1
                else {c[:i] + x + c[i:] for i in range(n) for x in A}
            )
            for z in base:
                for i in range(n):
                    for x in A:
                        w = z[:i] + x + z[i + 1 :]
                        if zlib.crc32(w.encode()) == r[ck] and all(
                            (ed(w, q) <= 2 for q in r["copies"])
                        ):
                            S.add(w)
            if S:
                break
        assert len(S) == 1, (r, S)
        o += S
    return "".join(o)


def rig(b):
    J = b["jobs"]
    Cw = b["crews"]
    n = len(J)
    O = []
    for c, w in enumerate(Cw):
        l = []
        for i in range(n):
            for j in range(n):
                f = b["fees"][c]
                if (
                    i == j
                    or f[i] is None
                    or f[j] is None
                    or (b["transfer_time"][i][j] is None)
                    or (b["transfer_fee"][i][j] is None)
                ):
                    continue
                s = max(J[i]["earliest"], w["ready"] + b["initial_travel"][c][i])
                e = s + J[i]["duration"]
                s2 = max(J[j]["earliest"], e + b["transfer_time"][i][j])
                e2 = s2 + J[j]["duration"]
                if e > J[i]["latest_finish"] or e2 > J[j]["latest_finish"]:
                    continue
                r = 0
                if J[i]["equipment"]:
                    r |= (1 << J[i]["duration"]) - 1 << s
                if J[j]["equipment"]:
                    r |= (1 << J[j]["duration"]) - 1 << s2
                l.append(
                    (
                        (i, j),
                        1 << i | 1 << j,
                        r,
                        f[i]
                        + f[j]
                        + b["transfer_fee"][i][j]
                        + b["initial_travel"][c][i] * b["travel_charge"],
                    )
                )
        O.append(l)

    @functools.lru_cache(None)
    def f(c, m, r):
        if c == len(Cw):
            return (0, ())
        B = (10**9, ())
        for p, jm, rm, k in O[c]:
            if m & jm or r & rm:
                continue
            q = f(c + 1, m | jm, r | rm)
            if q[0] < 10**9:
                B = min(B, (q[0] + k, (p,) + q[1]))
        return B

    c, v = f(0, 0, 0)
    return "|".join((f"{w['id']}:{J[i]['id']}>{J[j]['id']}" for w, (i, j) in zip(Cw, v))) + f"|{c}"


def prism(fs):
    c = json.loads(fs["calibration.json"])
    k = json.loads(fs["capture.json"])
    p = c["modulus"]
    n = 6
    pm = [
        max(
            range(n),
            key=lambda i: sum((l["canonical"][i] == l["exported"][j] for l in c["channel_labels"])),
        )
        for j in range(n)
    ]
    un = lambda e: [e[pm.index(i)] for i in range(n)]
    S = [(s["id"], s["stimulus"], un(s["exported"])) for s in c["samples"]]
    random.seed(1)
    ev = lambda A, x: [(a[0] + sum((u * v for u, v in zip(a[1:], x)))) % p for a in A]
    while 1:
        q = random.sample(S, 8)
        A = [gauss([[1] + x + [y[j]] for _, x, y in q], p) for j in range(n)]
        bad = [i for i, x, y in S if ev(A, x) != y]
        if len(bad) <= c["sample_faults"]:
            break
    pv = k["initial_feedback"]
    o = ""
    for b in k["blocks"]:
        y = un(b)
        u = gauss([A[j][1:] + [(y[j] - A[j][0]) % p] for j in range(n)], p)
        o += "".join((k["alphabet"][(a - z) % p] for a, z in zip(u, pv)))
        pv = y
    return o + "|" + ",".join(sorted(bad))


def power(b):
    inv = {z: y for _, y, z in b["probes"]}
    s = ",".join((str(inv[t]) for t in b["target"]))
    return s


def phase(b):
    p = b["modulus"]
    N = b["nodes"]
    adj = collections.defaultdict(list)
    a0, v0 = b["anchor"]
    for r in b["readings"]:
        adj[r["a"]].append((r["b"], r["delta"]))
        adj[r["b"]].append((r["a"], -r["delta"]))
    d0 = {y: d for y, d in adj[a0]}
    P = {a0: v0}
    for x in N:
        if x == a0:
            continue
        C = collections.Counter(((v0 + d0[y] - d) % p for y, d in adj[x] if y in d0))
        C[(v0 + d0[x]) % p] += 1
        P[x] = C.most_common(1)[0][0]
    for _ in range(10):
        for x in N:
            if x != a0:
                P[x] = collections.Counter(((P[y] - d) % p for y, d in adj[x])).most_common(1)[0][0]
    bad = sorted((r["id"] for r in b["readings"] if (P[r["b"]] - P[r["a"]] - r["delta"]) % p))
    assert len(bad) == b["faults"]
    return ",".join((str(P[x]) for x in N)) + "|" + ",".join(bad)


def clouds(b):
    G = b["global"]
    o = []
    for s in sorted(b["scans"], key=lambda s: s["id"]):
        B = []
        for pm in itertools.permutations(range(3)):
            for sg in itertools.product((1, -1), repeat=3):
                C = collections.Counter(
                    (
                        tuple((g[k] - sg[k] * q[pm[k]] for k in range(3)))
                        for g in G
                        for q in s["points"]
                    )
                )
                t, n = C.most_common(1)[0]
                B.append((n, pm, sg, t))
        B.sort()
        assert B[-1][0] == b["matching_points"]
        n, pm, sg, t = B[-1]
        o.append(f"{s['id']}:" + ",".join(map(str, pm + sg + t)))
    return ";".join(o)


def foundry(b):
    W, H = (b["width"], b["height"])
    hol = {tuple(x) for x in b["holes"]}
    free = [(x, y) for y in range(H) for x in range(W) if (x, y) not in hol]
    ix = {c: i for i, c in enumerate(free)}
    PL = {}
    for k, cs in b["pieces"].items():
        S = set()
        a = tuple(b["anchors"][k])
        for r in range(8):
            q = []
            for x, y in cs:
                if r & 4:
                    x = -x
                for _ in range(r & 3):
                    x, y = (-y, x)
                q.append((x, y))
            for u in q:
                p = frozenset(((x - u[0] + a[0], y - u[1] + a[1]) for x, y in q))
                if all((c in ix for c in p)):
                    S.add(p)
        PL[k] = [(p, sum((1 << ix[c] for c in p))) for p in S]
    full = (1 << len(free)) - 1
    sol = []

    def rec(occ, left, ac):
        if not left:
            if occ == full:
                sol.append(dict(ac))
            return
        b_ = None
        for k in left:
            o = [(k, p, m) for p, m in PL[k] if not m & occ]
            if b_ is None or len(o) < len(b_):
                b_ = o
            if not o:
                return
        c = [[] for _ in free]
        for k in left:
            for p, m in PL[k]:
                if not m & occ:
                    for z in p:
                        c[ix[z]].append((k, p, m))
        for i, l in enumerate(c):
            if not occ >> i & 1 and len(l) < len(b_):
                b_ = l
        for k, p, m in b_:
            ac.append((k, p))
            rec(occ | m, left - {k}, ac)
            ac.pop()

    rec(0, frozenset(PL), [])
    s = sol[0]
    return "|".join(
        (
            f"{k}:" + ",".join((f"{x}.{y}" for x, y in sorted(s[k], key=lambda c: (c[1], c[0]))))
            for k in sorted(s)
        )
    )


def black(fs):
    g = json.loads(fs["gate-experiments.json"])
    b = json.loads(fs["network.json"])
    S = {}
    for q in g["gates"]:
        l = sorted(
            (
                (sum((int((t - a) % p < s) != o for t, o in q["observations"])), p, a, s)
                for p in range(g["period_range"][0], g["period_range"][1] + 1)
                for a in range(p)
                for s in range(1, p)
            )
        )
        S[q["gate"]] = l[0][1:]
    b["edges"] = [e[:8] + list(S[e[8]]) for e in b["edges"]]
    return ";".join((f"{k}:" + ",".join(map(str, S[k])) for k in sorted(S))) + "|" + transit(b)


def ledger(fs):
    B = json.loads(fs["balances.json"])
    C = json.loads(fs["clearing.json"])
    M = json.loads(fs["merchant.json"])
    off = {
        t: collections.Counter(
            (x["raw"] - x["trusted"] for x in C["clock_calibration"] if x["terminal"] == t)
        ).most_common(1)[0]
        for t in {x["terminal"] for x in C["clock_calibration"]}
    }

    def ded(l):
        d = {}
        for e in l:
            assert d.setdefault(e["id"], e) == e
        return list(d.values())

    P = ded(M["events"])
    R = ded(M["refunds"])
    K = ded(C["credits"])
    cv = lambda r, a: (2 * C["rates"][r][0] * a + C["rates"][r][1]) // (2 * C["rates"][r][1])
    G = collections.defaultdict(lambda: ([], []))
    for p in P:
        G[p["terminal"], p["auth"], p["rate"], cv(p["rate"], p["minor"])][0].append(p)
    for k in K:
        G[k["terminal"], k["auth"], k["rate"], k["settled_minor"]][1].append(
            (k["raw_time"] - off[k["terminal"]][0], k["id"], k)
        )
    bal = dict(B["opening"])
    D = {}
    pay = {p["id"]: p for p in P}
    for g, (a, z) in G.items():
        assert len(a) == len(z), (g, len(a), len(z))
        a.sort(key=lambda p: p["time"])
        z.sort(key=lambda x: x[0])
        for p, (t, _, k) in zip(a, z):
            assert t - p["time"] in (0, 1), (t, p)
            D[p["id"]] = k["destination"]
            bal[p["source"]] -= p["minor"]
            bal[k["destination"]] += k["settled_minor"]
        for x, y in zip(z, z[1:]):
            if x[0] == y[0] and x[2]["destination"] != y[2]["destination"]:
                pass
    for r in R:
        p = pay[r["payment"]]
        bal[p["source"]] += r["minor"]
        bal[D[p["id"]]] -= cv(p["rate"], r["minor"])
    bad = {a: B["reported_close"][a] - bal[a] for a in bal if B["reported_close"][a] != bal[a]}
    return ",".join((f"{a}:{bad[a]}" for a in sorted(bad)))


def weighted_parse(b):
    T = b["terminals"]
    n = len(T)
    R = b["rules"]
    LC = b["leaf_costs"]
    D = {}
    for i in range(n):
        D[i, i + 1] = {s: (LC[s][T[i]], f"{s}({T[i]})") for s in b["symbols"]}
    for w in range(2, n + 1):
        for i in range(n - w + 1):
            j = i + w
            d = {}
            for k in range(i + 1, j):
                L = D[i, k]
                Q = D[k, j]
                for p, l, r, c in R:
                    if l in L and r in Q:
                        v = (L[l][0] + Q[r][0] + c,)
                        if p not in d or v[0] <= d[p][0]:
                            v = (v[0], f"{p}({L[l][1]},{Q[r][1]})")
                            if p not in d or v < d[p]:
                                d[p] = v
            D[i, j] = d
    c, s = D[0, n][b["root"]]
    return f"{c}|{s}"


def residues(fs):
    c = json.loads(fs["captures.json"])
    k = json.loads(fs["channel-calibration.json"])
    cap = {r["channel"]: r["captured"] for r in c["records"]}
    R = []
    for ch in k["channels"]:
        p = ch["modulus"]
        T = ch["test_vectors"]
        C = collections.Counter()
        for (x, y), (u, v) in itertools.combinations(T, 2):
            if (x - u) % p:
                g = (y - v) * pow(x - u, -1, p) % p
                C[g, (y - g * x) % p] += 1
        (g, b), n = C.most_common(1)[0]
        assert sum(((g * x + b) % p == y for x, y in T)) >= len(T) - k["faults_per_channel"]
        R.append((ch["channel"], p, (cap[ch["channel"]] - b) * pow(g, -1, p) % p))
    for good in itertools.combinations(range(len(R)), 16):
        pass
        break
    random.seed(1)
    while 1:
        s = random.sample(R, 16)
        x, M = (0, 1)
        for _, p, r in s:
            x += M * ((r - x) * pow(M, -1, p) % p)
            M *= p
        if x < 2 ** c["bit_limit"]:
            bad = sorted((n for n, p, r in R if x % p != r))
            if len(bad) == c["faults"]:
                break
    return f"{x}|{','.join(bad)}"


def drift(b):
    G = collections.defaultdict(list)
    P = {}
    for r in b["calibration"]:
        G[r["device"]].append((r["reference"], r["raw"]))
    for d, T in sorted(G.items()):
        S = []
        for g in b["gain_options"]:
            for q in range(b["step_period_bounds"][0], b["step_period_bounds"][1] + 1):
                C = collections.Counter((y - g * t - t // q for t, y in T))
                S += [
                    (n, g, o, q)
                    for o, n in C.items()
                    if b["bias_bounds"][0] <= o <= b["bias_bounds"][1]
                ]
        S.sort()
        P[d] = S[-1][1:]
    E = []
    for e in b["events"]:
        g, o, q = P[e["device"]]
        t = int((e["raw"] - o) / (g + 1 / q))
        z = [u for u in range(t - 5, t + 6) if g * u + o + u // q == e["raw"]]
        assert len(z) == 1
        E.append((z[0], e["id"]))
    assert len({e[0] for e in E}) == len(E)
    return (
        ",".join((i for _, i in sorted(E)))
        + "|"
        + ";".join((f"{d}:{g},{o},{q}" for d, (g, o, q) in sorted(P.items())))
    )


def qap(b):
    D, P, I = (b[k] for k in ("distance", "placement", "interaction"))
    n = len(P)
    best = [10**9, None]

    def rec(i, cost, partial, free, sites):
        bound = cost
        for k in range(i, n):
            bound += min((partial[k][s] for s in free), default=0)
        if bound >= best[0]:
            return
        if i == n:
            best[:] = [cost, sites]
            return
        for s in free:
            if partial[i][s] >= 10**8:
                continue
            nxt = [
                [v + I[k][i] * D[t][s] for t, v in enumerate(partial[k])] if k > i else None
                for k in range(n)
            ]
            rec(i + 1, cost + partial[i][s], nxt, [t for t in free if t != s], sites + [s])

    start = [[10**9 if v is None else v for v in row] for row in P]
    rec(0, 0, start, list(range(n)), [])
    return f"{','.join(map(str, best[1]))}|{best[0]}"


SOLVERS = {
    "Trajectory Forge": trajectory,
    "Column Cipher": column,
    "State Bus": bus1,
    "Serpentine Film": serp,
    "Balanced Severance": severance,
    "Sealed Cargo": cargo,
    "Stripe Morgue": stripe,
    "Sable Grammar: Fractured Dialects": grammar,
    "Latent Channel": lambda fs: viterbi(J(fs)),
    "Fractional Press": lambda fs: press(J(fs))[0],
    "Glass Orchard: False Plates": orchard,
    "Broken Telegraph: Lost Codebook": lambda fs: tele(J(fs)),
    "Transposed Bitplanes": lambda fs: planes(fs)[256:304].decode(),
    "Weighted Syntax": lambda fs: weighted_parse(J(fs)),
    "Affine Transport": lambda fs: affine(fs)[0][256:304].decode(),
    "Mosaic of Salt: Damaged Tesserae": mosaic,
    "Violet Transit: Curfew Network": lambda fs: transit(J(fs)),
    "Matching Vault": lambda fs: vault(J(fs, "left-register.json"), J(fs, "right-register.json")),
    "Mutual Preference": lambda fs: stable(J(fs)),
    "Fragmented Seating": lambda fs: seating(J(fs)),
    "Binary Lattice": lambda fs: lattice(J(fs)),
    "Coupled Placement": lambda fs: qap(J(fs)),
    "Subset Transcript": lambda fs: subset(J(fs)),
    "Reordered Alphabet": b32,
    "Numbered Shares": shares,
    "Mixed Radix": radix,
    "Unglossed Register": lexicon,
    "Erased Stripes": stripes,
    "Overlapping Export": overlap,
    "Residue Mirror": mirror,
    "Hidden Dendrite": lambda fs: dend(J(fs)),
    "Threefold Budget": lambda fs: knap(J(fs)),
    "Rotated Bit Bus": bitbus,
    "Twofold Inventory": inventory,
    "Ivory Mosaic: Missing Runs": lambda fs: nono(J(fs)),
    "Sheared Codebook": shear,
    "Circular Bloom: Repeated Islands": lambda fs: (lambda S: S[0] if len(S) == 1 else 1 / 0)(
        circ_genome(fs)
    ),
    "Unwritten Parities": lambda fs: parity(J(fs)),
    "Factory Interlock": lambda fs: shop(J(fs)),
    "State Echo": mealy,
    "Ghost Instrument: Coupled Sensors": ghost,
    "Last Logbook: Anonymous Media": logbook,
    "Interaction Ghost": lambda fs: inter(J(fs)),
    "Signed Road Register": lambda fs: road(J(fs)),
    "Field of Mirrors": mirrors,
    "Lane Permutation": lanes,
    "Calibration Film": film,
    "Causal Order": lambda fs: chron(J(fs)),
    "Perspective Survey": lambda fs: homo(J(fs)),
    "Projection Calc": lambda fs: proj(J(fs)),
    "Sequence Alignment": lambda fs: align(J(fs)),
    "Differential Stream": stream,
    "Nonlinear Parity": lambda fs: anf(J(fs)),
    "Congruence Matrix": lambda fs: cong(J(fs)),
    "Interference Spectrum": lambda fs: color(J(fs)),
    "Archive of Echoes: Broken Directory": echoes,
    "Relative Datum": datum,
    "Network Projection": lambda fs: net(J(fs)),
    "Composite Register": lambda fs: aff(J(fs)),
    "Circular Multiplication": lambda fs: circ(J(fs)),
    "Meridian Ash: Broken Datum": datum2,
    "Textile Codec": textile,
    "Single-Pass Itinerary": lambda fs: itin(J(fs)),
    "Drifted Public Clocks": lambda fs: clocks(J(fs)),
    "Residue Chronicle": residues,
    "Drift Register": lambda fs: drift(J(fs)),
    "Scarred Inscription": lambda fs: insc(J(fs)),
    "Red Dispatch: Shared Rig": lambda fs: rig(J(fs)),
    "Prism Matrix": prism,
    "Adjacent Powers": lambda fs: power(J(fs)),
    "Phase Mesh": lambda fs: phase(J(fs)),
    "Anonymous Scans": lambda fs: clouds(J(fs)),
    "Polyform Foundry": lambda fs: foundry(J(fs)),
    "Blackout Timetable": black,
    "Copper Ledger: Split Settlement": ledger,
}


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: python3 {sys.argv[0]} <Palimpsest_Index.img>")
    started = time.time()
    sectors = read_sectors(sys.argv[1])
    key, drift, length = recover_dispatch(sectors)
    print(f"[+] {len(sectors)} sectors, drift {drift}, chain of {length} links")
    print(f"[+] dispatch key: {key}")
    objects = collect_objects(sectors)
    print(f"[+] {len(objects)} encrypted objects rebuilt")
    last = max(objects)
    for number in range(1, last):
        records = parse_layer(open_layer(number, objects[number], key))
        key = "\n".join(SOLVERS[name](files) for name, files in records)
        print(f"[+] layer {number:2d}: {' + '.join(name for name, _ in records)}", flush=True)
    print(f"[+] done in {time.time() - started:.1f}s")
    print(open_layer(last, objects[last], key).decode())


if __name__ == "__main__":
    main()
