import base64
import hashlib
import hmac
import itertools
import json
import heapq
import random
import struct
import sys
import zlib
from collections import Counter, defaultdict
import numpy as np


def op16(op, a, b, c, i, R, m, pc):
    M = 65535
    n = pc + 1
    if op == "MOV":
        R[a] = R[b]
    elif op == "ADD":
        R[a] = R[b] + R[c] & M
    elif op == "SUB":
        R[a] = R[b] - R[c] & M
    elif op == "XOR":
        R[a] = R[b] ^ R[c]
    elif op == "AND":
        R[a] = R[b] & R[c]
    elif op == "OR":
        R[a] = R[b] | R[c]
    elif op == "ROL":
        s = (R[c] + i) % 16
        R[a] = (R[b] << s | R[b] >> 16 - s) & M
    elif op == "MUL":
        R[a] = R[b] * R[c] & M
    elif op == "LOADI":
        R[a] = i
    elif op == "LOAD":
        R[a] = m[(R[b] + i) % 16]
    elif op == "STORE":
        m[(R[b] + i) % 16] = R[a]
    elif op == "SWAP":
        R[a], R[b] = (R[b], R[a])
    elif op == "JNZ":
        n = i if R[a] else n
    elif op == "CMPLT":
        R[a] = int(R[b] < R[c])
    elif op == "ADC":
        R[a] = R[b] + R[c] + (i & 1) & M
    elif op == "NOT":
        R[a] = R[b] ^ M
    return n


OPS16 = "MOV ADD SUB XOR AND OR ROL MUL LOADI LOAD STORE SWAP JNZ CMPLT ADC NOT".split()


def layer1(d):
    assert d[:4] == b"CVM9"
    L = struct.unpack("<I", d[4:8])[0]
    j = json.loads(d[8 : 8 + L])
    rest = d[8 + L :]
    bc, ct = (rest[: j["bytecode_length"]], rest[j["bytecode_length"] :])
    final = []
    for mo in j["modules"]:
        fp = mo["logical_register_fingerprints"]
        P = {p: fp.index(f) for p, f in mo["physical_probe"]}
        cand = {}
        for c in mo["calibrations"]:
            o, a, b, cc, i = c["word"]
            s = set()
            for op in OPS16:
                R, m, pc = c["before"]
                R, m = (R[:], m[:])
                pc = op16(op, P[a], P[b], P[cc], i, R, m, pc)
                if [R, m, pc] == c["after"]:
                    s.add(op)
            cand[o] = cand.get(o, set(OPS16)) & s
        while any((len(s) > 1 for s in cand.values())):
            before = sum(map(len, cand.values()))
            for o, s in list(cand.items()):
                if len(s) == 1:
                    for q in cand:
                        if q != o:
                            cand[q] = cand[q] - s
            assert sum(map(len, cand.values())) < before
        O = {o: min(s) for o, s in cand.items()}
        assert len(set(O.values())) == 16
        for p in mo["programs"]:
            W = [struct.unpack_from("<BBBBH", bc, p["offset"] + 6 * k) for k in range(p["words"])]
            R, m, pc = (p["initial_registers"][:], p["initial_memory"][:], 0)
            while pc != p["words"]:
                o, a, b, c, i = W[pc]
                pc = op16(O[o], P[a], P[b], P[c], i, R, m, pc)
            final.append([R, m, pc])
    token = hashlib.sha256(json.dumps(final, separators=(",", ":")).encode()).hexdigest()
    ar = j["archive"]
    key = hashlib.sha256(token.encode()).digest()
    nonce = bytes.fromhex(ar["nonce"])
    ks = b"".join(
        (
            hmac.new(key, nonce + struct.pack(">I", k), "sha256").digest()
            for k in range(len(ct) // 32 + 1)
        )
    )
    pt = zlib.decompress(bytes((x ^ y for x, y in zip(ct, ks))))
    assert hashlib.sha256(pt).hexdigest() == ar["sha256"]
    return pt


OPS8 = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]


def ex(R, I, m, inv=False, odd=lambda b: b | 1):
    R = list(R)
    for op, a, b in reversed(I) if inv else I:
        o = m[op]
        s = -1 if inv else 1
        if o == "XOR":
            R[a] ^= b
        elif o == "ADD":
            R[a] = R[a] + s * b & 255
        elif o == "ROL":
            r = s * b % 8
            R[a] = (R[a] << r | R[a] >> 8 - r) & 255
        elif o == "SWAP":
            R[a], R[b] = (R[b], R[a])
        elif o == "MIX":
            assert not inv or a != b
            R[a] = R[a] + s * R[b] & 255
        elif o == "MUL":
            R[a] = R[a] * (pow(odd(b), -1, 256) if inv else odd(b)) & 255
        else:
            R[a] ^= R[b]
    return R


def fit(tr, N, odd=lambda b: b | 1):
    perm, mask = ([], [])
    for i in range(N):
        best = (-1, 0, 0)
        for j in range(N):
            C = Counter((b[j] ^ e[i] for b, I, e in tr if not any((j in (a, q) for _, a, q in I))))
            k, v = C.most_common(1)[0]
            best = max(best, (v, j, k))
        perm.append(best[1])
        mask.append(best[2])
    assert sorted(perm) == list(range(N))
    O = sorted({i[0] for _, I, _ in tr for i in I})
    for p in itertools.permutations(OPS8):
        m = dict(zip(O, p))
        ok = True
        for b, I, e in tr:
            try:
                R = ex(b, I, m, False, odd)
            except IndexError:
                R = None
            if R is None or any((R[perm[i]] ^ mask[i] != e[i] for i in range(N))):
                ok = False
                break
        if ok:
            return (perm, mask, m)
    raise ValueError("no opcode map fits")


def back(e, perm, mask, I, m, odd=lambda b: b | 1):
    R = [0] * len(perm)
    for i, j in enumerate(perm):
        R[j] = e[i] ^ mask[i]
    return bytes(ex(R, I, m, True, odd))


