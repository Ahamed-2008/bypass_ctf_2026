#!/usr/bin/env python3
import base64, csv, hashlib, hmac, json, sys, zlib
from z3 import And, Bool, Distinct, Int, Not, Or, PbEq, Solver, Sum, sat

csv.field_size_limit(10**9)
FAST = "--fast" in sys.argv
paths = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(paths) != 1:
    sys.exit('usage: python3 solve.py "WLF Roll Call.csv" [--fast]')
rows = list(csv.DictReader(open(paths[0], newline="")))
ANSWERS, STAGES, INNER, CHUNKS = {}, {}, [], {}


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def page_dec(n, answer):
    d = json.loads(next(r["data"] for r in rows if r["type"] == "sealed" and int(r["number"]) == n))
    key = hashlib.sha256(
        json.dumps(answer, separators=(",", ":"), ensure_ascii=True).encode()
    ).digest()
    nonce, ct = bytes.fromhex(d["nonce"]), bytes.fromhex(d["ciphertext"])
    ks = b"".join(
        hashlib.blake2b(nonce + i.to_bytes(4, "big"), key=key, digest_size=32).digest()
        for i in range(len(ct) // 32 + 1)
    )
    pt = xor(ct, ks)
    return pt if hashlib.sha256(pt).hexdigest() == d["digest"] else None


def page(n):
    if n == 1:
        return json.loads(next(r["data"] for r in rows if r["type"] == "district"))
    return json.loads(page_dec(n, ANSWERS[n - 1]))


def save(n, answer):
    pt = page_dec(n + 1, answer)
    if pt:
        ANSWERS[n] = answer
        print(f"C{n:02d} ok", flush=True)
    return pt


def allsol(s, vs, lim=5):
    out = []
    while len(out) < lim and s.check() == sat:
        m = s.model()
        v = [m.eval(x, model_completion=True) for x in vs]
        out.append([str(x) for x in v])
        s.add(Or([x != y for x, y in zip(vs, v)]))
    return out


def open_archive(token):
    h = json.loads(next(r["data"] for r in rows if r["type"] == "archive"))
    parts = sorted((r for r in rows if r["type"] == "archive_data"), key=lambda r: int(r["number"]))
    ct = base64.b64decode("".join(r["data"] for r in parts))
    key, nonce = hashlib.sha256(token).digest(), bytes.fromhex(h["nonce"])
    ks = b"".join(
        hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
        for i in range(len(ct) // 32 + 1)
    )
    data = zlib.decompress(xor(ct, ks))
    assert hashlib.sha256(data).hexdigest() == h["sha256"]
    INNER.extend(csv.DictReader(data.decode().splitlines(keepends=True)))
    for r in INNER:
        if r["type"] == "archive":
            seq, part, _ = map(int, r["index"].split(":"))
            CHUNKS.setdefault(seq, {})[part] = r["value"]
    print("archive ok", len(data), "bytes", flush=True)


def put(n, previous):
    ct = base64.b64decode("".join(CHUNKS[n][p] for p in sorted(CHUNKS[n])))
    ks = hashlib.shake_256(b"WC" + n.to_bytes(4, "big") + previous.encode()).digest(len(ct))
    try:
        STAGES[n] = zlib.decompress(xor(ct, ks))
    except zlib.error:
        return False
    print(f"stage {n} open", flush=True)
    return True


def finish(n, answers):
    return put(n + 1, "\n".join(answers))


def recs(n):
    return list(csv.DictReader(STAGES[n].decode().splitlines(keepends=True)))


def obs(n, k):
    return json.loads(recs(n)[k]["observations"])


def ed(a, b):
    p = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        q = [i]
        for j, y in enumerate(b, 1):
            q.append(min(p[j] + 1, q[-1] + 1, p[j - 1] + (x != y)))
        p = q
    return p[-1]


def c01():
    from itertools import permutations

    d = json.loads(rows[1]["data"])["data"]
    vis = lambda l: sum((1 for i, x in enumerate(l) if all((y < x for y in l[:i]))))
    g = {(a, b): v for a, b, v in d["givens"]}
    C = [
        [
            p
            for p in permutations(range(1, 7))
            if vis(p) == d["left"][r]
            and vis(p[::-1]) == d["right"][r]
            and all((p[c] == g.get((r, c), p[c]) for c in range(6)))
        ]
        for r in range(6)
    ]
    found = []

    def go(r, a):
        if r == 6:
            if all(
                (
                    vis(c) == d["top"][i] and vis(c[::-1]) == d["bottom"][i]
                    for i, c in enumerate(zip(*a))
                )
            ):
                found.append([list(x) for x in a])
            return
        for p in C[r]:
            if all((p[c] != q[c] for q in a for c in range(6))):
                go(r + 1, a + [p])

    go(0, [])
    for s in found:
        save(1, s)


def c02():
    d = page(2)["data"]
    N = 6
    X = [[Int(f"x{r}{c}") for c in range(N)] for r in range(N)]
    s = Solver()
    for r in range(N):
        s.add(Distinct(X[r]), Distinct([X[i][r] for i in range(N)]))
        for c in range(N):
            s.add(X[r][c] >= 1, X[r][c] <= N)
    for r, c, l in d["horizontal"]:
        s.add(X[r][c] < X[r][c + 1] if l else X[r][c] > X[r][c + 1])
    for r, c, l in d["vertical"]:
        s.add(X[r][c] < X[r + 1][c] if l else X[r][c] > X[r + 1][c])
    for r, c, v in d["givens"]:
        s.add(X[r][c] == v)
    for v in allsol(s, sum(X, [])):
        v = list(map(int, v))
        save(2, [v[i * N : i * N + N] for i in range(N)])


def c03():
    d = page(3)["data"]
    N = 8
    X = [[Bool(f"x{r}{c}") for c in range(N)] for r in range(N)]
    s = Solver()
    L = X + [[X[r][c] for r in range(N)] for c in range(N)]
    for l in L:
        s.add(PbEq([(v, 1) for v in l], 4))
        for i in range(N - 2):
            s.add(Or(l[i : i + 3]), Not(And(l[i : i + 3])))
    for G in (L[:N], L[N:]):
        for i in range(N):
            for j in range(i):
                s.add(Or([a != b for a, b in zip(G[i], G[j])]))
    for r, c, v in d["givens"]:
        s.add(X[r][c] == bool(v))
    for v in allsol(s, sum(X, [])):
        v = [int(x == "True") for x in v]
        save(3, [v[i * N : i * N + N] for i in range(N)])


def c04():
    from itertools import permutations

    d = page(4)["data"]
    R = d["regions"]
    F = {tuple(x) for x in d["forbidden"]}
    for p in permutations(range(8)):
        if (
            len({R[i][c] for i, c in enumerate(p)}) == 8
            and all((abs(a - b) > 1 for a, b in zip(p, p[1:])))
            and (not any(((i, c) in F for i, c in enumerate(p))))
        ):
            save(4, list(p))


def c05():
    d = page(5)["data"]
    N = d["size"]
    Q = d["clues"]
    out = []
    opts = []
    for r, c, a in Q:
        o = []
        for t in range(r + 1):
            for l in range(c + 1):
                for b in range(r + 1, N + 1):
                    if a % (b - t) == 0:
                        R = l + a // (b - t)
                        if c < R <= N and sum((t <= x < b and l <= y < R for x, y, _ in Q)) == 1:
                            o.append(
                                (
                                    [t, l, b, R],
                                    sum((1 << x * N + y for x in range(t, b) for y in range(l, R))),
                                )
                            )
        opts.append(o)

    def go(m, a):
        if len(a) == len(Q):
            out.append([a[i] for i in range(len(Q))]) if m == 2 ** (N * N) - 1 else 0
            return
        i = min(
            (i for i in range(len(Q)) if i not in a),
            key=lambda i: sum((not k & m for _, k in opts[i])),
        )
        for r, k in opts[i]:
            if not k & m:
                go(m | k, {**a, i: r})

    go(0, {})
    for o in out:
        save(5, o)


def c06():
    d = page(6)["data"]
    N = d["size"]
    X = {(r, c): Bool(f"x{r}{c}") for r in range(N) for c in range(N)}
    s = Solver()
    s.add(PbEq([(v, 1) for v in X.values()], d["mine_count"]))
    for r, c, k in d["clues"]:
        s.add(Not(X[r, c]))
        s.add(
            PbEq(
                [
                    (X[a, b], 1)
                    for a in range(r - 1, r + 2)
                    for b in range(c - 1, c + 2)
                    if (a, b) != (r, c) and (a, b) in X
                ],
                k,
            )
        )
    ks = list(X)
    for v in allsol(s, [X[k] for k in ks]):
        save(6, sorted([list(k) for k, x in zip(ks, v) if x == "True"]))


def c07():
    d = page(7)["data"]
    N = d["size"]
    T = [tuple(t) for t in d["trees"]]
    F = {tuple(x) for x in d["forbidden"]} | set(T)
    out = set()

    def go(i, a):
        if i == len(T):
            if [sum((r == k for r, _ in a)) for k in range(N)] == d["row_counts"] and [
                sum((c == k for _, c in a)) for k in range(N)
            ] == d["col_counts"]:
                out.add(tuple(sorted(a)))
            return
        r, c = T[i]
        for x, y in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if (
                0 <= x < N
                and 0 <= y < N
                and ((x, y) not in F)
                and all((max(abs(x - p), abs(y - q)) > 1 for p, q in a))
            ):
                go(i + 1, a + [(x, y)])

    go(0, [])
    for o in out:
        save(7, [list(x) for x in o])


def c08():
    d = page(8)["data"]
    n = d["people"]
    st = [[(int(m, 16), k) for m, k in x] for x in d["statements"]]
    for h in range(1 << n):
        if all(
            (((m & h).bit_count() == k) == bool(h >> i & 1) for i, x in enumerate(st) for m, k in x)
        ):
            save(8, [i for i in range(n) if h >> i & 1])


def c09():
    from itertools import permutations

    G = page(9)["data"]["guesses"]
    for p in permutations(range(9)):
        if all((sum((a == b for a, b in zip(p, g))) == k for g, k in G)):
            save(9, list(p))


def c10():
    from itertools import permutations

    E = page(10)["data"]["equations"]
    for p in permutations(range(8)):
        f = lambda w: sum((p[ord(c) - 65] * 8**i for i, c in enumerate(w[::-1])))
        if all((p[ord(w[0]) - 65] for e in E for w in e)) and all(
            (f(a) + f(b) == f(c) for a, b, c in E)
        ):
            save(10, list(p))


def c11():
    d = page(11)["data"]
    R = sorted(set(d["rows"]))
    C = d["columns"]
    out = []

    def go(a):
        k = len(a)
        if k == 6:
            out.append(a)
            return
        for w in R:
            if w in a or any((r == k and w[c] != v for r, c, v in d["fixed"])):
                continue
            b = a + [w]
            if all((any((x.startswith("".join((q[i] for q in b))) for x in C)) for i in range(6))):
                go(b)

    go([])
    for o in out:
        save(11, o)


def c12():
    d = page(12)["data"]
    N = d["size"]
    fl = d["fleet"]
    W = {tuple(x) for x in d["water"]}
    out = set()

    def P(L):
        s = set()
        for r in range(N):
            for c in range(N):
                for dr, dc in ((0, 1), (1, 0)):
                    t = tuple(((r + dr * i, c + dc * i) for i in range(L)))
                    if all((x < N and y < N and ((x, y) not in W) for x, y in t)):
                        s.add(t)
        return sorted(s)

    def go(i, a):
        if any(
            (
                sum((r == k for r, _ in a)) > d["rows"][k]
                or sum((c == k for _, c in a)) > d["columns"][k]
                for k in range(N)
            )
        ):
            return
        if i == len(fl):
            out.add(tuple(sorted(a)))
            return
        for t in P(fl[i]):
            if all((max(abs(x - p), abs(y - q)) > 1 for x, y in t for p, q in a)):
                go(i + 1, a + list(t))

    go(0, [])
    for o in out:
        save(12, [list(x) for x in o])


def c13():
    d = page(13)["data"]
    E = d["edges"]
    n = len(d["degree"])
    X = [Int(f"e{i}") for i in range(len(E))]
    s = Solver()
    for x in X:
        s.add(x >= 0, x <= 2)
    for i, g in enumerate(d["degree"]):
        s.add(Sum([x for x, e in zip(X, E) if i in e]) == g)
    for i, v in d["fixed"]:
        s.add(X[i] == v)
    for v in allsol(s, X, 1000):
        v = list(map(int, v))
        seen = {0}
        st = [0]
        while st:
            u = st.pop()
            for (a, b), m in zip(E, v):
                if m and u in (a, b) and (a + b - u not in seen):
                    seen.add(a + b - u)
                    st.append(a + b - u)
        if len(seen) == n:
            save(13, v)


def c14():
    d = page(14)["data"]
    N = d["size"]
    M = {tuple(x): i for i, x in enumerate(d["mirrors"])}
    D = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    fx = {i: v for i, v in d["fixed"]}

    def run(b, p):
        r, c, k = p
        n = 0
        seen = set()
        while 1:
            r += D[k][0]
            c += D[k][1]
            n += 1
            if not (0 <= r < N and 0 <= c < N):
                return [r, c, n]
            if (r, c) in M:
                k = k ^ 1 if b >> M[r, c] & 1 else 3 - k
            if (r, c, k) in seen:
                return [-9, -9, n]
            seen.add((r, c, k))

    for b in range(1 << len(M)):
        if all((b >> i & 1 == v for i, v in fx.items())) and all(
            (run(b, p) == q for p, q in d["probes"])
        ):
            save(14, [b >> i & 1 for i in range(len(M))])


def c15():
    d = page(15)["data"]
    N = d["size"]
    B = {tuple(x) for x in d["black"]}
    X = {(r, c): Int(f"x{r}{c}") for r in range(N) for c in range(N) if (r, c) not in B}
    s = Solver()
    for x in X.values():
        s.add(x >= 1, x <= 9)
    for cs, t in d["runs"]:
        l = [X[tuple(c)] for c in cs]
        s.add(Sum(l) == t)
        if len(l) > 1:
            s.add(Distinct(l))
    for c, v in d["fixed"]:
        s.add(X[tuple(c)] == v)
    for v in allsol(s, list(X.values())):
        save(15, list(map(int, v)))


def c16():
    d = page(16)["data"]
    N = d["size"]
    E = [tuple((tuple(p) for p in e)) for e in d["edges"]]
    X = {e: Bool(str(e)) for e in E}
    s = Solver()
    for r in range(N + 1):
        for c in range(N + 1):
            l = [(x, 1) for e, x in X.items() if (r, c) in e]
            s.add(Or(PbEq(l, 0), PbEq(l, 2)))
    for r in range(N):
        for c in range(N):
            k = d["clues"][r][c]
            if k is not None and k >= 0:
                s.add(
                    PbEq(
                        [
                            (X[e], 1)
                            for e in [
                                ((r, c), (r, c + 1)),
                                ((r + 1, c), (r + 1, c + 1)),
                                ((r, c), (r + 1, c)),
                                ((r, c + 1), (r + 1, c + 1)),
                            ]
                        ],
                        k,
                    )
                )
    for i, v in d["fixed"]:
        s.add(X[E[i]] == bool(v))
    for v in allsol(s, [X[e] for e in E], 200):
        on = [e for e, x in zip(E, v) if x == "True"]
        st = [on[0][0]]
        seen = set(st)
        while st:
            u = st.pop()
            for e in on:
                if u in e:
                    for w in e:
                        if w not in seen:
                            seen.add(w)
                            st.append(w)
        if len(seen) == len(on):
            save(16, [int(x == "True") for x in v])


def c17():
    d = page(17)["data"]
    N = d["size"]
    B = {tuple(x) for x in d["blocked"]}
    F = dict(map(tuple, d["fixed"]))
    o = []

    def go(a):
        r = len(a)
        if r == N:
            o.append(a)
            return
        for c in range(N):
            if (
                (r, c) in B
                or F.get(r, c) != c
                or any((c == x or abs(c - x) == r - i for i, x in enumerate(a)))
            ):
                continue
            go(a + [c])

    go([])
    for a in o:
        save(17, a)


def c18():
    d = page(18)["data"]
    G = d["grid"]
    R = len(G)
    C = len(G[0])
    o = []
    F = [tuple((tuple(x) for x in f)) for f in d["fixed"]]

    def go(occ, used, a):
        f = next(((r, c) for r in range(R) for c in range(C) if (r, c) not in occ), None)
        if f is None:
            o.append(a)
            return
        r, c = f
        for n in ((r, c + 1), (r + 1, c)):
            if n[0] < R and n[1] < C and (n not in occ):
                k = tuple(sorted((G[r][c], G[n[0]][n[1]])))
                if k not in used and all(((f, n) == x or not {f, n} & set(x) for x in F)):
                    go(occ | {f, n}, used | {k}, a + [(f, n)])

    go(frozenset(), frozenset(), [])
    for a in o:
        save(18, [[list(x), list(y)] for x, y in sorted(a)])


def c19():
    d = page(19)["data"]
    N = d["size"]
    g = {n: (r, c) for n, r, c in d["givens"]}
    inv = {v: k for k, v in g.items()}
    o = []

    def go(n, p):
        if n > N * N:
            o.append(p)
            return
        for r in range(N):
            for c in range(N):
                q = (r, c)
                if q in p or g.get(n, q) != q or inv.get(q, n) != n:
                    continue
                if p and max(abs(r - p[-1][0]), abs(c - p[-1][1])) != 1:
                    continue
                go(n + 1, p + [q])

    go(1, [])
    for p in o:
        G = [[0] * N for _ in range(N)]
        for i, (r, c) in enumerate(p):
            G[r][c] = i + 1
        save(19, G)


def c20():
    d = page(20)["data"]
    N = d["size"]
    X = [[Int(f"x{r}{c}") for c in range(N)] for r in range(N)]
    s = Solver()
    for r in range(N):
        s.add(Distinct(X[r]), Distinct([X[i][r] for i in range(N)]))
        for x in X[r]:
            s.add(x >= 1, x <= N)
    for cs, op, t in d["cages"]:
        v = [X[r][c] for r, c in cs]
        a = v[0]
        b = v[-1]
        s.add(
            {
                "=": a == t,
                "+": a + b == t,
                "*": a * b == t,
                "-": Or(a - b == t, b - a == t),
                "/": Or(a == b * t, b == a * t),
            }[op]
        )
    for f in d["fixed"]:
        s.add(X[f[0]][f[1]] == f[2])
    for v in allsol(s, sum(X, [])):
        v = list(map(int, v))
        save(20, [v[i * N : i * N + N] for i in range(N)])


def c21():
    from itertools import permutations

    d = page(21)["data"]
    n = d["people"]
    su = {c[0]: c[2] for c in d["clues"] if c[1] == "sum"}
    for f in permutations(range(n)):
        g = [su[i] - f[i] for i in range(n)]
        if sorted(g) == list(range(n)) and all(
            (
                {
                    "cross": lambda: f[c[0]] - g[c[2]] == c[3],
                    "sum": lambda: True,
                    "first": lambda: f[c[0]] == c[2],
                }[c[1]]()
                for c in d["clues"]
            )
        ):
            save(21, [list(f), g])


def c22():
    d = page(22)["data"]
    n = sum(d["totals"])
    T = d["totals"]
    o = []
    R = d["relations"]

    def go(a):
        k = len(a)
        if k == n:
            if [a.count(v) for v in range(5)] == T:
                o.append(a)
            return
        for v in range(5):
            if a.count(v) < T[v]:
                b = a + [v]
                if all(((p * b[i] + q * b[j]) % 5 == w for i, j, p, q, w in R if max(i, j) == k)):
                    go(b)

    go([])
    for a in o:
        save(22, a)


def c23():
    d = page(23)["data"]
    N = 9
    X = [[Int(f"x{r}{c}") for c in range(N)] for r in range(N)]
    s = Solver()
    U = (
        X
        + [list(c) for c in zip(*X)]
        + [[X[b // 3 * 3 + i // 3][b % 3 * 3 + i % 3] for i in range(9)] for b in range(9)]
        + [[X[i][i] for i in range(9)], [X[i][8 - i] for i in range(9)]]
    )
    for x in sum(X, []):
        s.add(x >= 1, x <= 9)
    for u in U:
        s.add(Distinct(u))
    for r, c, v in d["givens"]:
        s.add(X[r][c] == v)
    for v in allsol(s, sum(X, [])):
        v = list(map(int, v))
        save(23, [v[i * N : i * N + N] for i in range(N)])


def c24():
    from itertools import product, groupby

    d = page(24)["data"]
    R = d["rows"]
    C = d["columns"]
    W = len(C)
    H = len(R)
    runs = lambda l: [len(list(g)) for k, g in groupby(l) if k]
    gv = {(r, c): b for r, c, b in d["givens"]}
    cl = lambda c: [x for x in c if x]
    rc = [
        [
            p
            for p in product((0, 1), repeat=W)
            if runs(p) == cl(R[r]) and all((gv.get((r, i), b) == b for i, b in enumerate(p)))
        ]
        for r in range(H)
    ]
    pre = [
        {q[:k] for q in product((0, 1), repeat=H) if runs(q) == cl(C[c]) for k in range(H + 1)}
        for c in range(W)
    ]
    o = []

    def go(a):
        if len(a) == H:
            o.append(a)
            return
        for p in rc[len(a)]:
            b = a + [p]
            if all((tuple((x[c] for x in b)) in pre[c] for c in range(W))):
                go(b)

    go([])
    for a in o:
        save(24, [list(x) for x in a])


def c25():
    from itertools import permutations

    d = page(25)["data"]
    N = 5
    H = {(r, c): k for r, c, k in d["horizontal"]}
    V = {(r, c): k for r, c, k in d["vertical"]}
    g = {(r, c): v for r, c, v in d["givens"]}
    k = lambda a, b: (abs(a - b) == 1) | (a == 2 * b or b == 2 * a) << 1
    o = []

    def go(a):
        r = len(a)
        if r == N:
            o.append(a)
            return
        for p in permutations(range(1, N + 1)):
            if (
                all((k(p[c], p[c + 1]) == H.get((r, c), k(p[c], p[c + 1])) for c in range(N - 1)))
                and all((g.get((r, c), p[c]) == p[c] for c in range(N)))
                and all((p[c] != q[c] for q in a for c in range(N)))
                and (
                    not r
                    or all(
                        (
                            k(a[-1][c], p[c]) == V.get((r - 1, c), k(a[-1][c], p[c]))
                            for c in range(N)
                        )
                    )
                )
            ):
                go(a + [list(p)])

    go([])
    for a in o:
        save(25, a)


def c26():
    d = page(26)["data"]
    N = 6
    X = [[Int(f"x{r}{c}") for c in range(N)] for r in range(N)]
    s = Solver()
    for r in range(N):
        s.add(Distinct(X[r]), Distinct([X[i][r] for i in range(N)]))
        for x in X[r]:
            s.add(x >= 1, x <= N)
    for a, b, c, e, t in d["sums"]:
        s.add(X[a][b] + X[c][e] == t)
    for r, c, v in d["givens"]:
        s.add(X[r][c] == v)
    for v in allsol(s, sum(X, [])):
        v = list(map(int, v))
        save(26, [v[i * N : i * N + N] for i in range(N)])


def c27():
    from itertools import permutations

    d = page(27)["data"]
    P = list(permutations(range(5)))
    for a in P:
        for b in P:
            for c in P:
                A = [range(5), a, b, c]
                if all((list(A[x]).index(v) == list(A[y]).index(w) for x, v, y, w in d["clues"])):
                    save(27, [list(t) for t in zip(a, b, c)])


def c28():
    from itertools import product

    d = page(28)["data"]
    H = len(d["rows"])
    W = len(d["cols"])
    w = {(x[0], x[1]): x[2:] for x in d["windows"]}
    g = {(r, c): v for r, c, v in d["givens"]}
    ct = lambda l: [list(l).count(k) for k in range(3)]
    o = []

    def go(a):
        r = len(a)
        if r == H:
            if all((ct(c) == d["cols"][i] for i, c in enumerate(zip(*a)))):
                o.append(a)
            return
        for p in product(range(3), repeat=W):
            if (
                ct(p) == d["rows"][r]
                and all((g.get((r, c), p[c]) == p[c] for c in range(W)))
                and (
                    not r
                    or all(
                        (
                            ct(a[-1][c : c + 2] + p[c : c + 2])
                            == w.get((r - 1, c), ct(a[-1][c : c + 2] + p[c : c + 2]))
                            for c in range(W - 1)
                        )
                    )
                )
            ):
                go(a + [p])

    go([])
    for a in o:
        save(28, [list(x) for x in a])


def c29():
    from itertools import permutations

    d = page(29)["data"]
    for p in permutations(range(d["residents"])):
        if all(((p[a] < p[b]) == bool(v) for a, b, v in d["comparisons"])):
            save(29, list(p))


def c30():
    d = page(30)["data"]
    N = d["size"]
    W = {(r, c): k for r, c, k in d["walls"]}
    O = [(r, c) for r in range(N) for c in range(N) if (r, c) not in W]
    D = ((0, 1), (1, 0), (0, -1), (-1, 0))
    ix = {p: i for i, p in enumerate(O)}
    see = []
    for r, c in O:
        m = 0
        for a, b in D:
            x, y = (r + a, c + b)
            while (x, y) in ix:
                m |= 1 << ix[x, y]
                x += a
                y += b
        see.append(m)
    adj = [
        (sum((1 << ix[r + a, c + b] for a, b in D if (r + a, c + b) in ix)), k)
        for (r, c), k in W.items()
    ]
    o = []

    def go(i, b, l, no):
        if i == len(O):
            if (
                l == (1 << len(O)) - 1
                and all(((b & m).bit_count() == k for m, k in adj if k is not None and k >= 0))
                and all((b >> ix[r, c] & 1 == v for r, c, v in d["anchors"]))
            ):
                o.append(b)
            return
        go(i + 1, b, l, no)
        if not see[i] & b:
            go(i + 1, b | 1 << i, l | see[i] | 1 << i, no)

    go(0, 0, 0, 0)
    for b in o:
        save(30, [list(p) for i, p in enumerate(O) if b >> i & 1])


def c31():
    from itertools import combinations

    d = page(31)["data"]
    G = d["values"]
    N = len(G)
    A = [(r, c) for r in range(N) for c in range(N)]
    for s in combinations(A, d["shaded_count"]):
        S_ = set(s)
        if any(((r, c + 1) in S_ or (r + 1, c) in S_ for r, c in s)) or any(
            (((r, c) in S_) != bool(v) for r, c, v in d["anchors"])
        ):
            continue
        ok = all(
            (
                len(l) == len(set(l))
                for l in [[G[r][c] for c in range(N) if (r, c) not in S_] for r in range(N)]
                + [[G[r][c] for r in range(N) if (r, c) not in S_] for c in range(N)]
            )
        )
        if not ok:
            continue
        U = set(A) - S_
        st = [min(U)]
        seen = set(st)
        while st:
            r, c = st.pop()
            for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if q in U and q not in seen:
                    seen.add(q)
                    st.append(q)
        if seen == U:
            save(31, [list(x) for x in s])


def c32():
    from itertools import permutations

    d = page(32)["data"]
    for p in permutations(range(1, 9)):
        if all((sum((p[i] for i in I)) == t for I, t in d["clues"])) and all(
            (p[i] == v for i, v in d["givens"])
        ):
            save(32, list(p))


def c33():
    d = page(33)["data"]
    N = 5
    X = {(r, c): Int(f"x{r}{c}") for r in range(N) for c in range(N)}
    s = Solver()
    for x in X.values():
        s.add(x >= 0, x <= 1)
    for r, c, k in d["clues"]:
        s.add(
            Sum([X[a, b] for a in range(r - 1, r + 2) for b in range(c - 1, c + 2) if (a, b) in X])
            == k
        )
    for r, c, v in d["anchors"]:
        s.add(X[r, c] == v)
    for v in allsol(s, list(X.values())):
        v = list(map(int, v))
        save(33, [v[i * N : i * N + N] for i in range(N)])


def c34():
    from itertools import permutations

    d = page(34)["data"]
    for p in permutations(range(8)):
        if all((p.index(b) - p.index(a) == k for a, b, k in d["offsets"])):
            save(34, list(p))


def c35():
    from itertools import product

    d = page(35)["data"]
    tok = None
    for p in product((0, 1), repeat=7):
        if all((sum((p[i] for i in I)) % 2 == v for I, v in d["groups"])):
            tok = save(35, list(p)) or tok
    return tok


def dispatch():
    g = [r["value"] for r in INNER if r["type"] == "grid"]
    X = [[Int(f"x{r}{c}") for c in range(9)] for r in range(9)]
    s = Solver()
    for x in sum(X, []):
        s.add(x >= 1, x <= 9)
    for u in (
        X
        + [list(c) for c in zip(*X)]
        + [[X[b // 3 * 3 + i // 3][b % 3 * 3 + i % 3] for i in range(9)] for b in range(9)]
    ):
        s.add(Distinct(u))
    for r in range(9):
        for c in range(9):
            if g[r][c] != "0":
                s.add(X[r][c] == int(g[r][c]))
    while s.check() == sat:
        m = s.model()
        V = [[m[x].as_long() for x in row] for row in X]
        t = "".join(
            (
                q[V[r][c] - 1]
                for r, c, q in (json.loads(x["value"]) for x in INNER if x["type"] == "glyph")
            )
        )
        put(1, t)
        s.add(Or([X[r][c] != V[r][c] for r in range(9) for c in range(9)]))


def stage01():
    j = obs(1, 0)[0]["json"]
    T = {}
    for s, i, o, n in j["probes"]:
        T[s, o] = (i, n)
    s = 0
    a = ""
    for o in j["target"]:
        i, s = T[s, o]
        a += str(i)
    j = obs(1, 1)[0]["json"]
    al = j["alphabet"]
    L = j["original_length"]
    out = {}
    for r in j["records"]:
        f = set()
        for c in r["copies"]:
            if len(c) == L + 1:
                B = {c[:i] + c[i + 1 :] for i in range(L + 1)}
            else:
                continue
            for b in B:
                for i in range(L):
                    for x in al:
                        w = b[:i] + x + b[i + 1 :]
                        if (
                            zlib.crc32(w.encode()) == r["crc32"]
                            and w not in f
                            and all((ed(w, q) <= 2 for q in r["copies"]))
                        ):
                            f.add(w)
        out[r["index"]] = f
    b = "".join((min(out[i]) for i in sorted(out)))
    finish(1, [a, b])


def stage02():
    from itertools import combinations
    from functools import lru_cache

    j = obs(2, 0)[0]["json"]
    w = j["weights"]
    C = j["capacity"]
    n = len(w)
    I = {frozenset(p) for p in j["incompatibilities"]}
    F = []
    for m in range(1, 1 << n):
        s = [i for i in range(n) if m >> i & 1]
        if sum((w[i] for i in s)) <= C and (
            not any((frozenset(p) in I for p in combinations(s, 2)))
        ):
            F.append((s, m))
    F.sort()
    by = {i: [(s, m) for s, m in F if s[0] == i] for i in range(n)}

    @lru_cache(None)
    def best(u):
        if u == (1 << n) - 1:
            return 0
        i = next((i for i in range(n) if not u >> i & 1))
        return 1 + min((best(u | m) for s, m in by[i] if not u & m))

    u = 0
    o = []
    k = best(0)
    while u != (1 << n) - 1:
        i = next((i for i in range(n) if not u >> i & 1))
        s, m = next(((s, m) for s, m in by[i] if not u & m and 1 + best(u | m) == best(u)))
        o.append(s)
        u |= m
    a = f"{k}|" + ";".join((",".join(map(str, s)) for s in o))
    j = obs(2, 1)[0]["json"]
    N = 8
    X = [Int(f"x{i}") for i in range(64)]
    s = Solver()
    for x in X:
        s.add(x >= 1, x <= 8)
    for r in range(8):
        s.add(Distinct(X[r * 8 : r * 8 + 8]), Distinct(X[r::8]))
    for c in j["cages"]:
        s.add(Sum([X[i] for i in c["cells"]]) == c["sum"])
    for i, v in j["givens"]:
        s.add(X[i] == v)
    while s.check() == sat:
        m = s.model()
        v = [m[x].as_long() for x in X]
        b = "".join(map(str, v))
        if finish(2, [a, b]):
            break
        s.add(Or([x != y for x, y in zip(X, v)]))


def stage03():
    from itertools import permutations
    from functools import lru_cache

    j = obs(3, 0)[0]["json"]
    nm = j["names"]
    ix = {x: i for i, x in enumerate(nm)}
    K = [(ix[c["a"]], ix[c["b"]], c["kind"], c["value"]) for c in j["constraints"]]
    P = []

    def go(p):
        k = len(p)
        if k == 10:
            P.append(p)
            return
        for v in range(10):
            if v in p:
                continue
            q = p + [v]
            if all(
                (
                    {
                        "distance": abs(q[a] - q[b]) == t,
                        "before": q[a] < q[b],
                        "parity": abs(q[a] - q[b]) % 2 == t,
                        "gap": abs(q[a] - q[b]) >= t,
                    }[kd]
                    for a, b, kd, t in K
                    if max(a, b) == k
                )
            ):
                go(q)

    go([])
    A_ = [",".join((nm[p.index(i)] for i in range(10))) for p in P]
    j = obs(3, 1)[0]["json"]
    C = j["costs"]
    n = 15
    pre = [0] * n
    for a, b in j["precedence"]:
        pre[b] |= 1 << a
    full = (1 << n) - 1

    @lru_cache(None)
    def f(m, u):
        if m == full:
            return (0, ()) if u == 14 else None
        b = None
        for v in range(n):
            if (
                not m >> v & 1
                and C[u][v] is not None
                and (pre[v] & ~m == 0)
                and (v != 14 or m | 1 << 14 == full)
            ):
                r = f(m | 1 << v, v)
                if r:
                    t = (r[0] + C[u][v], (v,) + r[1])
                    if b is None or t < b:
                        b = t
        return b

    r = f(1, 0)
    b = f"{r[0]}|" + ",".join(map(str, (0,) + r[1]))
    for a in A_:
        finish(3, [a, b])


def stage04():
    j = obs(4, 0)[0]["json"]
    B = j["base"]
    H = len(B)
    W = len(B[0])
    mv = j["moves"]
    ob = j["observations"]
    a = None
    D0 = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    res = []
    for rf in (1, -1):
        for ro in range(4):
            D = [D0[(rf * k + ro) % 4] for k in range(4)]
            for y0 in range(H):
                for x0 in range(W):
                    x, y = (x0, y0)
                    e = int(B[y][x] != ob[0])
                    ok = True
                    for m, o in zip(mv, ob[1:]):
                        x += D[m][0]
                        y += D[m][1]
                        if not (0 <= x < W and 0 <= y < H):
                            ok = False
                            break
                        e += B[y][x] != o
                    if ok and e == 7:
                        res.append(f"{x0},{y0}|{x},{y}")
    a = next((r for r in res if hashlib.sha256(r.encode()).hexdigest() == j["answer_sha256"]))
    g, net = [f["json"] for f in obs(4, 1)]
    G = {}
    for q in g["gates"]:
        c = [
            (p, f, s)
            for p in range(3, 10)
            for f in range(p)
            for s in range(1, p)
            if sum((((t - f) % p < s) != bool(v) for t, v in q["observations"])) == q["faults"]
        ]
        G[q["gate"]] = c[0]
    E = net["edges"]
    nodes = net["nodes"]
    c1, c2 = net["checkpoints"]
    adj = {}
    for e in E:
        adj.setdefault(e[1], []).append(e)
    for either in (False, True):
        best = {n: {} for n in nodes}
        best["N00"][None, 0, 0, 0, 0, 0, 0] = (0, ("N00",), None)
        for n in nodes:
            for (col, cm, ck, v, t, en, ri), (cost, path, vid) in list(best[n].items()):
                for i, _, d, toll, du, ene, rk, c, gt in adj.get(n, []):
                    if en + ene > net["energy"] or ri + rk > net["risk"]:
                        continue
                    p, f, s = G[gt]
                    T = t
                    while (T - f) % p >= s:
                        T += 1
                    T += du
                    if T > net["deadline"]:
                        continue
                    fee = net["change_fee"] if col is not None and c != col else 0
                    nk = ck | (1 if d == c1 else 2 if d == c2 else 0)
                    for use in (0, 1):
                        if use and (v != 1 or c != net["permit_color"]):
                            continue
                        nv = 2 if use else v
                        if nv == 0 and (d == c1 or (either and d == c2)):
                            nv = 1
                        k = (c, cm | 1 << c, nk, nv, T, en + ene, ri + rk)
                        val = (
                            cost + fee + (max(0, toll - net["permit_discount"]) if use else toll),
                            path + (d,),
                            i if use else vid,
                        )
                        if k not in best[d] or val < best[d][k]:
                            best[d][k] = val
        fin = sorted(
            (
                (v[0], k[4], v[1], v[2])
                for k, v in best[nodes[-1]].items()
                if k[1] == 15 and k[2] == 3 and (k[3] == 2)
            )
        )
        if fin:
            co, ar, pa, vi = fin[0]
            b = (
                ";".join((f"{t}:{p},{f},{s}" for t, (p, f, s) in sorted(G.items())))
                + "|"
                + ">".join(pa)
                + f"|{vi}|{co}|{ar}"
            )
            if finish(4, [a, b]):
                break


def stage05():
    j = obs(5, 0)[0]["json"]
    it = j["items"]
    M = 1000

    def subs(l):
        L = [(0, 0, (0,) * 5)] + []
        for x in l:
            L = L + [
                (
                    a + x["mass"],
                    b + x["flux"],
                    c[: x["class"]] + (c[x["class"]] + 1,) + c[x["class"] + 1 :],
                )
                for a, b, c in L
            ]
        return L

    p, q = (it[:18], it[18:])
    T = (j["total_mass"], j["total_flux"], tuple(j["class_counts"]))
    D = {k: i for i, k in enumerate(subs(p))}
    sol = []
    for i, (a, b, c) in enumerate(subs(q)):
        k = (T[0] - a, T[1] - b, tuple((x - y for x, y in zip(T[2], c))))
        if k in D:
            sol.append(
                ",".join(
                    sorted(
                        [p[z]["id"] for z in range(18) if D[k] >> z & 1]
                        + [q[z]["id"] for z in range(18) if i >> z & 1]
                    )
                )
            )
    j = obs(5, 1)[0]["json"]
    O = [
        [l for l, s in j["locations"] if sum((a != b for a, b in zip(s, v))) == 11]
        for _, v in j["aliases"]
    ]
    out = []

    def go(a):
        if len(a) == len(O):
            out.append(",".join((a[i] for i in range(len(O)))))
            return
        i = min(
            (i for i in range(len(O)) if i not in a),
            key=lambda i: sum((l not in a.values() for l in O[i])),
        )
        for l in O[i]:
            if l not in a.values():
                go({**a, i: l})

    go({})
    r = [x for x in out if hashlib.sha256(x.encode()).hexdigest() == j["answer_sha256"]]
    finish(5, [sol[0], r[0]])


def stage06():
    from itertools import combinations

    j = obs(6, 0)[0]["json"]
    C = j["costs"]
    n = len(C)
    nb = [[a + b - i for a, b in j["edges"] if i in (a, b)] for i in range(n)]
    lo = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        lo[i] = lo[i + 1] + min(C[i])
    best = (10**9, ())

    def go(a, c):
        nonlocal best
        i = len(a)
        if c + lo[i] > best[0]:
            return
        if i == n:
            best = min(best, (c, tuple(a)))
            return
        for k in sorted(range(4), key=lambda k: C[i][k]):
            if all((u >= i or a[u] != k for u in nb[i])):
                go(a + [k], c + C[i][k])

    go([], 0)
    a = f"{best[0]}|" + "".join(map(str, best[1]))
    j = obs(6, 1)[0]["json"]
    N = j["vertices"]
    Q = [(sum((1 << v for v in q["vertices"])), q["left_count"]) for q in j["quotas"]]
    adj = [[0] * N for _ in range(N)]
    for u, v, w in j["edges"]:
        adj[u][v] = adj[v][u] = w
    b = (10**9,)
    for s in combinations(range(1, N), j["left_size"] - 1):
        s = (0,) + s
        m = sum((1 << v for v in s))
        if all(((m & q).bit_count() == k for q, k in Q)):
            c = sum((w for u, v, w in j["edges"] if (m >> u ^ m >> v) & 1))
            b = min(b, (c, s))
    b = f"{b[0]}|" + ",".join(map(str, b[1]))
    finish(6, [a, b])


def stage07():
    from functools import lru_cache
    from collections import Counter

    j = obs(7, 0)[0]["json"]
    J = j["jobs"]
    n = len(J)
    sys.setrecursionlimit(10000)

    @lru_cache(None)
    def f(c, jr, mr):
        if all((x == 3 for x in c)):
            return (max(jr), ())
        b = None
        for i in range(n):
            if c[i] < 3:
                m, d = J[i][c[i]]
                t = max(jr[i], mr[m]) + d
                r = f(
                    c[:i] + (c[i] + 1,) + c[i + 1 :],
                    jr[:i] + (t,) + jr[i + 1 :],
                    mr[:m] + (t,) + mr[m + 1 :],
                )
                v = (r[0], (i,) + r[1])
                if b is None or v < b:
                    b = v
        return b

    r = f((0,) * n, (0,) * n, (0,) * j["machines"])
    a = f"{r[0]}|" + ",".join(map(str, r[1]))
    L, Rr = [x["json"] for x in obs(7, 1)]
    cal = Rr["calibration"]
    T = []
    for k in range(5):
        (_, off), ax, sg = max(
            (
                (Counter((r[k] - s * l[ax] for l, r in cal)).most_common(1)[0][::-1], ax, s)
                for ax in range(5)
                for s in (1, -1)
            )
        )
        T.append((ax, sg, off))
    o = []
    for l in sorted(L["records"], key=lambda x: x["id"]):
        m = [
            r["id"]
            for r in Rr["records"]
            if sum(
                (s * l["signature"][a] + f == r["signature"][k] for k, (a, s, f) in enumerate(T))
            )
            == 4
        ]
        if len(m) != 1:
            pass
        o.append(l["id"] + ":" + m[0])
    b = ",".join(o)
    finish(7, [a, b])


def stage08():
    import re
    from ortools.sat.python import cp_model as cp

    j = obs(8, 0)[0]["json"]
    N = 24

    def pats(q):
        runs, t = (q["runs"], q["total"])
        nul = runs.count(None)
        rest = t - sum((x or 0 for x in runs))
        o = []

        def fill(i, cur, left, nl):
            if i == len(runs):
                if left == 0:
                    place(cur, 0, 0, [])
                return
            if runs[i] is not None:
                fill(i + 1, cur + [runs[i]], left, nl)
            else:
                for v in [left] if nl == 1 else range(1, left - nl + 2):
                    if v >= 1:
                        fill(i + 1, cur + [v], left - v, nl - 1)

        def place(L, k, pos, bits):
            if k == len(L):
                o.append(bits + [0] * (N - len(bits)))
                return
            need = sum(L[k:]) + len(L) - k - 1
            for s in range(pos, N - need + 1):
                place(
                    L,
                    k + 1,
                    s + L[k] + 1,
                    bits + [0] * (s - len(bits)) + [1] * L[k] + ([0] if s + L[k] < N else []),
                )

        fill(0, [], rest, nul)
        return o

    rp = [pats(q) for q in j["rows"]]
    cpat = [pats(q) for q in j["columns"]]
    m = cp.CpModel()
    X = [[m.NewBoolVar(f"{r},{c}") for c in range(N)] for r in range(N)]
    for r in range(N):
        m.AddAllowedAssignments(X[r], rp[r])
        m.AddAllowedAssignments([X[i][r] for i in range(N)], cpat[r])
    for q, (a, b) in enumerate([(0, 0), (0, 12), (12, 0), (12, 12)]):
        m.Add(sum((X[a + i][b + k] for i in range(12) for k in range(12))) == j["quadrants"][q])
    m.Add(sum((X[i][i] for i in range(N))) == j["diagonals"][0])
    m.Add(sum((X[i][N - 1 - i] for i in range(N))) == j["diagonals"][1])
    s = cp.CpSolver()
    s.parameters.num_workers = 4
    s.parameters.max_time_in_seconds = 400
    st = s.Solve(m)
    v = [s.Value(x) for r in X for x in r]
    a = "".join(map(str, v))
    import re

    o = obs(8, 1)
    card = o[0]["json"]
    T = {}
    for f in o[1:]:
        d = base64.b64decode(f["base64"])
        h = re.match(b"P6\\s+(\\d+)\\s+(\\d+)\\s+(\\d+)\\s", d)
        w, H = (int(h[1]), int(h[2]))
        p = d[h.end() :]
        assert w == H == 24 and len(p) == w * H * 3
        g = lambda r, c: tuple(p[(r * w + c) * 3 : (r * w + c) * 3 + 3])
        R_ = range(1, 23)
        T[f["name"].split("/")[-1][:-4]] = [
            [g(0, i) for i in R_],
            [g(i, 23) for i in R_],
            [g(23, 23 - i) for i in R_],
            [g(23 - i, 0) for i in R_],
        ]
    dark = {(t, s): all((max(q) <= 6 for q in e)) for t, E in T.items() for s, e in enumerate(E)}
    th = card["threshold"]
    n = card["size"]
    D = lambda a, b: sum((abs(x - y) for p, q in zip(a, b[::-1]) for x, y in zip(p, q)))
    M = {}
    es = [k for k in dark if not dark[k]]
    for i, k in enumerate(es):
        for l in es[i + 1 :]:
            if k[0] != l[0] and D(T[k[0]][k[1]], T[l[0]][l[1]]) <= th:
                M.setdefault(k, set()).add(l)
                M.setdefault(l, set()).add(k)
    out = []

    def go(a):
        i = len(a)
        if i == n * n:
            out.append(a)
            return
        if len(out) > 5:
            return
        r, c = divmod(i, n)
        used = {t for t, _ in a}
        if c:
            cand = {(t, (3 - s) % 4) for t, s in M.get((a[-1][0], (1 - a[-1][1]) % 4), ())}
        elif r:
            cand = {(t, (0 - s) % 4) for t, s in M.get((a[i - n][0], (2 - a[i - n][1]) % 4), ())}
        else:
            cand = {(card["anchor"], k) for k in range(4)}
        for t, k in sorted(cand):
            if t in used:
                continue
            e = lambda s: (t, (s - k) % 4)
            if [dark[e(s)] for s in range(4)] != [r == 0, c == n - 1, r == n - 1, c == 0]:
                continue
            if r and e(0) not in M.get((a[i - n][0], (2 - a[i - n][1]) % 4), ()):
                continue
            go(a + [(t, k)])

    go([])
    for x in out:
        b = ",".join((f"{t}:{k}" for t, k in x))
        if finish(8, [a, b]):
            break


def stage09():
    from collections import Counter, defaultdict

    bal, cl, me = [f["json"] for f in obs(9, 0)]
    dd = lambda l: list({x["id"]: x for x in l}.values())
    off = {}
    for t in {c["terminal"] for c in cl["clock_calibration"]}:
        off[t], n = Counter(
            (c["raw"] - c["trusted"] for c in cl["clock_calibration"] if c["terminal"] == t)
        ).most_common(1)[0]
        assert n == 5
    conv = lambda r, a: (2 * cl["rates"][r][0] * a + cl["rates"][r][1]) // (2 * cl["rates"][r][1])
    P, Cr, Rf = (dd(me["events"]), dd(cl["credits"]), dd(me["refunds"]))
    gp = defaultdict(list)
    gc = defaultdict(list)
    for p in P:
        gp[p["terminal"], p["auth"], p["rate"], conv(p["rate"], p["minor"])].append(p)
    for c in Cr:
        gc[c["terminal"], c["auth"], c["rate"], c["settled_minor"]].append(
            (c["raw_time"] - off[c["terminal"]], c["destination"])
        )
    dest = {}
    for k, ps in gp.items():
        ps.sort(key=lambda p: (p["time"], p["id"]))
        cs = sorted(gc[k])
        assert len(ps) == len(cs), (ps, cs)
        if len({p["time"] for p in ps}) < len(ps):
            pass
        for p, (t, d) in zip(ps, cs):
            if t - p["time"] not in (0, 1):
                pass
            dest[p["id"]] = d
    B = dict(bal["opening"])
    pm = {p["id"]: p for p in P}
    for p in P:
        B[p["source"]] -= p["minor"]
        B[dest[p["id"]]] += conv(p["rate"], p["minor"])
    for r in Rf:
        p = pm[r["payment"]]
        B[p["source"]] += r["minor"]
        B[dest[p["id"]]] -= conv(p["rate"], r["minor"])
    df = [
        (k, bal["reported_close"][k] - B[k]) for k in sorted(B) if bal["reported_close"][k] != B[k]
    ]
    a = ",".join((f"{k}:{v}" for k, v in df))
    j = obs(9, 1)[0]["json"]
    it = j["items"]
    bg = j["budgets"]
    best = [-1, None]
    suf = [0] * (len(it) + 1)
    for i in range(len(it) - 1, -1, -1):
        suf[i] = suf[i + 1] + it[i]["value"]

    def go(i, c, v, s):
        if v + suf[i] < best[0]:
            return
        if i == len(it):
            if v > best[0] or s < best[1]:
                best[:] = [v, s]
            return
        n = [x + y for x, y in zip(c, it[i]["costs"])]
        if all((x <= y for x, y in zip(n, bg))):
            go(i + 1, n, v + it[i]["value"], s + [it[i]["id"]])
        go(i + 1, c, v, s)

    go(0, [0] * 3, 0, [])
    b = f"{best[0]}|" + ",".join(best[1])
    finish(9, [a, b])


def stage10():
    lx, lg = [f["json"] for f in obs(10, 0)]
    E = [(e["gloss"], e["encoded"]) for e in lx["examples"]]
    sy = lx["symbols"]
    sols = []

    def spl(g, e, d):
        o = []
        for a in (2, 3, 4):
            for b in (2, 3, 4):
                c = len(e) - a - b
                if 2 <= c <= 4:
                    n = dict(d)
                    ok = True
                    for s, w in zip(g, (e[:a], e[a : a + b], e[a + b :])):
                        if s in n:
                            if n[s] != w:
                                ok = False
                                break
                        else:
                            if any((w.startswith(x) or x.startswith(w) for x in n.values())):
                                ok = False
                                break
                            n[s] = w
                    if ok:
                        o.append(n)
        return o

    def go(d, todo):
        if not todo:
            sols.append(d)
            return
        best = None
        rest = []
        for x in todo:
            o = spl(*x, d)
            if not o:
                return
            if len(o) == 1 and o[0] == d:
                continue
            rest.append(x)
            if best is None or len(o) < len(best):
                best = o
            if len(best) == 1:
                pass
        if best is None:
            sols.append(d)
            return
        for n in best:
            go(n, rest)

    go({}, E)
    out = []
    for d in sols:
        inv = {v: k for k, v in d.items()}
        e = lg["encoded"]
        m = ""
        i = 0
        while i < len(e):
            w = next((e[i : i + k] for k in (2, 3, 4) if e[i : i + k] in inv), None)
            if w is None:
                break
            m += inv[w]
            i += len(w)
        if i == len(e) and len(m) == lg["symbol_count"] and (zlib.crc32(m.encode()) == lg["crc32"]):
            out.append(m + "|" + ",".join((d[s] for s in sy)))
    j = obs(10, 1)[0]["json"]
    cal = {}
    for dev in sorted({c["device"] for c in j["calibration"]}):
        c = [(x["reference"], x["raw"]) for x in j["calibration"] if x["device"] == dev]
        s = []
        for g in j["gain_options"]:
            for p in range(j["step_period_bounds"][0], j["step_period_bounds"][1] + 1):
                for t0, r0 in c:
                    b = r0 - g * t0 - t0 // p
                    bad = sum((g * t + b + t // p != r for t, r in c))
                    if bad == j["bad_per_device"] and abs(b) <= 800:
                        s.append((g, b, p))
        (cal[dev],) = set(s)
    ev = []
    for e in j["events"]:
        g, b, p = cal[e["device"]]
        t = int((e["raw"] - b) / (g + 1 / p))
        h = [x for x in range(t - 20, t + 21) if g * x + b + x // p == e["raw"]]
        assert len(h) == 1
        ev.append((h[0], e["id"]))
    assert len({t for t, _ in ev}) == len(ev)
    b = (
        ",".join((i for _, i in sorted(ev)))
        + "|"
        + ";".join((f"{d}:{g},{b},{p}" for d, (g, b, p) in cal.items()))
    )
    finish(10, [out[0], b])


def stage11():
    import numpy as np
    from scipy.spatial import cKDTree
    from collections import Counter, defaultdict

    cat, pl = [f["json"] for f in obs(11, 0)]
    ids = [s[0] for s in cat["stars"]]
    Z = np.array([complex(*s[1:]) for s in cat["stars"]])
    pos = dict(zip(ids, range(len(ids))))
    det = np.array([complex(*x) for x in pl["detected_stars"]])
    fid = np.array([complex(*x) for x in pl["fiducials"]])
    cd = np.array([pos[i] for i in pl["possible_fiducial_ids"]])
    tD = cKDTree(np.c_[det.real, det.imag])
    res = []
    for rf in (0, 1):
        W = Z.conj() if rf else Z
        F = W[cd]
        for i in range(len(cd)):
            for k in range(len(cd)):
                if i == k:
                    continue
                a = (fid[1] - fid[0]) / (F[k] - F[i])
                if not 0.75 < abs(a) < 2.5:
                    continue
                b = fid[0] - a * F[i]
                Y = a * F + b
                dm = np.abs(Y[None] - fid[:, None])
                if dm.min(1).max() > 40:
                    continue
                m = dm.argmin(1)
                if len(set(m)) < 5:
                    continue
                A = np.c_[F[m], np.ones(5)]
                (a, b), *_ = np.linalg.lstsq(A, fid, rcond=None)
                e = np.abs(a * F[m] + b - fid).max()
                if e > 8:
                    continue
                for _ in range(5):
                    Y = a * W + b
                    d, q = tD.query(np.c_[Y.real, Y.imag])
                    g = np.where(d < 5)[0]
                    x = np.r_[W[g], F[m]]
                    y = np.r_[det[q[g]], fid]
                    (a, b), *_ = np.linalg.lstsq(np.c_[x, np.ones(len(x))], y, rcond=None)
                Y = a * W + b
                d, q = tD.query(np.c_[Y.real, Y.imag])
                g = np.where(d <= 4)[0]
                fe = np.abs(a * F[m] + b - fid).max()
                res.append(
                    (
                        len(g),
                        fe,
                        abs(a),
                        rf,
                        sorted((ids[i] for i in g)),
                        sorted((ids[cd[z]] for z in m)),
                        len(set(q[g])),
                        sorted(d[d < 12])[-6:],
                        d[g].max(),
                    )
                )
    res.sort(key=lambda r: -r[0])
    r = res[0]
    a_ = ",".join(r[4]) + "|" + ",".join(r[5])
    C = obs(11, 1)[0]["json"]
    N = {}
    V = {}
    TT = {"um": "present", "ak": "past", "es": "future"}
    for e in C["examples"]:
        g = e["gloss"]
        for w in e["utterance"].split():
            k, t, x = (
                (N, w[2:], (g[0], g[1]))
                if w[:2] == "qu"
                else (N, w[2:], (g[3], g[4])) if w[:2] == "za" else (V, w[:-2], (g[2],))
            )
            if x[0] != "?":
                assert k.setdefault(t, x) == x
    o = []
    for q in C["queries"]:
        s = ob = v = t = None
        for w in q.split():
            if w[:2] == "qu":
                s = N[w[2:]]
            elif w[:2] == "za":
                ob = N[w[2:]]
            else:
                v = V[w[:-2]][0]
                t = TT[w[-2:]]
        o.append("-".join([*s, v, *ob, t]))
    b = "|".join(o)
    finish(11, [a_, b])


def stage12():
    from itertools import permutations
    from ortools.sat.python import cp_model as cp

    j = obs(12, 0)[0]["json"]
    n = 9
    L = [{r: i for i, r in enumerate(p)} for p in j["left_preferences"]]
    Rk = [{l: i for i, l in enumerate(p)} for p in j["right_preferences"]]
    C = j["costs"]
    best = None
    for p in permutations(range(n)):
        q = [0] * n
        for l, r in enumerate(p):
            q[r] = l
        if any(
            (L[l][r] < L[l][p[l]] and Rk[r][l] < Rk[r][q[r]] for l in range(n) for r in range(n))
        ):
            continue
        v = (sum((C[l][p[l]] for l in range(n))), p)
        best = min(best, v) if best else v
    a = f"{best[0]}|" + ",".join(map(str, best[1]))
    j = obs(12, 1)[0]["json"]
    E = j["events"]
    m = cp.CpModel()
    X = {e: m.NewIntVar(0, 23, e) for e in E}
    m.AddAllDifferent(list(X.values()))
    for x, y in j["precedence"]:
        m.Add(X[x] < X[y])
    for g in j["groups"]:
        s = sorted(g["members"])
        m.Add(sum((X[e] for e in s)) == g["slot_sum"])
        m.Add(sum(((i + 1) * X[e] for i, e in enumerate(s))) == g["weighted"])
    out = []

    class CB(cp.CpSolverSolutionCallback):

        def on_solution_callback(self):
            o = ",".join(sorted(E, key=lambda e: self.Value(X[e])))
            if zlib.crc32(o.encode()) == j["order_crc32"]:
                out.append(o)

    s = cp.CpSolver()
    s.parameters.enumerate_all_solutions = True
    s.parameters.max_time_in_seconds = 300
    s.Solve(m, CB())
    finish(12, [a, out[0]])


def stage13():
    import heapq
    from collections import deque

    G = obs(13, 0)[0]["json"]
    R_ = G["rows"]
    D = {"D": (1, 0), "L": (0, -1), "R": (0, 1), "U": (-1, 0)}
    S0 = next(((r, c) for r, x in enumerate(R_) for c, y in enumerate(x) if y == "S"))

    def step(s, m):
        r, c, k, b, t = s
        if m == "W":
            return ((r, c, k, b, (t + 1) % 5), 1)
        r += D[m][0]
        c += D[m][1]
        x = R_[r][c]
        if x == "#":
            return
        w = 3 if x == "~" else 1
        if x in "abc":
            i = "abc".index(x)
            if k[i] == 0:
                k = k[:i] + (1,) + k[i + 1 :]
        elif x in "ABC":
            i = "ABC".index(x)
            if k[i] == 0:
                return
            if k[i] == 1:
                k = k[:i] + (2,) + k[i + 1 :]
        elif x in "1234":
            b ^= 1 << int(x) - 1
        elif x == "!" and b != 15:
            return
        elif x == "%" and b & 5 != 5:
            return
        elif x == "?" and (t + w) % 5 > 1:
            return
        elif x == "X" and (b != 15 or k != (2, 2, 2)):
            return
        return ((r, c, k, b, (t + w) % 5), w)

    s0 = (*S0, (0, 0, 0), 0, 0)
    rev = {s0: []}
    dq = deque([s0])
    goal = []
    while dq:
        s = dq.popleft()
        if R_[s[0]][s[1]] == "X":
            goal.append(s)
            continue
        for m in "DLRUW":
            n = step(s, m)
            if n:
                if n[0] not in rev:
                    rev[n[0]] = []
                    dq.append(n[0])
                rev[n[0]].append((s, n[1]))
    dist = {g: 0 for g in goal}
    h = [(0, g) for g in goal]
    while h:
        d, s = heapq.heappop(h)
        if d > dist[s]:
            continue
        for p, w in rev[s]:
            if d + w < dist.get(p, 10**9):
                dist[p] = d + w
                heapq.heappush(h, (d + w, p))
    s = s0
    o = ""
    while R_[s[0]][s[1]] != "X":
        for m in "DLRUW":
            n = step(s, m)
            if n and n[0] in dist and (dist[n[0]] + n[1] == dist[s]):
                o += m
                s = n[0]
                break
    a = f"{dist[s0]}|{o}"
    j = obs(13, 1)[0]["json"]
    J = j["jobs"]
    opt = []
    for c, cr in enumerate(j["crews"]):
        l = []
        for x in range(14):
            for y in range(14):
                if x == y or j["fees"][c][x] is None or j["fees"][c][y] is None:
                    continue
                A, B = (J[x], J[y])
                it = j["initial_travel"][c][x]
                s1 = max(A["earliest"], cr["ready"] + it)
                f1 = s1 + A["duration"]
                s2 = max(B["earliest"], f1 + j["transfer_time"][x][y])
                f2 = s2 + B["duration"]
                if f1 > A["latest_finish"] or f2 > B["latest_finish"]:
                    continue
                rg = 0
                if A["equipment"]:
                    rg |= sum((1 << t for t in range(s1, f1)))
                if B["equipment"]:
                    rg |= sum((1 << t for t in range(s2, f2)))
                l.append(
                    (
                        x,
                        y,
                        1 << x | 1 << y,
                        rg,
                        j["fees"][c][x]
                        + j["fees"][c][y]
                        + j["transfer_fee"][x][y]
                        + it * j["travel_charge"],
                    )
                )
        opt.append(l)
    st = {(0, 0): (0, ())}
    for l in opt:
        n = {}
        for (m, r), (co, p) in st.items():
            for x, y, jm, rg, f in l:
                if m & jm or r & rg:
                    continue
                v = (co + f, p + ((x, y),))
                k = (m | jm, r | rg)
                if k not in n or v < n[k]:
                    n[k] = v
        st = n
    v = min(st.values())
    b = "|".join((f"C{i:02d}:J{x:02d}>J{y:02d}" for i, (x, y) in enumerate(v[1]))) + f"|{v[0]}"
    finish(13, [a, b])


def stage14():
    from collections import Counter, defaultdict
    from itertools import combinations, permutations, product
    from math import isqrt

    j = obs(14, 0)[0]["json"]
    q = defaultdict(list)
    for a, b, h in j["replicates"]:
        q[tuple(sorted((a, b)))].append(h)
    H = {}
    for k, v in q.items():
        ((h, n),) = Counter(v).most_common(1)
        assert n == 5 and len(v) == 7, (k, v)
        H[k] = h
    cl = {l: frozenset([l]) for l in j["leaves"]}
    o = []
    for h in sorted(set(H.values())):
        ps = [k for k, x in H.items() if x == h]
        u = set().union(*(cl[a] | cl[b] for a, b in ps))
        parts = {cl[x] for x in u}
        assert len(parts) == 2 and len(ps) == len(min(parts, key=len)) * len(max(parts, key=len)), h
        u = frozenset(u)
        for x in u:
            cl[x] = u
        o.append(f"{h}:" + ",".join(sorted(u)))
    a = ";".join(o)
    ct_, sv = [f["json"] for f in obs(14, 1)]
    tr = {}
    bad = []
    for f in "ABC":
        T = [t for t in ct_["ties"] if t["frame"] == f]
        best = []
        for p in permutations(range(2)):
            for s in product((1, -1), repeat=2):
                for k in ct_["scales"]:
                    g = lambda l: (k * s[0] * l[p[0]], k * s[1] * l[p[1]])
                    c = Counter(
                        (
                            (t["global"][0] - g(t["local"])[0], t["global"][1] - g(t["local"])[1])
                            for t in T
                        )
                    ).most_common(1)[0]
                    best.append((c[1], p, s, k, c[0]))
        best.sort(reverse=True)
        b = [x for x in best if x[0] == ct_["valid_per_frame"]]
        assert len(b) == 1
        _, p, s, k, d = b[0]
        tr[f] = (p, s, k, d)
        ap = lambda l, p=p, s=s, k=k, d=d: (k * s[0] * l[p[0]] + d[0], k * s[1] * l[p[1]] + d[1])
        tr[f] = ap
        bad += [t["id"] for t in T if ap(t["local"]) != tuple(t["global"])]
    St = [(s["id"], *tr[s["frame"]](s["local"]), s["square_range"]) for s in sv["stations"]]
    cand = set()
    for (_, x1, y1, r1), (_, x2, y2, r2) in combinations(St, 2):
        dx, dy = (x2 - x1, y2 - y1)
        d = dx * dx + dy * dy
        if not d:
            continue
        A = r1 - r2 + d
        q_ = 4 * r1 * d - A * A
        if q_ < 0:
            continue
        s = isqrt(q_)
        if s * s != q_:
            continue
        for z in (s, -s):
            X = A * dx - z * dy
            Y = A * dy + z * dx
            if X % (2 * d) == 0 and Y % (2 * d) == 0:
                cand.add((x1 + X // (2 * d), y1 + Y // (2 * d)))
    R2 = sorted(
        (
            (sum(((x - X) ** 2 + (y - Y) ** 2 == r for _, X, Y, r in St)), x, y)
            for x, y in cand
            if max(abs(x), abs(y)) <= 2048
        ),
        reverse=True,
    )
    x, y = next(((x, y) for n, x, y in R2 if n == 19))
    b = (
        f"{x},{y}|"
        + ",".join(sorted(bad))
        + "|"
        + ",".join(sorted((i for i, X, Y, r in St if (x - X) ** 2 + (y - Y) ** 2 != r)))
    )
    finish(14, [a, b])


def stage15():
    from collections import Counter

    ok = lambda s, j: hashlib.sha256(s.encode()).hexdigest() == j["answer_sha256"]
    j = obs(15, 0)[0]["json"]
    inv = {c: b for _, b, c in j["probes"]}
    a = ",".join((str(inv[t]) for t in j["target"]))
    j = obs(15, 1)[0]["json"]
    U = {tuple(u) for u in j["unlabelled"]}
    b = None
    for sw in (0, 1):
        for sx in (*range(2, 7), *range(-6, -1)):
            for sy in (*range(2, 7), *range(-6, -1)):
                P = [(l, sx * (y if sw else x), sy * (x if sw else y)) for l, x, y in j["base"]]
                ((d, n),) = Counter(((u - x, v - y) for u, v in U for _, x, y in P)).most_common(1)
                if n > 8:
                    s = ",".join(sorted((l for l, x, y in P if (x + d[0], y + d[1]) in U)))
                    b = s if ok(s, j) else b
    finish(15, [a, b])


def stage16():
    from ortools.graph.python import min_cost_flow as mf

    j = obs(16, 0)[0]["json"]
    s = mf.SimpleMinCostFlow()
    A = [s.add_arc_with_capacity_and_unit_cost(e[1], e[2], e[3], e[4]) for e in j["edges"]]
    s.set_node_supply(0, j["demand"])
    s.set_node_supply(j["nodes"] - 1, -j["demand"])
    assert s.solve() == s.OPTIMAL
    a = f"{s.optimal_cost()}|" + ",".join(
        sorted((f"{e[0]}:{s.flow(k)}" for e, k in zip(j["edges"], A) if s.flow(k)))
    )
    j = obs(16, 1)[0]["json"]
    D, P, I = (j["distance"], j["placement"], j["interaction"])
    n = len(D)
    low = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        low[i] = low[i + 1] + min((x for x in P[i] if x is not None))
    best = (10**9, ())

    def go(at, cost):
        nonlocal best
        i = len(at)
        if cost + low[i] > best[0]:
            return
        if i == n:
            best = min(best, (cost, tuple(at)))
            return
        for site in range(n):
            if site not in at and P[i][site] is not None:
                go(
                    at + [site],
                    cost + P[i][site] + sum((I[i][k] * D[site][at[k]] for k in range(i))),
                )

    go([], 0)
    b = ",".join(map(str, best[1])) + f"|{best[0]}"
    finish(16, [a, b])


def stage17():
    j = obs(17, 0)[0]["json"]
    W, H = (j["width"], j["height"])
    B = {(x, y) for x in range(W) for y in range(H)} - {tuple(h) for h in j["holes"]}
    opt = {}
    for k, cs in j["pieces"].items():
        o = set()
        a = tuple(j["anchors"][k])
        for f in (1, -1):
            for r in range(4):
                q = [(x * f, y) for x, y in cs]
                for _ in range(r):
                    q = [(-y, x) for x, y in q]
                for x, y in q:
                    t = frozenset(((u - x + a[0], v - y + a[1]) for u, v in q))
                    if t <= B:
                        o.add(t)
        opt[k] = o
    sol = []

    def go(d, occ):
        if len(d) == len(opt):
            if occ == B:
                sol.append(d)
            return
        fr = B - occ
        best = None
        for k in opt:
            if k not in d:
                l = [t for t in opt[k] if not t & occ]
                if best is None or len(l) < len(best[1]):
                    best = (k, l)
        for t in best[1]:
            go({**d, best[0]: t}, occ | t)

    go({}, frozenset())
    As = []
    for d in sol:
        for key in (lambda c: (c[1], c[0]), lambda c: c):
            As.append(
                "|".join(
                    (
                        k + ":" + ",".join((f"{x}.{y}" for x, y in sorted(d[k], key=key)))
                        for k in sorted(d)
                    )
                )
            )
    j = obs(17, 1)[0]["json"]
    T = j["terminals"]
    n = len(T)
    Bs = []
    for lab in (lambda i: T[i], lambda i: i):
        t = {}
        for i in range(n):
            t[i, i + 1] = {s: (j["leaf_costs"][s][T[i]], f"{s}({lab(i)})") for s in j["symbols"]}
        for L in range(2, n + 1):
            for i in range(n - L + 1):
                c = {}
                for m in range(i + 1, i + L):
                    P, Q = (t[i, m], t[m, i + L])
                    for p, l, r, w in j["rules"]:
                        if l in P and r in Q:
                            v = (w + P[l][0] + Q[r][0], f"{p}({P[l][1]},{Q[r][1]})")
                            if p not in c or v < c[p]:
                                c[p] = v
                t[i, i + L] = c
        v = t[0, n][j["root"]]
        Bs.append(f"{v[0]}|{v[1]}")
    any((finish(17, [a, b]) for a in As for b in Bs))


def stage18():
    import numpy as np
    from collections import Counter
    from itertools import combinations, permutations, product

    fs = {f["name"]: f["json"] for f in obs(18, 0)}
    rg = fs["beacon-ranges.json"]
    rc = fs["relative-control.json"]
    T = {rc["global_frame"]: lambda l: tuple(l)}
    pairs = Counter(((t["a"], t["b"]) for t in rc["ties"]))

    def lin(l, p, s, k):
        return tuple((k * s[i] * l[p[i]] for i in range(3)))

    while len(T) < 5:
        for a, b in pairs:
            if (a in T) == (b in T):
                continue
            kn, un = (a, b) if a in T else (b, a)
            ka, ua = ("a_local", "b_local") if kn == a else ("b_local", "a_local")
            P = [(T[kn](t[ka]), t[ua]) for t in rc["ties"] if (t["a"], t["b"]) == (a, b)]
            best = []
            for p in permutations(range(3)):
                for s in product((1, -1), repeat=3):
                    for k in rc["scales"]:
                        d, n = Counter(
                            (tuple((x - y for x, y in zip(g, lin(l, p, s, k)))) for g, l in P)
                        ).most_common(1)[0]
                        best.append((n, p, s, k, d))
            best.sort(reverse=True)
            _, p, s, k, d = best[0]
            T[un] = lambda l, p=p, s=s, k=k, d=d: tuple((x + y for x, y in zip(lin(l, p, s, k), d)))
    bad = sorted(
        (t["id"] for t in rc["ties"] if T[t["a"]](t["a_local"]) != T[t["b"]](t["b_local"]))
    )
    S = [(s["id"], T[s["frame"]](s["local"]), s["squared_range"]) for s in rg["stations"]]
    P = np.array([s[1] for s in S], float)
    q = np.array([s[2] for s in S], float)
    c = np.array(list(combinations(range(len(S)), 4)))
    A = 2 * (P[c[:, 1:]] - P[c[:, :1]])
    n2 = (P**2).sum(1)
    b = (n2 - q)[c[:, 1:]] - (n2 - q)[c[:, :1]]
    g = np.abs(np.linalg.det(A)) > 1
    X = np.rint(np.linalg.solve(A[g], b[g][..., None])[..., 0])
    C = Counter(map(tuple, X.astype(int)))
    r = [
        (sum((sum(((x - y) ** 2 for x, y in zip(v, s[1]))) == s[2] for s in S)), tuple(map(int, v)))
        for v, _ in C.most_common(6)
    ]
    v = next((v for n, v in r if n == rg["genuine_ranges"] and max(map(abs, v)) <= 1500))
    a = (
        ",".join(map(str, v))
        + "|"
        + ",".join(bad)
        + "|"
        + ",".join(
            sorted((s[0] for s in S if sum(((x - y) ** 2 for x, y in zip(v, s[1]))) != s[2]))
        )
    )
    j = obs(18, 1)[0]["json"]
    x, y = (j["first"], j["second"])
    n, m = (len(x), len(y))
    F = [[None] * (m + 1) for _ in range(n + 1)]
    F[n][m] = 0
    opt = lambda i, k: [
        (o, w, u, z)
        for o, w, u, z in (
            ("D", j["deletion"][x[i]] if i < n else 0, i + 1, k),
            ("I", j["insertion"][y[k]] if k < m else 0, i, k + 1),
            ("M", j["substitution"][x[i]][y[k]] if i < n and k < m else 0, i + 1, k + 1),
        )
        if u <= n and z <= m
    ]
    for i in range(n, -1, -1):
        for k in range(m, -1, -1):
            if (i, k) != (n, m):
                F[i][k] = min((w + F[u][z] for o, w, u, z in opt(i, k)))
    i = k = 0
    o = ""
    while (i, k) != (n, m):
        h, _, i2, k2 = next((t for t in opt(i, k) if t[1] + F[t[2]][t[3]] == F[i][k]))
        o += h
        i, k = (i2, k2)
    b = f"{F[0][0]}|{o}"
    finish(18, [a, b])
    return STAGES[19].decode().strip()


def fast_token():
    # The row 36 key depends only on the C35 answer, a 7-bit list: 128 keys.
    for v in range(128):
        pt = page_dec(36, [v >> i & 1 for i in range(7)])
        if pt:
            print("row 36 open after", v + 1, "of 128 keys", flush=True)
            return pt


def main():
    if FAST:
        token = fast_token()
    else:
        for solver in (
            c01,
            c02,
            c03,
            c04,
            c05,
            c06,
            c07,
            c08,
            c09,
            c10,
            c11,
            c12,
            c13,
            c14,
            c15,
            c16,
            c17,
            c18,
            c19,
            c20,
            c21,
            c22,
            c23,
            c24,
            c25,
            c26,
            c27,
            c28,
            c29,
            c30,
            c31,
            c32,
            c33,
            c34,
        ):
            solver()
        token = c35()
    open_archive(token)
    dispatch()
    for solver in (
        stage01,
        stage02,
        stage03,
        stage04,
        stage05,
        stage06,
        stage07,
        stage08,
        stage09,
        stage10,
        stage11,
        stage12,
        stage13,
        stage14,
        stage15,
        stage16,
        stage17,
    ):
        solver()
    print("FLAG:", stage18())


if __name__ == "__main__":
    main()
