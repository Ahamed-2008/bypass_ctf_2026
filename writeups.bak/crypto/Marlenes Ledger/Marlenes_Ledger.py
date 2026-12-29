import base64
import hashlib
import hmac
import json
import random
import struct
import sys
import zlib
from collections import Counter, defaultdict
from itertools import combinations, product
from math import prod


def sha(s):
    return hashlib.sha256(s if isinstance(s, bytes) else s.encode()).hexdigest()


def join(v):
    return ",".join(map(str, v))


def dot(a, b, p):
    return sum(x * y for x, y in zip(a, b)) % p


def evaluate(c, x, p):
    return sum(v * pow(x, k, p) for k, v in enumerate(c)) % p


def powers(x, n, p):
    return [pow(x, i, p) for i in range(n)]


def crt(residues, moduli):
    n = prod(moduli)
    return sum(r * (n // m) * pow(n // m, -1, m) for r, m in zip(residues, moduli)) % n


def solve_mod(A, b, p):
    M = [[x % p for x in r] + [y % p] for r, y in zip(A, b)]
    n, r = len(A[0]), 0
    for c in range(n):
        q = next((i for i in range(r, len(M)) if M[i][c]), None)
        if q is None:
            return None
        M[r], M[q] = M[q], M[r]
        inv = pow(M[r][c], -1, p)
        M[r] = [x * inv % p for x in M[r]]
        for i in range(len(M)):
            if i != r and M[i][c]:
                f = M[i][c]
                M[i] = [(x - f * y) % p for x, y in zip(M[i], M[r])]
        r += 1
    if any(row[n] for row in M[r:]):
        return None
    return [M[i][n] for i in range(n)]


def solve_gf2(rows, n):
    pivots = {}
    for r in rows:
        for c, v in pivots.items():
            if r >> c & 1:
                r ^= v
        low = r & ((1 << n) - 1)
        if not low:
            if r:
                return None
            continue
        c = (low & -low).bit_length() - 1
        for k in pivots:
            if pivots[k] >> c & 1:
                pivots[k] ^= r
        pivots[c] = r
    if len(pivots) < n:
        return None
    return sum((v >> n & 1) << c for c, v in pivots.items())


def parity(v):
    return bin(v).count("1") & 1


def berlekamp_welch(points, d, e, p):
    A = [powers(x, d + e + 1, p) + [-y * v for v in powers(x, e, p)] for x, y in points]
    s = solve_mod(A, [y * pow(x, e, p) for x, y in points], p)
    locator = s[d + e + 1:] + [1]
    bad = [i for i, (x, _) in enumerate(points) if evaluate(locator, x, p) == 0]
    good = [q for i, q in enumerate(points) if i not in bad]
    return solve_mod([powers(x, d + 1, p) for x, _ in good], [y for _, y in good], p), bad


def ransac_gf2(pairs, bit, width, limit, extra):
    rows = [x | 1 << width | (y >> bit & 1) << (width + 1) for x, y in pairs]
    while True:
        s = solve_gf2(random.sample(rows, width + 1 + extra), width + 1)
        if s is None:
            continue
        if sum(parity(r & (s | 1 << (width + 1))) for r in rows) <= limit:
            return s


def invert_gf2(masks, y, width):
    low = (1 << width) - 1
    return solve_gf2([(m & low) | ((y >> j ^ m >> width) & 1) << width
                      for j, m in enumerate(masks)], width)


def fit_affine(points, p, need):
    for (x, t), (u, v) in combinations(points, 2):
        if (x - u) % p == 0:
            continue
        g = (t - v) * pow(x - u, -1, p) % p
        b = (t - g * x) % p
        if sum((g * a + b - c) % p == 0 for a, c in points) >= need:
            return g, b


EXP, LOG = [0] * 510, [0] * 256
_x = 1
for _i in range(255):
    EXP[_i] = EXP[_i + 255] = _x
    LOG[_x] = _i
    _x ^= _x << 1
    if _x > 255:
        _x ^= 0x11B


def gmul(a, b):
    return EXP[LOG[a] + LOG[b]] if a and b else 0


def gdot(a, b):
    r = 0
    for x, y in zip(a, b):
        r ^= gmul(x, y)
    return r


def solve_gf256(A, b):
    M = [list(r) + [y] for r, y in zip(A, b)]
    n = len(A[0])
    for c in range(n):
        q = next((i for i in range(c, len(M)) if M[i][c]), None)
        if q is None:
            return None
        M[c], M[q] = M[q], M[c]
        inv = EXP[255 - LOG[M[c][c]]]
        M[c] = [gmul(x, inv) for x in M[c]]
        for i in range(len(M)):
            if i != c and M[i][c]:
                f = M[i][c]
                M[i] = [x ^ gmul(f, y) for x, y in zip(M[i], M[c])]
    if any(m[n] for m in M[n:]):
        return None
    return [M[i][n] for i in range(n)]


def calibration(cards):
    reg, poly, seal, sub = cards
    rows = []
    for j in range(reg["output_width"]):
        known = [(x, y[j]) for x, y in reg["probes"] if y[j] is not None]
        rows.append(solve_mod([x for x, _ in known], [y for _, y in known], reg["p"]))
    coeffs, bad = berlekamp_welch(poly["rows"], poly["degree_bound"], poly["corrupt"], poly["p"])
    n = crt(seal["residues"], seal["moduli"])
    el, p = sub["elements"], sub["p"]
    subset = next(list(c) for c in combinations(range(len(el)), 6)
                  if all(sum(pow(el[i], k, p) for i in c) % p == m
                         for k, m in enumerate(sub["moments_1_to_6"], 1)))
    return sha(json.dumps([rows, [coeffs, bad], n, subset], separators=(",", ":")))


def page1(cal, cap):
    p, S = cal["modulus"], cal["samples"]
    perm = Counter(tuple(l["canonical"].index(v) for v in l["exported"])
                   for l in cal["channel_labels"]).most_common(1)[0][0]

    def canonical(e):
        o = [0] * 6
        for i, v in enumerate(e):
            o[perm[i]] = v
        return o

    X = [s["stimulus"] + [1] for s in S]
    Y = [canonical(s["exported"]) for s in S]
    while True:
        idx = random.sample(range(len(S)), 7)
        M = [solve_mod([X[i] for i in idx], [Y[i][j] for i in idx], p) for j in range(6)]
        if None in M:
            continue
        bad = [S[i]["id"] for i in range(len(S)) if [dot(m, X[i], p) for m in M] != Y[i]]
        if len(bad) == cal["sample_faults"]:
            break
    prev, text = cap["initial_feedback"], ""
    for block in cap["blocks"]:
        c = canonical(block)
        s = solve_mod([m[:6] for m in M], [v - m[6] for v, m in zip(c, M)], p)
        text += "".join(cap["alphabet"][(u - v) % p] for u, v in zip(s, prev))
        prev = c
    assert zlib.crc32(text.encode()) == cap["crc32"]
    return text + "|" + join(bad)


def page2(J):
    p, T = J["modulus"], J["traces"]

    def run(c, seed, n):
        s = list(seed)
        for _ in range(n):
            s.append(dot(c, s[:-12:-1], p))
        return s[11:]

    while True:
        q = random.sample(T, 11)
        c = solve_mod([t[10::-1] for t in q], [t[11] for t in q], p)
        if c and all(sum(a != b for a, b in zip(run(c, t[:11], 7), t[11:])) == 1 for t in T):
            return join(c) + "|" + join(run(c, J["terminal_seed"], J["forecast_count"]))


def page3(J):
    masks = [ransac_gf2(J["traces"], j, 20, J["max_faults_per_output_bit"], 3) for j in range(20)]
    return ",".join("%05x" % invert_gf2(masks, y, 20) for y in J["capture"])


def page4(bench, mirrors):
    lo, hi = bench["prime_interval"]
    tests = bench["register_tests"]
    need = len(tests) - bench["register_faults"]
    p = next(n for n in range(lo, hi + 1) if all(n % d for d in range(2, 260))
             and sum((a * b + c - r) % n == 0 for a, b, c, r in tests) >= need)
    cal = bench["tag_calibration"]
    gain, bias = fit_affine(cal, p, len(cal) - bench["tag_faults"])
    xs = [(r["tag"] - bias) * pow(gain, -1, p) % p for r in mirrors["rows"]]
    pairs = [r["pair"] for r in mirrors["rows"]]
    d, e = mirrors["degree"], mirrors["corrupted_pairs"]
    S, bad = berlekamp_welch([(x, sum(q) % p) for x, q in zip(xs, pairs)], d, e, p)
    P, bad2 = berlekamp_welch([(x, q[0] * q[1] % p) for x, q in zip(xs, pairs)], 2 * d, e, p)
    assert bad == bad2
    D = [-4 * v % p for v in P]
    for i, j in product(range(d + 1), repeat=2):
        D[i + j] = (D[i + j] + S[i] * S[j]) % p
    root = [0] * (d + 1)
    root[d] = next(k for k in range(1, p) if k * k % p == D[2 * d])
    inv = pow(2 * root[d], -1, p)
    for k in range(d - 1, -1, -1):
        cross = sum(root[i] * root[d + k - i] for i in range(k + 1, d))
        root[k] = (D[d + k] - cross) * inv % p
    half = pow(2, -1, p)
    f, g = sorted([(s + sign * r) * half % p for s, r in zip(S, root)] for sign in (1, -1))
    return f"{p},{gain},{bias}|{join(f)}|{join(g)}|{join(sorted(xs[i] for i in bad))}"


def page5(J):
    p, N = J["modulus"], J["nodes"]
    d = {}
    for r in J["readings"]:
        d[r["a"], r["b"]] = r["delta"]
        d[r["b"], r["a"]] = -r["delta"] % p
    anchor, value = J["anchor"]
    phase = {anchor: value}
    for n in N:
        if n != anchor:
            votes = Counter((d[anchor, m] + d[m, n]) % p for m in N if m not in (anchor, n))
            phase[n] = (value + votes.most_common(1)[0][0]) % p
    for _ in range(5):
        for n in N:
            if n != anchor:
                phase[n] = Counter((phase[m] + d[m, n]) % p
                                   for m in N if m != n).most_common(1)[0][0]
    bad = sorted(r["id"] for r in J["readings"]
                 if (phase[r["b"]] - phase[r["a"]] - r["delta"]) % p)
    assert len(bad) == J["faults"]
    return join(phase[n] for n in N) + "|" + join(bad)


def page6(cap, cal):
    value = {r["channel"]: r["captured"] for r in cap["records"]}
    R = []
    for c in cal["channels"]:
        p, T = c["modulus"], c["test_vectors"]
        g, b = fit_affine(T, p, len(T) - cal["faults_per_channel"])
        R.append((c["channel"], p, (value[c["channel"]] - b) * pow(g, -1, p) % p))
    n = prod(p for _, p, _ in R)
    X = crt([r for _, _, r in R], [p for _, p, _ in R])
    for bad in combinations(R, cap["faults"]):
        x = X % (n // prod(p for _, p, _ in bad))
        if x >> cap["bit_limit"] == 0 and sha(x.to_bytes(19, "big")) == cap["sha256"]:
            return f"{x}|" + join(c for c, _, _ in bad)


def page7(J):
    w, n, T = J["terminals"], len(J["terminals"]), {}
    for i, t in enumerate(w):
        T[i, i + 1] = {s: (J["leaf_costs"][s][t], f"{s}({t})") for s in J["symbols"]}
    for size in range(2, n + 1):
        for i in range(n - size + 1):
            best = {}
            for k in range(i + 1, i + size):
                for s, l, r, cost in J["rules"]:
                    x, y = T[i, k].get(l), T[k, i + size].get(r)
                    if x and y:
                        q = (cost + x[0] + y[0], f"{s}({x[1]},{y[1]})")
                        if s not in best or q < best[s]:
                            best[s] = q
            T[i, i + size] = best
    return "%d|%s" % T[0, n][J["root"]]


def page8(J):
    model = []
    for i in range(J["width"]):
        low = (1 << i) - 1
        for m in ([1 << a | 1 << b for a, b in combinations(range(i), 2)] if i >= 2 else [0]):
            rows = [x & low | 1 << i | ((x ^ y) >> i & 1 ^ (m > 0 and x & m == m)) << (i + 1)
                    for x, y in J["probes"]]
            s = solve_gf2(rows, i + 1)
            if s is not None:
                model.append((s & low, s >> i & 1, m))
                break
    out = b""
    for y in J["target"]:
        x = 0
        for i, (mask, const, m) in enumerate(model):
            x |= ((y >> i & 1) ^ const ^ parity(x & mask) ^ (m > 0 and x & m == m)) << i
        out += x.to_bytes(3, "little")
    return out.rstrip(b"\0").decode()


def page9(J):
    w, n = J["weights"], len(J["weights"])

    def half(r):
        L = [(0, 0, 0, 0)]
        for i in r:
            L += [(c + 1, s + w[i], q + (i + 1) ** 3, m | 1 << i) for c, s, q, m in L]
        return L

    left = defaultdict(list)
    for c, s, q, m in half(range(n // 2)):
        left[c, s, q].append(m)
    for c, s, q, m in half(range(n // 2, n)):
        for k in left.get((15 - c, J["sum"] - s, J["check"] - q), ()):
            a = join(i for i in range(n) if (m | k) >> i & 1)
            if sha(a) == J["answer_sha256"]:
                return a


def page10(J):
    p, t = 251, J["target"]
    for L, a in product(range(5, 11), range(p)):
        votes = defaultdict(Counter)
        for m, c in J["probes"]:
            for i in range(len(m)):
                votes[i % L if i else "iv"][(c[i] - m[i] - (a * c[i - 1] if i else 0)) % p] += 1
        if sum(sum(v.values()) - max(v.values()) for v in votes.values()) <= 2:
            k = {q: v.most_common(1)[0][0] for q, v in votes.items()}
            return bytes((t[i] - (k[i % L] + a * t[i - 1] if i else k["iv"])) % p
                         for i in range(len(t))).decode()


def page11(J):
    F, G = {}, {}
    for x, y in J["probes"]:
        F[x & 15] = x >> 4 ^ y >> 4
        G[y >> 4] = x & 15 ^ y & 15
    out = []
    for y in J["target"]:
        r = y & 15 ^ G[y >> 4]
        out.append((y >> 4 ^ F[r]) << 4 | r)
    return bytes(out).decode()


def page12(J):
    S, P = [], []
    for t in J["tables"]:
        p, R = t["p"], t["rows"]
        for q in combinations(R, 5):
            s = solve_mod([x[:5] for x in q], [x[5] for x in q], p)
            if s and sum(dot(x, s, p) == x[5] for x in R) >= len(R) - 3:
                break
        S.append(s)
        P.append(p)
    return join(crt([s[i] for s in S], P) for i in range(5))


def page13(J):
    p, P = J["p"], J["probes"]

    def fits(a, b, start):
        for x, y in P:
            S = start
            for u, v in zip(x, y):
                if (a * u + b + S - v) % p:
                    return False
                S = (3 * S + 5 * u + v) % p
        return True

    for a in range(1, p):
        t = (P[0][1][0] - a * P[0][0][0]) % p
        if any((y[0] - a * x[0] - t) % p for x, y in P):
            continue
        for b in range(1, p):
            if fits(a, b, (t - b) % p):
                S, out = (t - b) % p, []
                for y in J["target"]:
                    out.append((y - b - S) * pow(a, -1, p) % p)
                    S = (3 * S + 5 * out[-1] + y) % p
                return bytes(out).decode()


def page14(J):
    p = J["p"]
    f, _ = berlekamp_welch(J["observations"], 9, 5, p)
    return join(x for x in range(p) if evaluate(f, x, p) == 0)


def page15(J):
    P, M = J["probes"], []
    for j in range(7):
        while True:
            q = random.sample(P, 8)
            s = solve_gf256([x + [1] for x, _ in q], [y[j] for _, y in q])
            if s and sum(gdot(s, x + [1]) != y[j] for x, y in P) <= 11:
                break
        M.append(s)
    out = b"".join(bytes(solve_gf256([m[:7] for m in M], [v ^ m[7] for v, m in zip(y, M)]))
                   for y in J["target"])
    return out.rstrip(b"\0").decode()


def page16(J):
    p, votes = J["p"], Counter()
    for s in J["probes"]:
        c = solve_mod([s[i:i + 9] for i in range(len(s) - 9)], s[9:], p)
        if c:
            votes[tuple(c)] += 1
    c = votes.most_common(1)[0][0]
    w, inv = J["terminal"][:9], pow(c[0], -1, p)
    for _ in range(120 - 24):
        w = [(w[8] - dot(c[1:], w[:8], p)) * inv % p] + w[:8]
    return join(w)


def page17(lex, ins):
    C, changed = {}, True
    while changed:
        changed = False
        for e in lex["examples"]:
            g, s, ok = e["gloss"], e["encoded"], []
            for i in range(2, 5):
                for j in range(i + 2, i + 5):
                    parts = (s[:i], s[i:j], s[j:])
                    if 2 <= len(parts[2]) <= 4 \
                            and all(c not in C or x in C[c] for c, x in zip(g, parts)) \
                            and all((g[a] == g[b]) == (parts[a] == parts[b])
                                    for a, b in combinations(range(3), 2)):
                        ok.append(parts)
            for k, c in enumerate(g):
                new = {q[k] for q in ok} & C.get(c, {q[k] for q in ok})
                if new != C.get(c):
                    C[c], changed = new, True
    code = {c: next(iter(v)) for c, v in C.items() if len(v) == 1}
    inverse = {v: c for c, v in code.items()}
    s = next(v for v in ins.values() if isinstance(v, str))
    text, i = "", 0
    while i < len(s):
        k = next(k for k in inverse if s.startswith(k, i))
        text += inverse[k]
        i += len(k)
    assert len(text) == ins["symbol_count"] and zlib.crc32(text.encode()) == ins["crc32"]
    return text + "|" + join(code[c] for c in lex["symbols"])


def page18(J):
    p, R, B = (1 << 31) - 1, J["rows"], J["bound"]
    Y = [r["output"] for r in R]
    while True:
        for a, b in combinations(range(J["features"]), 2):
            X = [[1] + r["features"] + [r["features"][a] * r["features"][b]] for r in R]
            for _ in range(50):
                q = random.sample(range(len(R)), 8)
                s = solve_mod([X[i] for i in q], [Y[i] for i in q], p)
                if not s:
                    continue
                s = [v - p if v > p // 2 else v for v in s]
                if max(map(abs, s)) > B or not s[7]:
                    continue
                bad = [r["id"] for r, x, y in zip(R, X, Y) if sum(u * v for u, v in zip(s, x)) != y]
                if len(bad) == J["corrupt_rows"]:
                    return f"{a},{b}|{join(s)}|{join(sorted(bad))}"


def page19(J):
    cells = {int(k): v for k, v in J["known"].items()}
    unknown = [i for i in range(J["width"] ** 2) if i not in cells]
    A = [[int(i in e["cells"]) for i in unknown] for e in J["parities"]]
    b = [e["parity"] ^ sum(cells.get(i, 0) for i in e["cells"]) & 1 for e in J["parities"]]
    cells.update(zip(unknown, solve_mod(A, b, 2)))
    a = "".join(str(cells[i]) for i in range(J["width"] ** 2))
    assert zlib.crc32(a.encode()) == J["checksum"]
    return a


def page20(J):
    p, log, x = J["p"], {}, 1
    for i in range(p - 1):
        log[x] = i
        x = x * 3 % p
    inv = [pow(log[v], -1, p - 1) for _, v in J["calibration"]]
    return bytes(pow(t, inv[j % 8], p) for j, t in enumerate(J["target"])).decode()


def page21(J):
    roots = [[v for v in range(p) if (v * v - s * v + q) % p == 0
              and (a * v * v + b * v - t) % p == 0 and (v ** 3 + 3 * v + 5 - c) % p == 0]
             for p, s, q, a, b, t, c in J["rows"]]
    for r in product(*roots):
        x = str(crt(r, [row[0] for row in J["rows"]]))
        if sha(x) == J["answer_sha256"]:
            return x


def page22(J):
    p, c = J["p"], J["coefficients"][::-1]
    roots = []
    for x in range(p):
        r = 0
        for v in c:
            r = (r * x + v) % p
        if r == 0:
            roots.append(x)
    return join(roots)


def page23(J):
    masks = [ransac_gf2(J["probes"], j, 32, 17, 5) for j in range(32)]
    out = b"".join(invert_gf2(masks, y, 32).to_bytes(4, "little") for y in J["target"])
    return out.rstrip(b"\0").decode()


def open_page(book, n, previous):
    page = book["pages"][n - 1]
    body = base64.b64decode(page["body"])
    key = hashlib.sha256(previous.encode() + bytes.fromhex(book["salt"])).digest()
    stream = b"".join(hmac.new(key, struct.pack(">HI", n, c), hashlib.sha256).digest()
                      for c in range(len(body) // 32 + 1))
    text = zlib.decompress(bytes(x ^ y for x, y in zip(body, stream)))
    assert sha(text) == page["sha256"]
    return text.decode()


def main():
    random.seed(1)
    with open(sys.argv[1]) as fh:
        ledger = json.load(fh)
    answer = calibration(ledger["calibration"])
    print("token", answer)
    count = len(ledger["notebook"]["pages"])
    for n in range(1, count + 1):
        text = open_page(ledger["notebook"], n, answer)
        print(f"page {n:2d} ok")
        if n == count:
            print(text)
            return
        note = json.loads(text)
        answer = globals()[f"page{n}"](*[e["json"] for e in note["evidence"]])
        if "answer_sha256" in note["evidence"][0]["json"]:
            assert sha(answer) == note["evidence"][0]["json"]["answer_sha256"]


if __name__ == "__main__":
    main()