def layer2(d):
    p, S = (4, {})
    while p < len(d):
        L = struct.unpack(">I", d[p + 4 : p + 8])[0]
        S[d[p : p + 4].decode()] = d[p + 8 : p + 8 + L]
        p += 8 + L
    A = S["ASMB"]
    order = (1, 2, 0)
    key = [
        Counter((A[i + order[k]] ^ A[i + 3 + k] for i in range(0, len(A), 6))).most_common(1)[0][0]
        for k in range(3)
    ]
    unp = lambda s: [
        (s[i + 2] ^ key[2], s[i] ^ key[0], s[i + 1] ^ key[1]) for i in range(0, len(s), 3)
    ]
    T, p, tr = (S["TRCE"], 0, [])
    while p < len(T):
        c = 3 * T[p]
        tr.append((T[p + 1 : p + 81], unp(T[p + 81 : p + 81 + c]), T[p + 81 + c : p + 161 + c]))
        p += 161 + c
    odd = lambda b: 2 * b + 1
    perm, mask, m = fit(tr, 80, odd)
    c = back(S["TERM"], perm, mask, unp(S["PROG"]), m, odd)
    n = c[2]
    assert c[:2] == b"CV" and zlib.crc32(c[3 : 3 + n]) == int.from_bytes(c[3 + n : 7 + n], "big")
    A, p, rec = (S["ARCV"], 0, [])
    while p < len(A):
        L = int.from_bytes(A[p : p + 4], "big")
        rec.append(A[p + 4 : p + 4 + L])
        p += 4 + L
    return (c[3 : 3 + n], rec)


def dec(r, n, prev):
    k = hashlib.shake_256(b"SE" + n.to_bytes(4, "big") + prev).digest(len(r))
    return zlib.decompress(bytes((x ^ y for x, y in zip(r, k))))


def datas(r):
    p, out = (4, [])
    while p < len(r):
        L = int.from_bytes(r[p + 4 : p + 8], "big")
        if r[p : p + 4] == b"DATA":
            out.append(json.loads(r[p + 8 : p + 8 + L]))
        p += 8 + L
    return out


def rec1(DATA):
    g = DATA[0][0]["json"]

    def cyk(leaf):
        T = g["terminals"]
        n = len(T)
        D = {}
        for i in range(n):
            for s in g["symbols"]:
                D[i, i + 1, s] = (g["leaf_costs"][s][T[i]], f"{s}({leaf(i, T[i])})")
        for w in range(2, n + 1):
            for i in range(n - w + 1):
                for p, l, r, c in g["rules"]:
                    for m in range(i + 1, i + w):
                        x = D.get((i, m, l))
                        y = D.get((m, i + w, r))
                        if x and y:
                            v = (x[0] + y[0] + c, f"{p}({x[1]},{y[1]})")
                            if (i, i + w, p) not in D or v < D[i, i + w, p]:
                                D[i, i + w, p] = v
        c, t = D[0, n, g["root"]]
        return f"{c}|{t}"

    p1 = [cyk(lambda i, t: t), cyk(lambda i, t: i)]
    cal, A, B = [x["json"] for x in DATA[1]]
    perm = []
    for k in range(8):
        perm.append(
            Counter(
                (
                    j
                    for q in cal["feature_pairs"]
                    for j in range(8)
                    if q["canonical"][j] == q["sensor_b"][k]
                )
            ).most_common(2)
        )
    perm = [p[0][0] for p in perm]
    Q = cal["quantum"]
    gb = [
        (g_, b)
        for g_ in cal["gain_options"]
        for b in range(cal["bias_bounds"][0], cal["bias_bounds"][1] + 1)
        if sum(((g_ * r["level"] + b) // Q * Q != r["reading"] for r in cal["gain_calibration"]))
        == cal["gain_faults"]
    ]
    X = np.array([[1] + r["features"] for r in A["rows"]])
    y = np.array([r["reading"] for r in A["rows"]])
    random.seed(1)
    mods = {}
    for _ in range(60000):
        s = random.sample(range(len(y)), 9)
        try:
            c = np.linalg.solve(X[s].astype(float), y[s])
        except Exception:
            continue
        ci = np.rint(c).astype(int)
        if abs(c - ci).max() < 0.0001 and abs(ci).max() <= 27:
            mods[tuple(ci.tolist())] = int((X @ ci != y).sum())
    BX = np.array([[1] + [r["features"][perm.index(j)] for j in range(8)] for r in B["rows"]])
    by = np.array([r["reading"] for r in B["rows"]])
    p2 = []
    for m, bad in mods.items():
        if bad != A["bad_count"]:
            continue
        for G, b in gb:
            rb = (G * (BX @ np.array(m)) + b) // Q * Q != by
            if rb.sum() == B["bad_count"]:
                ids = sorted(
                    [r["id"] for r, z in zip(A["rows"], X @ np.array(m) != y) if z]
                    + [r["id"] for r, z in zip(B["rows"], rb) if z]
                )
                p2.append(
                    ",".join(map(str, m))
                    + "|"
                    + ",".join(map(str, perm))
                    + f"|{G},{b}|"
                    + ",".join(ids)
                )
    return [p1[0], p2[0]]


def rec2(DATA):
    g = DATA[0][0]["json"]
    F = {
        "ADD": lambda a, b: a + b & 255,
        "SUB": lambda a, b: a - b & 255,
        "MUL": lambda a, b: a * b & 255,
        "XOR": lambda a, b: a ^ b,
        "ROL": lambda a, b: (a << b % 8 | a >> 8 - b % 8) & 255,
        "MIX": lambda a, b: 3 * a + 5 * b & 255,
    }

    def ev(e, m):
        s = []
        for t in e:
            if isinstance(t, int):
                s.append(t)
            else:
                b = s.pop()
                a = s.pop()
                s.append(F[m[t]](a, b))
        assert len(s) == 1
        return s[0]

    P1 = []
    for p in itertools.permutations(F):
        m = dict(zip(g["operators"], p))
        bad = sum((ev(c["expression"], m) != c["result"] for c in g["calibration"]))
        if bad <= g["faults"] + 2:
            msg = bytes((ev(e, m) for e in g["program"]))
            if zlib.crc32(msg) == g["crc32"]:
                P1.append(msg.decode() + "|" + ",".join((f"{k}:{v}" for k, v in sorted(m.items()))))
    h = DATA[1][0]["json"]
    mons = [()] + [(i,) for i in range(8)] + list(itertools.combinations(range(8), 2))
    vec = lambda x: sum((int(all((x >> i & 1 for i in m))) << k for k, m in enumerate(mons)))
    V = {x: vec(x) for x in range(256)}
    K = len(mons)
    random.seed(2)
    fn = []
    for bit in range(8):
        S = [(V[x], y >> bit & 1) for x, y in h["examples"]]
        best = (999, None)
        for _ in range(4000):
            random.shuffle(S)
            basis = {}
            for v, y in S:
                w = v | y << K
                while w & (1 << K) - 1:
                    t = (w & (1 << K) - 1).bit_length() - 1
                    if t in basis:
                        w ^= basis[t]
                    else:
                        basis[t] = w
                        break
                if len(basis) == K:
                    break
            c = 0
            for t in sorted(basis):
                w = basis[t]
                y = w >> K & 1
                y ^= bin(w & (1 << t) - 1 & c).count("1") & 1
                c |= y << t
            e = sum((bin(v & c).count("1") & 1 != y for v, y in S))
            if e < best[0]:
                best = (e, c)
        fn.append(best[1])
    perm = [sum(((bin(V[x] & fn[b]).count("1") & 1) << b for b in range(8))) for x in range(256)]
    msg = bytes((perm.index(c) for c in h["ciphertext"]))
    p2 = msg.decode() + "|" + bytes(perm).hex()
    return [P1[0], p2]


def rec3(DATA):
    g = DATA[0][0]["json"]
    P = g["prime"]
    nd, dd, f = (g["numerator_degree"], g["denominator_degree"], g["faults"])

    def null(M, n):
        M = [r[:] for r in M]
        piv = []
        r = 0
        for c in range(n):
            k = next((i for i in range(r, len(M)) if M[i][c] % P), None)
            if k is None:
                continue
            M[r], M[k] = (M[k], M[r])
            iv = pow(M[r][c], -1, P)
            M[r] = [x * iv % P for x in M[r]]
            for i in range(len(M)):
                if i != r and M[i][c]:
                    q = M[i][c]
                    M[i] = [(x - q * y) % P for x, y in zip(M[i], M[r])]
            piv.append(c)
            r += 1
        fr = [c for c in range(n) if c not in piv]
        out = []
        for c in fr:
            v = [0] * n
            v[c] = 1
            for i, p in enumerate(piv):
                v[p] = -M[i][c] % P
            out.append(v)
        return out

    def tr(a):
        while a and a[-1] == 0:
            a = a[:-1]
        return a

    def dm(a, b):
        a = a[:]
        q = [0] * max(1, len(a) - len(b) + 1)
        iv = pow(b[-1], -1, P)
        for k in range(len(a) - len(b), -1, -1):
            q[k] = a[k + len(b) - 1] * iv % P
            for i, x in enumerate(b):
                a[k + i] = (a[k + i] - q[k] * x) % P
        return (tr(q), tr(a[: len(b) - 1]))

    A, B = (nd + f + 1, dd + f + 1)
    M = [
        [pow(x, i, P) for i in range(A)] + [-y * pow(x, i, P) % P for i in range(B)]
        for x, y in g["rows"]
    ]
    ns = null(M, A + B)
    v = ns[0]
    N, D = (tr(v[:A]), tr(v[A:]))
    a, b = (N, D)
    while b:
        a, b = (b, dm(a, b)[1])
    N, r1 = dm(N, a)
    D, r2 = dm(D, a)
    iv = pow(D[-1], -1, P)
    N = [x * iv % P for x in N]
    D = [x * iv % P for x in D]
    e = lambda p, x: sum((c * pow(x, i, P) for i, c in enumerate(p))) % P
    bad = sorted((x for x, y in g["rows"] if e(N, x) != y * e(D, x) % P))
    p1 = "|".join((",".join(map(str, z)) for z in (N, D, bad)))
    fs = {x["name"]: x for x in DATA[1]}
    card = fs["archive-card.json"]["json"]
    cal = fs["codec-calibration.json"]["json"]
    tab = [None] * 95
    for w in cal["witnesses"]:
        c, n = Counter(w["observations"]).most_common(1)[0]
        assert n >= 3
        tab[w["index"]] = c
    assert sorted(tab) == cal["possible_characters"], [t for t in tab]
    bl = defaultdict(list)
    for k, x in fs.items():
        if "base64" not in x:
            continue
        d = base64.b64decode(x["base64"])
        crc = int.from_bytes(d[:4], "big")
        sz = int.from_bytes(d[4:6], "big")
        par = d[6]
        s = d[7:]
        if len(s) % 2:
            continue
        ix = []
        for c, i in zip(s[::2], s[1::2]):
            ix += [i] * c
        if len(ix) != sz or any((i >= 95 for i in ix)) or 0 in s[::2]:
            continue
        t = tab[:]
        L = []
        for i in ix:
            c = t.pop(i)
            t.insert(0, c)
            L.append(c)
        order = sorted(range(sz), key=lambda i: (L[i], i))
        res = set()
        for r in range(sz):
            o = []
            q = r
            for _ in range(sz):
                q = order[q]
                o.append(L[q])
            o = bytes(o)
            if zlib.crc32(o) == crc:
                res.add(o)
        for o in res:
            if o[:2].isdigit() and o[2:3] == b"|":
                bl[int(o[:2])].append((o, crc, par, k))
    ks = sorted(bl)
    found = []

    def rec_(i, prev, acc):
        if i == len(ks):
            found.append(acc)
            return
        for o, crc in {(o, c) for o, c, p, _ in bl[ks[i]] if prev is None or p == prev & 255}:
            rec_(i + 1, crc, acc + [o])

    rec_(0, None, [])
    for acc in found:
        for nm, bb in (("full", b"".join(acc)), ("msg", b"".join((o[3:] for o in acc)))):
            if hashlib.sha256(bb).hexdigest() == card["archive_sha256"]:
                sol = b"".join((o[3:] for o in acc)).decode()
    return [p1, sol]


def rec4(DATA):
    cap, cal = [x["json"] for x in DATA[0]]

    def enc(n):
        c = [0] * 8
        c[3], c[5], c[6], c[7] = (n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1)
        c[1] = c[3] ^ c[5] ^ c[7]
        c[2] = c[3] ^ c[6] ^ c[7]
        c[4] = c[5] ^ c[6] ^ c[7]
        return c[1:]

    perm = []
    pol = []
    for i in range(7):
        b = sorted(
            (
                (sum((enc(n)[j] ^ o[i] == p for n, o in cal["training"])), j, p)
                for j in range(7)
                for p in (0, 1)
            ),
            reverse=True,
        )
        perm.append(b[0][1])
        pol.append(b[0][2])
    assert sorted(perm) == list(range(7))
    tag = {t["tag"]: t["actual_plane"] for t in cal["plane_tags"]}
    W = cap["word_count"]
    nib = []
    pl = {tag[t]: cap["bits"][k * W : (k + 1) * W] for k, t in enumerate(cap["planes"])}
    for w in range(W):
        c = [0] * 7
        for i in range(7):
            c[perm[i]] = int(pl[i][w]) ^ pol[i]
        nib.append(min(range(16), key=lambda n: sum((x != y for x, y in zip(enc(n), c)))))
    by = bytes((nib[k] * 16 + nib[k + 1] for k in range(0, W, 2)))
    msg = by[:-4]
    p1 = msg.decode() + "|" + ",".join(map(str, perm)) + "|" + "".join(map(str, pol))
    h = DATA[1][0]["json"]
    Q = 251
    p2 = None
    for a in range(Q):
        for T in range(5, 11):
            V = [Counter() for _ in range(T)]
            z = Counter()
            for m, c in h["probes"]:
                z[(c[0] - m[0]) % Q] += 1
                for i in range(1, len(m)):
                    V[i % T][(c[i] - m[i] - a * c[i - 1]) % Q] += 1
            if sum((v.most_common(1)[0][1] for v in V)) < 0.9 * sum((sum(v.values()) for v in V)):
                continue
            k = [v.most_common(1)[0][0] for v in V]
            z0 = z.most_common(1)[0][0]
            c = h["target"]
            m = [(c[0] - z0) % Q] + [(c[i] - k[i % T] - a * c[i - 1]) % Q for i in range(1, len(c))]
            ok = hashlib.sha256(bytes(m)).hexdigest() == h["answer_sha256"]
            if ok:
                p2 = bytes(m).decode()
    return [p1, p2]


def rec5(DATA):
    g = DATA[0][0]["json"]
    w = g["width"]
    pr = g["probes"]
    n = len(pr)
    full = (1 << n) - 1
    col = [sum(((x >> i & 1) << t for t, (x, y) in enumerate(pr))) for i in range(w)]
    out = [sum(((y >> i & 1) << t for t, (x, y) in enumerate(pr))) for i in range(w)]
    F = []
    for i in range(w):
        B = {}

        def red(v, c):
            while v:
                t = v.bit_length() - 1
                if t not in B:
                    return (v, c)
                v ^= B[t][0]
                c ^= B[t][1]
            return (0, c)

        for k, v in enumerate([full] + col[:i]):
            v, c = red(v, 1 << k)
            if v:
                B[v.bit_length() - 1] = (v, c)
        t = out[i] ^ col[i]
        sol = []
        for j, k in itertools.combinations(range(i), 2) if i >= 2 else [(None, None)]:
            v, c = red(t ^ (col[j] & col[k] if j is not None else 0), 0)
            if not v:
                sol.append((c, j, k))
        F.append(sol)
    o = b""
    for y in g["target"]:
        x = 0
        for i in range(w):
            c, j, k = F[i][0]
            b = y >> i & 1
            b ^= c & 1
            b ^= bin(c >> 1 & x).count("1") & 1
            if j is not None:
                b ^= x >> j & 1 & (x >> k & 1)
            x |= b << i
        o += x.to_bytes(3, "little")
    o = o.rstrip(b"\x00")
    p1 = o.decode()
    fs = {x["name"]: x for x in DATA[1]}
    fx = fs["assembler-fixtures.json"]["json"]["fixtures"]
    fo = []
    ma = []
    for k in range(3):
        b = max(
            (
                (
                    Counter(
                        (bytes.fromhex(q["packed"])[k] ^ q["logical"][f] for q in fx)
                    ).most_common(1)[0][::-1],
                    f,
                )
                for f in range(3)
            )
        )
        fo.append(b[1])
        ma.append(b[0][1])

    def unp(s):
        r = []
        for i in range(0, len(s), 3):
            l = [0] * 3
            for k in range(3):
                l[fo[k]] = s[i + k] ^ ma[k]
            r.append(tuple(l))
        return r

    tr = [
        (
            bytes.fromhex(t["before"]),
            unp(bytes.fromhex(t["packed_stream"])),
            bytes.fromhex(t["exported_after"]),
        )
        for t in fs["compound-traces.json"]["json"]["traces"]
    ]
    N = 16
    perm, _, m = fit(tr, N)
    prog = unp(base64.b64decode(fs["program.bin"]["base64"]))
    c = back(bytes.fromhex(fs["terminal.json"]["json"]["exported"]), perm, [0] * N, prog, m)
    return [
        p1,
        "|".join(
            [
                c.hex(),
                ",".join(map(str, fo)),
                ",".join(map(str, ma)),
                ",".join(map(str, perm)),
                ",".join((f"{k}:{v}" for k, v in sorted(m.items()))),
            ]
        ),
    ]


def rec6(DATA):
    cal, pg = [x["json"] for x in DATA[0]]
    H = bytes.fromhex
    tr = [
        (H(t["before"]), t["instructions"], H(t["exported_after"])) for t in cal["compound_traces"]
    ]
    perm, _, m = fit(tr, 20)
    c = back(H(pg["exported_terminal"]), perm, [0] * 20, pg["instructions"], m)
    p1 = (
        c.hex()
        + "|"
        + ",".join(map(str, perm))
        + "|"
        + ",".join((f"{k}:{v}" for k, v in sorted(m.items())))
    )
    g = DATA[1][0]["json"]
    rows = g["rows"]
    y = np.array([r["output"] for r in rows])
    random.seed(1)
    S = set()
    for i, j in itertools.combinations(range(6), 2):
        X = np.array([[1] + r["features"] + [r["features"][i] * r["features"][j]] for r in rows])
        for _ in range(1500):
            s = random.sample(range(len(y)), 8)
            try:
                q = np.linalg.solve(X[s].astype(float), y[s])
            except Exception:
                continue
            qi = np.rint(q).astype(int)
            if abs(q - qi).max() < 1e-05 and abs(qi).max() <= g["bound"] and qi[-1]:
                bad = X @ qi != y
                if bad.sum() <= g["corrupt_rows"]:
                    S.add(
                        (
                            i,
                            j,
                            tuple(qi.tolist()),
                            ",".join(sorted((r["id"] for r, b in zip(rows, bad) if b))),
                            int(bad.sum()),
                        )
                    )
    i, j, q, b, _ = S.pop()
    return [p1, f"{i},{j}|" + ",".join(map(str, q)) + "|" + b]


def rec7(DATA):
    g = DATA[1][0]["json"]
    P = g["modulus"]
    K = g["order"]
    tr = g["traces"]
    random.seed(3)

    def solve(M):
        M = [r[:] for r in M]
        n = len(M)
        for c in range(n):
            k = next((i for i in range(c, n) if M[i][c] % P), None)
            if k is None:
                return None
            M[c], M[k] = (M[k], M[c])
            iv = pow(M[c][c], -1, P)
            M[c] = [x * iv % P for x in M[c]]
            for i in range(n):
                if i != c and M[i][c]:
                    q = M[i][c]
                    M[i] = [(x - q * y) % P for x, y in zip(M[i], M[c])]
        return [r[n] for r in M]

    def evo(s, c, n):
        s = list(s)
        for _ in range(n):
            s.append(sum((a * b for a, b in zip(c, s[::-1]))) % P)
        return s[K:]

    while 1:
        q = solve([t[:K][::-1] + [t[K]] for t in random.sample(tr, K)])
        if q and all((sum((a != b for a, b in zip(evo(t[:K], q, 7), t[K:]))) == 1 for t in tr)):
            break
    p2 = (
        ",".join(map(str, q))
        + "|"
        + ",".join(map(str, evo(g["terminal_seed"], q, g["forecast_count"])))
    )
    fs = {x["name"]: x for x in DATA[0]}
    card = fs["terminal-card.json"]["json"]

    def wav(n):
        d = base64.b64decode(fs[n]["base64"])
        i = d.index(b"data")
        return np.frombuffer(d[i + 8 :], "<i2").astype(float)

    t = wav("training.wav")
    r = wav("recording.wav")
    D = len(t) // 32
    fac = D / card["nominal_training_samples"]
    fq = card["nominal_frequency_candidates"]

    def spec(x, f):
        n = np.arange(len(x))
        w = np.hanning(len(x))
        return np.array(
            [abs((x * w * np.exp(-2j * np.pi * q * n / 8000)).sum()) / w.sum() for q in f]
        )

    F = np.array(fq) / fac
    book = {}
    for i, s in enumerate(card["training_symbols"]):
        z = spec(t[i * D : (i + 1) * D], F)
        k = np.argsort(z)
        book[s] = tuple(sorted((int(fq[q]) for q in k[-2:])))
    al = card["alphabet"]
    n = np.arange(len(r))
    cum = [np.concatenate([[0], np.cumsum(r * np.exp(-2j * np.pi * q * n / 8000))]) for q in F]
    idx = {s: [fq.index(x) for x in book[s]] for s in al}

    def dec7(st, du):
        p = st
        o = ""
        sc = 0
        for d in du:
            a, b = (p + d // 10, p + d - d // 10)
            if b > len(r):
                return None
            z = np.array([abs(c[b] - c[a]) / (b - a) for c in cum])
            s = max(al, key=lambda s: min(z[idx[s][0]], z[idx[s][1]]) * 1000.0 + z[idx[s]].sum())
            o += s
            sc += z[idx[s]].sum()
            p += d
        return (sc, o)

    res = set()
    N = 6 + 64 + 7
    for dl in card["actual_duration_delta_candidates"]:
        for base in {D, D - dl, D - dl // 2}:
            for sw in (0, 1):
                du = [base + dl * ((i + sw) % 2) for i in range(N)]
                for st in range(card["start_interval"][0], card["start_interval"][1] + 1, 8):
                    q = dec7(st, du)
                    if q and q[1].startswith(card["sync"][:4]):
                        res.add((round(q[0]), q[1], dl, base, sw, st))
    res = sorted(res, reverse=True)
    for _, o, *x in res[:400]:
        m = o[6:70]
        v = 0
        for c in o[70:]:
            v = v * 32 + al.index(c)
        if v == zlib.crc32(m.encode()):
            break
    else:
        raise SystemExit("no crc")
    return [m + "|" + ",".join(("%d/%d" % book[s] for s in al)), p2]


def rec8(DATA):
    g = DATA[0][0]["json"]
    src = []
    mk = []
    for k in range(4):
        b = max(
            (
                (
                    (Counter((p[k] ^ l[f] for l, p in g["assembly"])).most_common(1)[0][::-1], f)
                    if 0
                    else (
                        Counter((p[k] ^ l[f] for l, p in g["assembly"])).most_common(1)[0][1],
                        Counter((p[k] ^ l[f] for l, p in g["assembly"])).most_common(1)[0][0],
                        f,
                    )
                )
                for f in range(4)
            )
        )
        src.append(b[2])
        mk.append(b[1])
    assert sorted(src) == [0, 1, 2, 3]

    def un(p):
        l = [0] * 4
        for k in range(4):
            l[src[k]] = p[k] ^ mk[k]
        return tuple(l)

    def st(o, a, b, c, R, inv=False):
        s = -1 if inv else 1
        if o == "X":
            R[a] ^= R[b] ^ R[c]
        elif o == "A":
            R[a] = R[a] + s * (R[b] - R[c]) & 255
        elif o == "R":
            r = s * (R[b] & 7) % 8
            R[a] = (R[a] << r | R[a] >> 8 - r) & 255
        else:
            R[a], R[b] = (R[b], R[a])

    tr = [(b, [un(i) for i in I], e) for b, I, e in g["traces"]]
    O = sorted({i[0] for _, I, _ in tr for i in I})
    best = []
    for p in itertools.permutations("XARS", len(O)):
        m = dict(zip(O, p))
        s = 0
        for b, I, e in tr:
            R = b[:]
            for o, x, y, z in I:
                st(m[o], x, y, z, R)
            s += R == e
        best.append((s, p))
    best.sort(reverse=True)
    m = dict(zip(O, best[0][1]))
    R = g["terminal"][:]
    for p in reversed(g["program"]):
        o, x, y, z = un(p)
        st(m[o], x, y, z, R, True)
    p1 = bytes(R).hex()
    h = DATA[1][0]["json"]
    M = 65535

    def s2(o, a, b, R, inv=False):
        s = -1 if inv else 1
        if o == "XOR":
            R[a] ^= b
        elif o == "ADD":
            R[a] = R[a] + s * b & M
        elif o == "ROT":
            r = s * b % 16
            R[a] = (R[a] << r | R[a] >> 16 - r) & M
        elif o == "SWAP":
            R[a], R[b] = (R[b], R[a])
        elif o == "MIX":
            R[a] = R[a] + s * R[b] & M
        elif o == "MUL":
            R[a] = R[a] * (pow(2 * b + 1, -1, 65536) if inv else 2 * b + 1) & M
        else:
            R[a] ^= R[b] & 65520

    O = sorted({i[0] for _, I, _ in h["probes"] for i in I})
    best = []
    for p in itertools.permutations(["XOR", "ADD", "ROT", "SWAP", "MIX", "MUL", "ANDXOR"], len(O)):
        m = dict(zip(O, p))
        s = 0
        for b, I, e in h["probes"]:
            R = b[:]
            for i in I:
                s2(m[i[0]], i[1], i[2], R)
            s += R == e
        best.append((s, p))
    best.sort(reverse=True)
    m = dict(zip(O, best[0][1]))
    R = h["terminal"][:]
    for i in reversed(h["program"]):
        s2(m[i[0]], i[1], i[2], R, True)
    p2 = ",".join(map(str, R))
    return [p1, p2]


def rec9(DATA):
    g = DATA[0][0]["json"]
    c = [int(x) for x in g["terminal"]]
    for i, j, k in reversed(g["operations"]):
        c[i] -= k * c[j] ** 2
    p1 = ",".join(map(str, c))
    h = DATA[1][0]["json"]
    inv = {c: b for a, b, c in h["probes"]}
    p2 = ",".join((str(inv[t]) for t in h["target"]))
    return [p1, p2]


def rec10(DATA):
    c, r = [x["json"] for x in DATA[0]]
    S = c["states"]
    A = c["input_symbols"]
    fo = defaultdict(Counter)
    for t in c["traces"]:
        fo[t["start"], t["inputs"][0]][t["outputs"][0]] += 1
    assert len(fo) == 44 and all((len(v) == 1 for v in fo.values()))
    O = {k: next(iter(v)) for k, v in fo.items()}
    v = defaultdict(Counter)
    for t in c["traces"]:
        if len(t["inputs"]) == 1:
            v[t["start"], t["inputs"][0]][t["end"]] += 5
            continue
        for n in S:
            s = O[n, t["inputs"][1]] == t["outputs"][1]
            v[t["start"], t["inputs"][0]][n] += s
    N = {k: x.most_common(1)[0][0] for k, x in v.items()}
    bad = 0
    for t in c["traces"]:
        s = t["start"]
        e = []
        for i in t["inputs"]:
            e.append(O[s, i])
            s = N[s, i]
        bad += s != t["end"] or any(
            (a != b for k, (a, b) in enumerate(zip(e, t["outputs"])) if k != 1)
        )
    s = r["initial"]
    m = ""
    for y in r["encoded"]:
        i = [i for i in A if O[s, i] == y]
        assert len(i) == 1
        m += i[0]
        s = N[s, i[0]]
    p1 = (
        m
        + "|"
        + hashlib.sha256(
            "\n".join((f"{q},{i},{O[q, i]},{N[q, i]}" for q in S for i in A)).encode()
        ).hexdigest()
    )
    cap, kn = [x["json"] for x in DATA[1]]
    par = lambda x: bin(x).count("1") & 1
    masks = []
    pol = []
    for ch in range(3):
        b = []
        for mk in range(1, 32):
            for p in (0, 1):
                s = n = 0
                for t in kn["training"]:
                    h = 0
                    for k, q in enumerate(t["input"]):
                        x = h << 1 | int(q)
                        h = x & 15
                        s += par(x & mk) ^ p == int(t["output"][3 * k + ch])
                        n += 1
                b.append((s, mk, p))
        b.sort(reverse=True)
        masks.append(b[0][1])
        pol.append(b[0][2])
    E = cap["encoded"]
    n = len(E) // 3
    INF = 10**9
    D = [0] + [INF] * 15
    tb = []
    for k in range(n):
        o = [int(z) for z in E[3 * k : 3 * k + 3]]
        nd = [INF] * 16
        pt = [None] * 16
        for h in range(16):
            if D[h] >= INF:
                continue
            for b in (0, 1):
                x = h << 1 | b
                q = D[h] + sum((par(x & masks[i]) ^ pol[i] != o[i] for i in range(3)))
                if q < nd[x & 15]:
                    nd[x & 15] = q
                    pt[x & 15] = (h, b)
        D = nd
        tb.append(pt)
    h = 0
    bits = []
    for pt in reversed(tb):
        h, b = pt[h]
        bits.append(b)
    bits = bits[::-1]
    B = bytes(
        (int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, 8 * cap["payload_bytes"], 8))
    )
    p2 = B[:-4].decode() + "|" + ",".join(map(str, masks)) + "|" + "".join(map(str, pol))
    return [p1, p2]


def rec11(DATA):
    g = DATA[0][0]["json"]
    P = g["p"]
    L = defaultdict(list)
    for l, b, e in g["probes"]:
        L[l].append((b, e))
    op = {}
    for l, pr in L.items():
        n = len(pr[0][0])
        best = []
        for i, j in itertools.permutations(range(n), 2):
            C = Counter()
            for (b1, e1), (b2, e2) in itertools.combinations(pr, 2):
                d = (b1[j] - b2[j]) % P
                if d:
                    a = (e1[i] - b1[i] - (e2[i] - b2[i])) * pow(d, -1, P) % P
                    C[a, (e1[i] - b1[i] - a * b1[j]) % P] += 1
            for (a, b), _ in C.most_common(3):
                if a:
                    best.append(
                        (
                            sum(
                                (
                                    all(
                                        (
                                            e[k] == ((x[k] + a * x[j] + b) % P if k == i else x[k])
                                            for k in range(n)
                                        )
                                    )
                                    for x, e in pr
                                )
                            ),
                            i,
                            j,
                            a,
                            b,
                        )
                    )
        best.sort(reverse=True)
        op[l] = best[0][1:]
    R = g["terminal"][:]
    for l in reversed(g["program"]):
        i, j, a, b = op[l]
        R[i] = (R[i] - a * R[j] - b) % P
    p1 = ",".join(map(str, R))
    h = DATA[1][0]["json"]
    P = h["p"]

    def solve(M):
        M = [r[:] for r in M]
        n = len(M)
        for c in range(n):
            k = next((i for i in range(c, n) if M[i][c] % P), None)
            if k is None:
                return None
            M[c], M[k] = (M[k], M[c])
            iv = pow(M[c][c], -1, P)
            M[c] = [x * iv % P for x in M[c]]
            for i in range(n):
                if i != c and M[i][c]:
                    q = M[i][c]
                    M[i] = [(x - q * y) % P for x, y in zip(M[i], M[c])]
        return tuple((r[n] for r in M))

    p2 = None
    for sg in (1, -1):
        C = Counter(
            (
                solve([[x[(t - sg * m) % 17] for m in range(17)] + [y[t]] for t in range(17)])
                for x, y in h["probes"]
            )
        )
        k, v = C.most_common(1)[0]
        if v < 2:
            continue
        o = []
        for y in h["target"]:
            o += solve([[k[sg * (t - u) % 17] for u in range(17)] + [y[t]] for t in range(17)])
        o = bytes(o).rstrip(b"\x00")
        if hashlib.sha256(o).hexdigest() == h["answer_sha256"]:
            p2 = o.decode()
    return [p1, p2]


def rec12(DATA):
    g = DATA[0][0]["json"]
    T = []
    ty = []
    for r in range(6):
        T.append([int(k // 6 == r) for k in range(36)])
        ty.append(g["row_totals"][r])
    for c in range(6):
        T.append([int(k % 6 == c) for k in range(36)])
        ty.append(g["column_totals"][c])
    M = np.array([m["mask"] for m in g["measurements"]])
    y = np.array([m["reading"] for m in g["measurements"]])
    T = np.array(T)
    ty = np.array(ty)
    random.seed(1)
    S = set()
    for _ in range(20000):
        s = random.sample(range(60), 27)
        q, _, rk, _ = np.linalg.lstsq(
            np.vstack([T, M[s]]).astype(float), np.concatenate([ty, y[s]]), rcond=None
        )
        if rk < 36:
            continue
        qi = np.rint(q).astype(int)
        if abs(q - qi).max() < 1e-06 and qi.min() >= 0 and (qi.max() <= 3) and (T @ qi == ty).all():
            b = M @ qi != y
            if b.sum() == g["faults"]:
                S.add(
                    (
                        "".join(map(str, qi)),
                        ",".join(sorted((m["id"] for m, z in zip(g["measurements"], b) if z))),
                    )
                )
    p1 = "|".join(S.pop())
    h = DATA[1][0]["json"]
    P = h["p"]
    L = defaultdict(list)
    for l, x, z in h["probes"]:
        L[l].append((x, z))
    op = {}
    for l, p in L.items():
        C = Counter()
        for (x1, y1), (x2, y2) in itertools.combinations(p, 2):
            if x1 != x2:
                a = (y1 - y2) * pow(x1 - x2, -1, P) % P
                C[a, (y1 - a * x1) % P] += 1
        op[l] = C.most_common(1)[0][0]
    x = h["terminal"]
    for l in reversed(h["program"]):
        a, b = op[l]
        x = (x - b) * pow(a, -1, P) % P
    p2 = str(x)
    return [p1, p2]


def rec13(DATA):
    g = DATA[0][0]["json"]
    p1 = None
    for hi in (1, 0):
        sp = (lambda x: (x >> 4, x & 15)) if hi else lambda x: (x & 15, x >> 4)
        F = defaultdict(Counter)
        G = defaultdict(Counter)
        for x, y in g["probes"]:
            l, r = sp(x)
            a, b = sp(y)
            F[r][l ^ a] += 1
            G[a][r ^ b] += 1
        f = {k: v.most_common(1)[0][0] for k, v in F.items()}
        q = {k: v.most_common(1)[0][0] for k, v in G.items()}
        if len(f) < 16 or len(q) < 16:
            continue
        o = []
        for y in g["target"]:
            a, b = sp(y)
            r = b ^ q[a]
            l = a ^ f[r]
            o.append(l << 4 | r if hi else r << 4 | l)
        o = bytes(o).rstrip(b"\x00")
        ok = hashlib.sha256(o).hexdigest() == g["answer_sha256"]
        if ok:
            p1 = o.decode()
    h = DATA[1][0]["json"]
    C = h["costs"]
    n = len(C)
    adj = defaultdict(list)
    for a, b in h["edges"]:
        adj[max(a, b)].append(min(a, b))
    suf = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suf[i] = suf[i + 1] + min(C[i])
    best = [10**9, None]
    x = [0] * n

    def go(i, c):
        if c + suf[i] >= best[0]:
            return
        if i == n:
            best[0] = c
            best[1] = x[:]
            return
        for k in range(4):
            if all((x[j] != k for j in adj[i])):
                x[i] = k
                go(i + 1, c + C[i][k])

    go(0, 0)
    p2 = f"{best[0]}|" + "".join(map(str, best[1]))
    return [p1, p2]


def rec14(DATA):
    g = DATA[0][0]["json"]
    n = 25
    perm = []
    for i in range(n):
        c = Counter(
            (j for a, b in g["label_calibration"] for j in range(n) if a[j] == b[i])
        ).most_common(2)
        perm.append(c[0][0])
        assert c[0][1] >= 12, c
    assert sorted(perm) == list(range(n))
    X = np.array([p["probe"] for p in g["probe_tests"]])
    Y = np.array([p["measured"] for p in g["probe_tests"]])
    A = np.zeros((n, n), int)
    er = []
    for i in range(n):
        y = Y[:, i]
        while 1:
            s = random.sample(range(75), 26)
            q, _, rk, _ = np.linalg.lstsq(X[s].astype(float), y[s], rcond=None)
            qi = np.rint(q).astype(int)
            if (
                rk == n
                and abs(q - qi).max() < 1e-06
                and (set(qi) <= {0, 1})
                and ((X @ qi != y).sum() <= 6)
            ):
                A[perm[i]] = qi
                er.append(int((X @ qi != y).sum()))
                break
    p1 = (
        ",".join(
            (
                f"{g['nodes'][a]}>{g['nodes'][b]}"
                for a in range(n)
                for b in range(a + 1, n)
                if A[a, b]
            )
        )
        + "|"
        + ",".join(map(str, perm))
    )
    c, r = [x["json"] for x in DATA[1]]
    X = np.array([t[0] for t in c["trials"]])
    y = np.array([t[1] for t in c["trials"]])
    S = set()
    Z = np.hstack([X[:, 1:], np.ones((41, 1), int)])
    w = y - X[:, 0]
    for _ in range(5000):
        s = random.sample(range(41), 9)
        try:
            q = np.linalg.solve(Z[s].astype(float), w[s])
        except Exception:
            continue
        qi = np.rint(q).astype(int)
        if abs(q - qi).max() < 1e-06 and (Z @ qi != w).sum() <= c["faults"]:
            S.add(tuple(qi.tolist()) + (int((Z @ qi != w).sum()),))
    *k, b, _ = S.pop()
    k = [1] + k
    sm = r["samples"]
    N = len(sm)
    p2 = None
    for ro in range(N):
        h = r["history_oldest_first"][:]
        for v in sm[ro:] + sm[:ro]:
            m = v - b - sum((k[t] * h[-t] for t in range(1, 9)))
            if not 32 <= m < 127:
                break
            h.append(m)
        else:
            m = bytes(h[8:])
            if zlib.crc32(m) == r["message_crc32"]:
                p2 = m.decode() + "|" + ",".join(map(str, k + [b]))
    return [p1, p2]


def rec15(DATA):
    g = DATA[0][0]["json"]
    T, E, ob = (g["transition_cost"], g["emission_cost"], g["observations"])
    K = len(T)
    n = len(ob)
    B = [[10**9] * K for _ in range(n)]
    B[n - 1][g["terminal"]] = 0
    for t in range(n - 2, -1, -1):
        for i in range(K):
            B[t][i] = min((T[i][j] + E[j][ob[t + 1]] + B[t + 1][j] for j in range(K)))
    s = g["start"]
    o = ""
    tot = 0
    for t in range(n):
        c, j = min(((T[s][j] + E[j][ob[t]] + B[t][j], j) for j in range(K)))
        if t == 0:
            opt = c
        tot += T[s][j] + E[j][ob[t]]
        s = j
        o += g["states"][j]
    assert tot == opt
    p1 = f"{opt}|{o}"
    h = DATA[1][0]["json"]
    D = {(a, c): (b, d) for a, b, c, d in h["probes"]}
    s = 0
    p2 = ""
    for y in h["target"]:
        i, s = D[s, y]
        p2 += str(i)
    return [p1, p2]


def rec16(DATA):
    g = DATA[0][0]["json"]
    G = g["rows"]
    Wd = len(G[0])
    assert len({len(r) for r in G}) == 1
    S = next(((r, c) for r in range(len(G)) for c in range(Wd) if G[r][c] == "S"))
    MV = [("D", 1, 0), ("L", 0, -1), ("R", 0, 1), ("U", -1, 0)]

    def succ(s):
        r, c, k, d, w, t = s
        for m, dr, dc in MV:
            a, b = (r + dr, c + dc)
            ch = G[a][b]
            if ch == "#":
                continue
            cost = 3 if ch == "~" else 1
            q = (t + cost) % 5
            K, D, W = (k, d, w)
            if ch in "abc":
                K |= 1 << "abc".index(ch)
            elif ch in "ABC":
                x = 1 << "ABC".index(ch)
                if not D & x:
                    if not K & x:
                        continue
                    D |= x
            elif ch in "1234":
                W ^= 1 << int(ch) - 1
            elif ch == "!":
                if W != 15:
                    continue
            elif ch == "%":
                if W & 5 != 5:
                    continue
            elif ch == "?":
                if q not in (0, 1):
                    continue
            elif ch == "X":
                if (K, D, W) != (7, 7, 15):
                    continue
            yield (m, cost, (a, b, K, D, W, q))
        yield ("W", 1, (r, c, k, d, w, (t + 1) % 5))

    s0 = (*S, 0, 0, 0, 0)
    ix = {s0: 0}
    L = [s0]
    rev = [[]]
    i = 0
    goals = []
    while i < len(L):
        s = L[i]
        if G[s[0]][s[1]] == "X":
            goals.append(i)
        else:
            for m, c, n in succ(s):
                if n not in ix:
                    ix[n] = len(L)
                    L.append(n)
                    rev.append([])
                rev[ix[n]].append((i, c))
        i += 1
    D = [10**9] * len(L)
    h = []
    for x in goals:
        D[x] = 0
        h.append((0, x))
    while h:
        d, x = heapq.heappop(h)
        if d > D[x]:
            continue
        for p, c in rev[x]:
            if d + c < D[p]:
                D[p] = d + c
                heapq.heappush(h, (d + c, p))
    s = s0
    o = ""
    while D[ix[s]]:
        m, s = next(((m, n) for m, c, n in succ(s) if D[ix[n]] + c == D[ix[s]]))
        o += m
    p1 = f"{D[0]}|{o}"
    h = DATA[1][0]["json"]

    def st(R, i, m, inv=False):
        o, a, b, c = i
        q = m[o]
        if R[b] % q < R[c] % q:
            R[a] = R[a] + (-R[b] if inv else R[b]) & 255
        else:
            R[a] ^= R[c]

    O = sorted({i[0] for _, I, _ in h["probes"] for i in I})
    B = []
    for p in itertools.permutations([3, 5, 7, 11]):
        m = dict(zip(O, p))
        s = 0
        for b, I, e in h["probes"]:
            R = b[:]
            for i in I:
                st(R, i, m)
            s += R == e
        B.append((s, p))
    B.sort(reverse=True)
    m = dict(zip(O, B[0][1]))
    R = h["terminal"][:]
    for i in reversed(h["program"]):
        st(R, i, m, True)
    p2 = bytes(R).hex()
    return [p1, p2]


def main():
    prev, rec = layer2(layer1(open(sys.argv[1], "rb").read()))
    for n in range(1, 17):
        ans = globals()[f"rec{n}"](datas(dec(rec[n - 1], n, prev)))
        prev = "\n".join(ans).encode()
        print(f"record {n} solved", file=sys.stderr)
    print(dec(rec[16], 17, prev).decode())


if __name__ == "__main__":
    main()
