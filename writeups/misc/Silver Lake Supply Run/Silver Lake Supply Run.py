import base64
import heapq
import hmac
import json
import random
import struct
import sys
import zlib
from collections import Counter, defaultdict
from fractions import Fraction as F
from functools import lru_cache
from hashlib import blake2s, sha256, shake_256
from itertools import combinations, permutations, product

import numpy as np
from ortools.sat.python import cp_model


def d01_two_couriers(d):
    g = d["grid"]
    n = len(g)
    m = len(g[0])
    M = 10**9 + 7
    cur = {(0, 0): (g[0][0], 1)}
    for s in range(1, n + m - 1):
        nx = {}
        for (a, b), (v, c) in cur.items():
            for da in (0, 1):
                for db in (0, 1):
                    x, y = (a + da, b + db)
                    if x >= n or y >= n or (not 0 <= s - x < m) or (not 0 <= s - y < m):
                        continue
                    if g[x][s - x] is None or g[y][s - y] is None:
                        continue
                    if x == y and s != n + m - 2:
                        continue
                    w = v + g[x][s - x] + (g[y][s - y] if x != y else 0)
                    o = nx.get((x, y), (-1, 0))
                    if w > o[0]:
                        nx[x, y] = (w, c)
                    elif w == o[0]:
                        nx[x, y] = (w, (o[1] + c) % M)
        cur = nx
    return list(cur[n - 1, m - 1])


def d02_rooted_stores(d):
    p, c, v, B = (d["parent"], d["cost"], d["value"], d["budget"])
    n = len(p)
    ch = [[] for _ in p]
    for i, x in enumerate(p):
        if x is not None:
            ch[x].append(i)
    order = []

    def dfs(u):
        order.append(u)
        for w in ch[u]:
            dfs(w)

    dfs(0)
    assert len(order) == n
    size = [1] * n
    for u in reversed(order):
        if p[u] is not None:
            size[p[u]] += size[u]
    N = -(10**9)
    f = [[N] * (B + 1) for _ in range(n + 1)]
    f[n] = [N] * (B + 1)
    f[n][0] = 0
    f = [None] * n + [[0] + [N] * B]
    for i in range(n - 1, -1, -1):
        u = order[i]
        a = f[i + size[u]]
        b = f[i + 1]
        f[i] = [max(a[j] if u else N, b[j - c[u]] + v[u] if j >= c[u] else N) for j in range(B + 1)]
    m = max(f[0])
    return [m, f[0].index(m)]


def d03_fuel_voucher(d):
    T = d["tank"]
    S = {int(k): v for k, v in d["stations"].items()}
    A = {}
    for a, b, t, f in d["edges"]:
        A.setdefault(a, []).append((b, t, f))
    q = [(0, -T, 0, 0)]
    seen = set()
    while q:
        t, nf, u, v = heapq.heappop(q)
        f = -nf
        if (u, f, v) in seen:
            continue
        seen.add((u, f, v))
        if u == 12:
            return [t, f]
        for b, w, c in A.get(u, []):
            if f >= c:
                heapq.heappush(q, (t + w, -(f - c), b, v))
        if u in S:
            if f < T:
                heapq.heappush(q, (t + S[u], -(f + 1), u, v))
                if not v:
                    heapq.heappush(q, (t + 1, -T, u, 1))


def d04_departures(d):
    A = {}
    for u, v, w, p, q in d["edges"]:
        A.setdefault(u, []).append((v, w, p, q))
    h = [(31, 0, 0)]
    D = {}
    while h:
        t, u, k = heapq.heappop(h)
        if (u, k) in D:
            continue
        D[u, k] = t
        for v, w, p, q in A.get(u, []):
            heapq.heappush(h, (t + (p - t) % q + w, v, k))
            if not k:
                heapq.heappush(h, (t + w, v, 1))
    a, b = (D.get((14, 0), 9**9), D.get((14, 1), 9**9))
    return [min(a, b), 0 if a <= b else 1]


def d05_alternating_checkpoints(d):
    q = d["required"]
    ix = {x: 1 << i for i, x in enumerate(q)}
    F = (1 << len(q)) - 1
    A = {}
    for u, v, w, c in d["edges"]:
        A.setdefault((u, c), []).append((v, w))
    h = [(0, 0, ix.get(0, 0), c) for c in (0, 1)]
    S = set()
    while h:
        t, u, m, c = heapq.heappop(h)
        if u == 17 and m == F:
            return t
        if (u, m, c) in S:
            continue
        S.add((u, m, c))
        for v, w in A.get((u, c), []):
            heapq.heappush(h, (t + w, v, m | ix.get(v, 0), 1 - c))


def d06_packing_list_corrections(d):
    A, B = (d["A"], d["B"])
    n, m = (len(A), len(B))
    M = 10**9 + 7
    D = [[(0, 1) if i == j == 0 else None for j in range(m + 1)] for i in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == j == 0:
                continue
            o = []

            def a(x, y, c):
                if x >= 0 and y >= 0:
                    o.append((D[x][y][0] + c, D[x][y][1]))

            a(i - 1, j, 3)
            a(i, j - 1, 3)
            a(i - 2, j, 5)
            a(i, j - 2, 5)
            if i and j:
                a(i - 1, j - 1, 0 if A[i - 1] == B[j - 1] else 4)
            if (
                i > 1
                and j > 1
                and (A[i - 1] != A[i - 2])
                and (A[i - 1] == B[j - 2])
                and (A[i - 2] == B[j - 1])
            ):
                a(i - 2, j - 2, 2)
            b = min((x for x, _ in o))
            D[i][j] = (b, sum((c for x, c in o if x == b)) % M)
    return list(D[n][m])


def d07_weekly_supply_inventory(d):
    C = d["capacity"]
    de, p, s, h, l = (d[k] for k in ("demand", "unit_price", "setup", "holding", "limit"))
    n = len(de)

    @lru_cache(None)
    def f(i, st):
        if i == n:
            return (0, ()) if st == 0 else (10**9, ())
        b = (10**9, ())
        for q in range(l[i] + 1):
            if st + q > C:
                break
            e = st + q - de[i]
            if e < 0:
                continue
            c, v = f(i + 1, e)
            b = min(b, (c + q * p[i] + (s[i] if q else 0) + h[i] * e, (q,) + v))
        return b

    c, v = f(0, 0)
    return [c, list(v)]


def d08_marked_bridge_repair(d):
    E = d["edges"]
    b = None
    for S in combinations(range(len(E)), 8):
        if sum((E[i][3] for i in S)) != d["red_required"]:
            continue
        c = sum((E[i][2] for i in S))
        if b and (c, S) >= b:
            continue
        p = list(range(9))

        def f(x):
            while p[x] != x:
                x = p[x]
            return x

        for i in S:
            x, y = (f(E[i][0]), f(E[i][1]))
            if x == y:
                break
            p[x] = y
        else:
            b = (c, S)
    return [b[0], list(b[1])]


def d09_crew_assignment(d):
    S, g, t, Q = (d["scores"], d["crew_group"], d["job_type"], d["quota"])
    n = len(S)
    m = len(t)

    @lru_cache(None)
    def f(i, mk, k):
        if k > Q:
            return None
        if i == n:
            return (0, ()) if k == Q else None
        b = None
        for j in range(m):
            if mk >> j & 1 or S[i][j] is None:
                continue
            r = f(i + 1, mk | 1 << j, k + (g[i] == t[j]))
            if r:
                x = (-S[i][j] + r[0], (j,) + r[1])
                if b is None or x < b:
                    b = x
        return b

    r = f(0, 0, 0)
    return [-r[0], list(r[1])]


def d10_crate_order(d):
    pc, pn = (d["position_cost"], d["penalty"])
    s = tuple(d["initial"])
    g = tuple(sorted(s))
    n = len(s)
    D = {}
    h = [(0, g)]
    sw = lambda a, i: a[:i] + (a[i + 1], a[i]) + a[i + 2 :]
    while h:
        t, a = heapq.heappop(h)
        if a in D:
            continue
        D[a] = t
        for i in range(n - 1):
            b = sw(a, i)
            heapq.heappush(h, (t + pc[i] + pn[b[i]][b[i + 1]], b))
    a = s
    o = []
    while a != g:
        for i in range(n - 1):
            if D[a] == pc[i] + pn[a[i]][a[i + 1]] + D[sw(a, i)]:
                o.append(i)
                a = sw(a, i)
                break
    return [D[s], o]


def d11_quarantine_camps(d):
    cur = {0: (0, 1)}
    for r in d["grid"]:
        m = len(r)
        nx = {}
        opts = [
            (k, sum((r[i] for i in range(m) if k >> i & 1)))
            for k in range(1 << m)
            if not k & k >> 1 and all((r[i] is not None for i in range(m) if k >> i & 1))
        ]
        for k, v in opts:
            w, c = (-1, 0)
            for a, (x, y) in cur.items():
                if a & k:
                    continue
                if x + v > w:
                    w, c = (x + v, y)
                elif x + v == w:
                    c += y
            nx[k] = (w, c)
        cur = nx
    w = max((x for x, _ in cur.values()))
    return [w, sum((c for x, c in cur.values() if x == w)) % (10**9 + 7)]


def d12_secure_perimeter(d):
    a, b = (set(d["side_a"]), set(d["side_b"]))
    best = None
    for S in combinations(range(16), 8):
        s = set(S)
        if not a <= s or b & s:
            continue
        c = sum((w for u, v, w in d["edges"] if (u in s) != (v in s)))
        if best is None or (c, S) < best:
            best = (c, S)
    return [best[0], list(best[1])]


def d13_inventory_ledger(d):
    M = 10**9 + 7
    x = d["initial"]
    o = []
    for q in d["operations"]:
        l, r = (q[1], q[2])
        if q[0] == "affine":
            for i in range(l, r):
                x[i] = (q[3] * x[i] + q[4]) % M
        else:
            o.append([sum(x[l:r]) % M, sum((v * v for v in x[l:r])) % M])
    return o


def d14_repair_crews(d):
    t = 0
    for c, cd in enumerate(d["cooldown"]):
        J = sorted((j for j in d["jobs"] if j[3] == c))
        b = []
        for i, (s, e, v, _) in enumerate(J):
            b.append(v + max([b[k] for k in range(i) if J[k][1] + cd <= s], default=0))
        t += max(b, default=0)
    return t


def d15_sparse_route_alignment(d):
    A, B, M = (d["A"], d["B"], d["matrix"])
    n, m = (len(A), len(B))

    @lru_cache(None)
    def g(i, j, k):
        if k == 0:
            return (0, ())
        if i >= n or j >= m:
            return (10**9, ())
        x = min(g(i + 1, j, k), g(i, j + 1, k))
        r = g(i + 2, j + 2, k - 1)
        return min(x, (r[0] - M[A[i]][B[j]], ((i, j),) + r[1]))

    c, v = g(0, 0, 9)
    return [-c, [list(x) for x in v]]


def d16_dormant_emergency_register(d):
    p, A, b, x, n = (d["p"], d["A"], d["b"], d["initial"], d["steps"])
    k = len(b)
    T = [r + [c] for r, c in zip(A, b)] + [[0] * k + [1]]
    mul = lambda X, Y: [
        [sum((X[i][t] * Y[t][j] for t in range(len(Y)))) % p for j in range(len(Y[0]))]
        for i in range(len(X))
    ]
    v = [[c] for c in x] + [[1]]
    while n:
        if n & 1:
            v = mul(T, v)
        T = mul(T, T)
        n >>= 1
    return [r[0] for r in v[:-1]]


def d17_alternating_departures(d):
    c = d["classes"]
    n = len(c)
    P = [0] * n
    for u, v in d["precedence"]:
        P[v] |= 1 << u

    @lru_cache(None)
    def f(m, l):
        if m == (1 << n) - 1:
            return 1
        return sum(
            (
                f(m | 1 << j, c[j])
                for j in range(n)
                if not m >> j & 1 and P[j] & m == P[j] and (c[j] != l)
            )
        )

    return f(0, -1) % (10**9 + 7)


def d18_convoy_grouping(d):
    w, t, G = (d["weights"], d["types"], d["groups"])
    n = len(w)
    C = lambda i, j: sum(w[i:j]) + 4 * len(set(t[i:j])) + max(w[i:j])

    @lru_cache(None)
    def f(i, g):
        if g == 1:
            return C(i, n)
        return min((max(C(i, j), f(j, g - 1)) for j in range(i + 1, n - g + 2)))

    b = f(0, G)
    o = []
    i = 0
    for g in range(G, 1, -1):
        i = next((j for j in range(i + 1, n - g + 2) if max(C(i, j), f(j, g - 1)) <= b))
        o.append(i)
    return [b, o + [n]]


def d19_fifteen_day_watch(d):
    I = d["intervals"]
    b = None
    m = [sum((1 << x for x in range(s, e))) for s, e, _ in I]
    for S in combinations(range(len(I)), 5):
        k = 0
        for i in S:
            k |= m[i]
        if k == (1 << 15) - 1:
            c = (sum((I[i][2] for i in S)), S)
            if b is None or c < b:
                b = c
    return [b[0], list(b[1])]


def d20_tree_message_registers(d):
    p, v = (d["parent"], d["values"])
    o = []

    def anc(u):
        r = []
        while u != -1:
            r.append(u)
            u = p[u]
        return r

    for q, a, b in d["operations"]:
        if q == "set":
            v[a] = b
        else:
            x, y = (anc(a), anc(b))
            while len(x) > 1 and len(y) > 1 and (x[-2] == y[-2]):
                x.pop()
                y.pop()
            z = [v[i] for i in x + y[:-1]]
            o.append([sum(z), max(z)])
    return o


def d21_shelter_approach(d):
    g, T = (d["grid"], d["turns"])
    n, m = (len(g), len(g[0]))
    D = {}

    def get(st):
        return D.get(st, (-(10**9), 0))

    for i in range(n):
        for j in range(m):
            if g[i][j] is None:
                continue
            for k in range(T + 1):
                for q in (0, 1):
                    a, b = (i, j - 1) if q == 0 else (i - 1, j)
                    if (a, b) == (0, 0):
                        c = [(g[0][0], 1)] if k == 0 else []
                    else:
                        c = [get((a, b, k, q)), get((a, b, k - 1, 1 - q))]
                    c = [x for x in c if x[1]]
                    if c:
                        w = max((x for x, _ in c))
                        D[i, j, k, q] = (w + g[i][j], sum((y for x, y in c if x == w)))
    c = [get((n - 1, m - 1, T, q)) for q in (0, 1)]
    w = max((x for x, _ in c))
    return [w, sum((y for x, y in c if x == w)) % (10**9 + 7)]


def d22_resource_allocations(d):
    C = d["choices"]

    @lru_cache(None)
    def f(i, a, b):
        if i == len(C):
            return (0, ())
        o = []
        for k, (m, s, v) in enumerate(C[i]):
            if m <= a and s <= b:
                r = f(i + 1, a - m, b - s)
                o.append((r[0] - v, (k,) + r[1]))
        return min(o)

    r = f(0, d["material_budget"], d["staff_budget"])
    return [-r[0], list(r[1])]


def d23_supply_game(d):
    G = []
    MV = []
    for n in range(101):
        m = [G[n - k] for k in (1, 4, 7) if n >= k] + [G[a] ^ G[n - 1 - a] for a in range(1, n - 1)]
        g = 0
        while g in m:
            g += 1
        G.append(g)
        MV.append(m)
    o = []
    for h in d["games"]:
        x = 0
        for n in h:
            x ^= G[n]
        o.append([x, sum((MV[n].count(x ^ G[n]) for n in h)) if x else 0])
    return o


def d24_circular_delivery_manifest(d):
    W, K = (d["weights"], d["groups"])
    n = len(W)
    best = None
    for s in range(n):
        w = W[s:] + W[:s]
        C = lambda i, j: (sum(w[i:j]) - 30) ** 2 + 4 * (max(w[i:j]) - min(w[i:j]))

        @lru_cache(None)
        def f(i, k):
            if k == 1:
                return (C(i, n), (n,))
            return min(
                ((C(i, j) + f(j, k - 1)[0], (j,) + f(j, k - 1)[1]) for j in range(i + 1, n - k + 2))
            )

        c, v = f(0, K)
        if best is None or (c, s, v) < best:
            best = (c, s, v)
    return [best[0], best[1], list(best[2])]


def d25_marked_night_tour(d):
    n, K = (d["nodes"], d["marked"])
    A = {}
    for u, v, c, m in d["edges"]:
        A.setdefault(u, []).append((v, c, m))
    I = (10**9, ())

    @lru_cache(None)
    def f(u, S, k):
        if k > K:
            return I
        b = I
        for v, c, m in A[u]:
            if v == 0:
                if S == (1 << n) - 1 and k + m == K:
                    b = min(b, (c, (0,)))
            elif not S >> v & 1:
                r = f(v, S | 1 << v, k + m)
                if r[1]:
                    b = min(b, (c + r[0], (v,) + r[1]))
        return b

    r = f(0, 1, 0)
    return [r[0], [0] + list(r[1])]


def d26_ration_distribution(d):
    n = d["nodes"]
    E = []
    for u, v, c, w in d["arcs"]:
        E += [[u, v, c, w], [v, u, 0, -w]]
    f = t = 0
    while f < d["requested"]:
        D = [10**9] * n
        D[0] = 0
        pr = [None] * n
        for _ in range(n):
            for i, (u, v, c, w) in enumerate(E):
                if c and D[u] + w < D[v]:
                    D[v] = D[u] + w
                    pr[v] = i
        assert D[n - 1] < 10**9
        u = n - 1
        while u:
            i = pr[u]
            E[i][2] -= 1
            E[i ^ 1][2] += 1
            u = E[i][0]
        f += 1
        t += D[n - 1]
    return t


def d27_uncertain_radio_route(d):
    W, c = (d["transition_weights"], d["step_cost"])
    n = len(c)
    M = [[F(int(i == j)) - F(W[i][j], sum(W[i])) for j in range(n)] + [F(c[i])] for i in range(n)]
    for i in range(n):
        p = next((k for k in range(i, n) if M[k][i]))
        M[i], M[p] = (M[p], M[i])
        x = M[i][i]
        M[i] = [y / x for y in M[i]]
        for k in range(n):
            if k != i:
                z = M[k][i]
                M[k] = [a - z * b for a, b in zip(M[k], M[i])]
    return [[r[n].numerator, r[n].denominator] for r in M]


def d28_forbidden_dispatch_strings(d):
    M = 10**9 + 7
    B = d["forbidden"]
    ok = lambda s: not any((b in s for b in B))
    S = ["".join(x) for x in product(d["alphabet"], repeat=3)]
    S = [s for s in S if ok(s)]
    n = len(S)
    T = [[int(a[1:] == b[:2] and ok(a + b[2])) for b in S] for a in S]
    mul = lambda X, Y: [[sum((x * y for x, y in zip(r, c))) % M for c in zip(*Y)] for r in X]
    v = [[1] * n]
    e = d["length"] - 3
    while e:
        if e & 1:
            v = mul(v, T)
        T = mul(T, T)
        e >>= 1
    return sum(v[0]) % M


def d29_emergency_gate_network(d):
    A = {}
    B = d["fuel_budget"]
    P = d["portals"]
    for u, v, t, f in d["edges"]:
        A.setdefault(u, []).append((v, t, f))
    h = [(0, 0, 0, 0)]
    S = set()
    while h:
        t, f, k, u = heapq.heappop(h)
        if (f, k, u) in S:
            continue
        S.add((f, k, u))
        if u == d["nodes"] - 1:
            return [t, f, k]
        for v, w, c in A.get(u, []):
            if f + c <= B:
                heapq.heappush(h, (t + w, f + c, k, v))
        if not k and u in P:
            for v in P:
                if v != u:
                    heapq.heappush(h, (t + 3, f, 1, v))


def d30_guard_posts_on_the_drainage_tree(d):
    w = d["weights"]
    E = [(i + 1, p) for i, p in enumerate(d["parent"])]
    b = (1, 0)
    for S in combinations(range(len(w)), d["k"]):
        m = sum((1 << i for i in S))
        if any((m >> a & 1 and m >> c & 1 for a, c in E)):
            continue
        b = min(b, (-sum((w[i] for i in S)), m))
    return [-b[0], b[1]]


def d31_radio_dispatch_components(d):
    n = d["nodes"]
    R = [[i == j for j in range(n)] for i in range(n)]
    for u, v in d["edges"]:
        R[u][v] = True
    for k in range(n):
        for i in range(n):
            for j in range(n):
                if R[i][k] and R[k][j]:
                    R[i][j] = True
    C = []
    ix = {}
    for i in range(n):
        if i not in ix:
            c = [j for j in range(n) if R[i][j] and R[j][i]]
            for j in c:
                ix[j] = len(C)
            C.append(c)
    return [C, [list(x) for x in sorted({(ix[u], ix[v]) for u, v in d["edges"] if ix[u] != ix[v]})]]


def d32_inventory_checksum_windows(d):
    v, m, r = (d["values"], d["m"], d["remainder"])
    n = len(v)
    L = sorted(
        ((j - i, i, j) for i in range(n) for j in range(i + 1, n + 1) if sum(v[i:j]) % m == r)
    )
    return [len(L), *L[0]]


def d33_dispatch_deadlines(d):
    a, b, c = (d["duration"], d["deadline"], d["value"])
    n = len(a)
    o = sorted(range(n), key=lambda i: b[i])
    B = None
    for m in range(1 << n):
        t = 0
        for i in o:
            if m >> i & 1:
                t += a[i]
                if t > b[i]:
                    break
        else:
            x = (-sum((c[i] for i in range(n) if m >> i & 1)), t, m)
            if B is None or x < B:
                B = x
    return [-B[0], B[1], B[2]]


def d34_crate_dominos_on_a_damaged_floor(d):
    W = d["weights"]
    X = {tuple(x) for x in d["blocked"]}
    n, m = (len(W), len(W[0]))
    K = d["dominoes"]
    D = {(0, 0): (0, 1)}

    def add(N, k, v):
        o = N.get(k, (-1, 0))
        N[k] = v if v[0] > o[0] else (o[0], o[1] + v[1]) if v[0] == o[0] else o

    for i in range(n):
        for j in range(m):
            N = {}
            for (s, k), (w, c) in D.items():
                if s >> j & 1:
                    add(N, (s & ~(1 << j), k), (w, c))
                    continue
                add(N, (s, k), (w, c))
                if k == K or (i, j) in X:
                    continue
                if j + 1 < m and (not s >> j + 1 & 1) and ((i, j + 1) not in X):
                    add(N, (s | 1 << j + 1, k + 1), (w + W[i][j] + W[i][j + 1], c))
                if i + 1 < n and (i + 1, j) not in X:
                    add(N, (s | 1 << j, k + 1), (w + W[i][j] + W[i + 1][j], c))
            D = N
    r = D[0, K]
    return [r[0], r[1] % (10**9 + 7)]


def d35_balanced_cargo_partitions(d):
    w, K = (d["values"], d["k"])
    n = len(w)

    @lru_cache(None)
    def f(i, k):
        if k == 1:
            return (sum(w[i:]) ** 2, (n,))
        return min(
            (
                (sum(w[i:j]) ** 2 + f(j, k - 1)[0], (j,) + f(j, k - 1)[1])
                for j in range(i + 1, n - k + 2)
            )
        )

    c, v = f(0, K)
    return [c, list(v)]


def d36_three_relief_depots(d):
    q = d["demand"]
    n = len(q)
    D = [[0 if i == j else 10**9 for j in range(n)] for i in range(n)]
    for i, (p, l) in enumerate(zip(d["parent"], d["edge_lengths"])):
        D[i + 1][p] = D[p][i + 1] = l
    for k in range(n):
        for i in range(n):
            for j in range(n):
                D[i][j] = min(D[i][j], D[i][k] + D[k][j])
    c, S = min(
        (
            (sum((q[v] * min((D[v][s] for s in S)) for v in range(n))), S)
            for S in combinations(range(n), 3)
        )
    )
    return [c, list(S)]


def d37_alternating_slope_route(d):
    g = d["grid"]
    n, m = (len(g), len(g[0]))

    @lru_cache(None)
    def f(i, j, q, k):
        if (i, j) == (n - 1, m - 1):
            return (g[i][j], 1)
        o = []
        for z, (a, b) in enumerate(((i, j + 1), (i + 1, j))):
            kk = k + 1 if z == q else 1
            if a < n and b < m and (kk < 3):
                o.append(f(a, b, z, kk))
        o = [x for x in o if x[1]]
        if not o:
            return (0, 0)
        w = max((x for x, _ in o))
        return (w + g[i][j], sum((c for x, c in o if x == w)))

    return list(f(0, 0, -1, 0))


def d38_damaged_manifest_alignment(d):
    A, B, c = (d["source"], d["target"], d["costs"])
    n, m = (len(A), len(B))
    D = {(0, 0): 0}
    for i in range(n + 1):
        for j in range(m + 1):
            if (i, j) == (0, 0):
                continue
            o = []
            if i:
                o.append(D[i - 1, j] + c["delete"])
            if j:
                o.append(D[i, j - 1] + c["insert"])
            if i and j:
                o.append(D[i - 1, j - 1] + (0 if A[i - 1] == B[j - 1] else c["replace"]))
            if i > 1 and j > 1 and (A[i - 2 : i] == B[j - 2 : j][::-1]):
                o.append(D[i - 2, j - 2] + c["swap"])
            D[i, j] = min(o)
    return D[n, m]


def d39_bridge_opening_schedule(d):
    p = list(range(d["nodes"]))

    def f(x):
        while p[x] != x:
            x = p[x]
        return x

    o = [None] * len(d["queries"])
    for t, j in enumerate(d["schedule"], 1):
        a, b = d["edges"][j]
        p[f(a)] = f(b)
        for i, (x, y) in enumerate(d["queries"]):
            if o[i] is None and f(x) == f(y):
                o[i] = t
    return o


def d40_quota_constrained_courier_assignment(d):
    C, g, Q = (d["cost"], d["group"], d["quotas"])
    n = len(C)
    b = None
    for p in permutations(range(n)):
        c = sum((C[i][j] for i, j in enumerate(p)))
        if b and c >= b[0]:
            continue
        q = [0] * len(Q)
        for i, j in enumerate(p):
            if g[i] == g[j]:
                q[g[i]] += 1
        if q == Q:
            b = (c, list(p))
    return list(b)


def d41_multi_signature_route(d):
    A = {}
    for u, v, c, s in d["edges"]:
        A.setdefault(u, []).append((v, c, s))
    h = [(0, 0, d["start"])]
    S = set()
    o = []
    while h:
        t, m, u = heapq.heappop(h)
        if (m, u) in S:
            continue
        S.add((m, u))
        if u == d["finish"] and bin(m).count("1") >= d["required_distinct"]:
            o.append((t, m))
        for v, c, s in A.get(u, []):
            heapq.heappush(h, (t + c, m | 1 << s, v))
    return list(min(o))


def d42_ration_budget_frontier(d):
    v, c = (d["values"], d["costs"])
    K = Counter({(0, 0): 1})
    for a, b in zip(v, c):
        N = Counter(K)
        for (x, y), k in K.items():
            if y - b >= -d["budget"]:
                N[x + a, y - b] += k
        K = N
    m = max(K)
    return [m[0], -m[1], K[m]]


def d43_five_alternate_escape_paths(d):
    A = {}
    o = []
    for u, v, c in d["edges"]:
        A.setdefault(u, []).append((v, c))

    def f(p, c):
        if p[-1] == d["destination"]:
            o.append([c, p])
            return
        for v, w in A.get(p[-1], []):
            if v not in p:
                f(p + [v], c + w)

    f([d["source"]], 0)
    return sorted(o)[:5]


def r01_sable_grammar_and_mutual_preference(d):
    o = d["cases"][0]["observations"][0]["json"]
    VS = {"ak": "past", "um": "present", "es": "future"}
    lex = defaultdict(Counter)
    vl = defaultdict(Counter)
    q = []

    def parse(u):
        s = [w for w in u.split() if w.startswith("qu")]
        b = [w for w in u.split() if w.startswith("za")]
        v = [w for w in u.split() if w[:2] not in ("qu", "za")]
        assert len(s) == len(b) == len(v) == 1, u
        return (s[0][2:], b[0][2:], v[0][:-2], VS[v[0][-2:]])

    for e in o["examples"]:
        g = e["gloss"]
        s, b, v, t = parse(e["utterance"])
        assert t == g[5]
        if "?" in g:
            q.append((e["utterance"], g))
        lex[s][g[0], g[1]] += 1
        lex[b][g[3], g[4]] += 1
        vl[v][g[2]] += 1
    out = []
    for u in o["queries"]:
        s, b, v, t = parse(u)
        S = lex[s].most_common(1)[0][0] if s in lex else ("?", "?")
        B = lex[b].most_common(1)[0][0] if b in lex else ("?", "?")
        out.append("-".join([*S, vl[v].most_common(1)[0][0], *B, t]))
    g = "|".join(out)
    o = d["cases"][1]["observations"][0]["json"]
    L, R, C = (o["left_preferences"], o["right_preferences"], o["costs"])
    n = 9
    lr = [{x: i for i, x in enumerate(r)} for r in L]
    rr = [{x: i for i, x in enumerate(r)} for r in R]
    S = []
    for p in permutations(range(n)):
        inv = [0] * n
        for i, j in enumerate(p):
            inv[j] = i
        if all((not rr[j][i] < rr[j][inv[j]] for i in range(n) for j in L[i][: lr[i][p[i]]])):
            S.append((sum((C[i][p[i]] for i in range(n))), p))
    c, p = min(S)
    return [g, f"{c}|{','.join(map(str, p))}"]


def r02_polyform_foundry_and_single_pass_itinerary(d):
    sys.setrecursionlimit(10000)
    o = d["cases"][0]["observations"][0]["json"]
    W, H = (o["width"], o["height"])
    ho = {tuple(x) for x in o["holes"]}
    P = o["pieces"]
    P = (
        {x["id"]: x["cells"] for x in P}
        if isinstance(P, list) and "id" in P[0]
        else P if isinstance(P, dict) else {k: v for x in P for k, v in x.items()}
    )
    A = o["anchors"]
    A = A if isinstance(A, dict) else {k: v for x in A for k, v in x.items()}
    place = {}
    for k, c in P.items():
        s = set()
        for f in (0, 1):
            q = [(-x if f else x, y) for x, y in c]
            for _ in range(4):
                q = [(-y, x) for x, y in q]
                for a, b in q:
                    z = frozenset(((x - a + A[k][0], y - b + A[k][1]) for x, y in q))
                    if all((0 <= x < W and 0 <= y < H and ((x, y) not in ho) for x, y in z)):
                        s.add(z)
        place[k] = list(s)
    S = []

    def go(left, used, asg):
        if not left:
            S.append(dict(asg))
            return
        k = min(left, key=lambda k: sum((not z & used for z in place[k])))
        for z in place[k]:
            if not z & used:
                asg[k] = z
                go(left - {k}, used | z, asg)

    go(frozenset(place), frozenset(), {})
    g = "|".join(
        (
            f"{k}:" + ",".join((f"{x}.{y}" for x, y in sorted(S[0][k], key=lambda t: (t[1], t[0]))))
            for k in sorted(P)
        )
    )
    o = d["cases"][1]["observations"][0]["json"]
    C = o["costs"]
    n = 15
    pr = [0] * n
    for a, b in o["precedence"]:
        pr[b] |= 1 << a

    @lru_cache(None)
    def f(u, m):
        if u == 14:
            return (0, (14,)) if m == (1 << n) - 1 else (10**9, ())
        r = (10**9, ())
        for v in range(n):
            if not m >> v & 1 and C[u][v] is not None and (pr[v] & m == pr[v]):
                x = f(v, m | 1 << v)
                if x[1]:
                    r = min(r, (x[0] + C[u][v], (u,) + x[1]))
        return r

    c, p = f(0, 1)
    return [g, f"{c}|{','.join(map(str, p))}"]


def r03_sequence_alignment_and_coupled_placement(d):
    o = d["cases"][0]["observations"][0]["json"]
    A, B, S, X, Y = (o[k] for k in ("first", "second", "substitution", "deletion", "insertion"))
    n, m = (len(A), len(B))
    T = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                T[i][j] = (0, "")
                continue
            c = []
            if i < n:
                c.append((T[i + 1][j][0] + X[A[i]], "D" + T[i + 1][j][1]))
            if j < m:
                c.append((T[i][j + 1][0] + Y[B[j]], "I" + T[i][j + 1][1]))
            if i < n and j < m:
                c.append((T[i + 1][j + 1][0] + S[A[i]][B[j]], "M" + T[i + 1][j + 1][1]))
            T[i][j] = min(c)
    g = f"{T[0][0][0]}|{T[0][0][1]}"
    o = d["cases"][1]["observations"][0]["json"]
    n = 11
    P, D, I = (o["placement"], o["distance"], o["interaction"])
    best = [10**9, None]

    def go(i, used, c, a):
        if i == n:
            if c < best[0]:
                best[:] = [c, a]
            return
        lb = 0
        for k in range(i, n):
            m = 10**9
            for s in range(n):
                if used >> s & 1 or P[k][s] is None:
                    continue
                v = P[k][s] + sum((I[k][q] * D[s][a[q]] for q in range(i)))
                if v < m:
                    m = v
            lb += m
        if c + lb >= best[0]:
            return
        opts = sorted(
            (
                (P[i][s] + sum((I[i][q] * D[s][a[q]] for q in range(i))), s)
                for s in range(n)
                if not used >> s & 1 and P[i][s] is not None
            )
        )
        for v, s in opts:
            go(i + 1, used | 1 << s, c + v, a + (s,))

    go(0, 0, 0, ())
    return [g, ",".join(map(str, best[1])) + "|" + str(best[0])]


def r04_postfix_scriptorium_and_cipher_cages(d):
    o = d["cases"][0]["observations"][0]["json"]
    F = {
        "ADD": lambda a, b: (a + b) % 256,
        "SUB": lambda a, b: (a - b) % 256,
        "MUL": lambda a, b: a * b % 256,
        "XOR": lambda a, b: a ^ b,
        "ROL": lambda a, b: (a << b % 8 | a >> 8 - b % 8) & 255,
        "MIX": lambda a, b: (3 * a + 5 * b) % 256,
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
        return s[0]

    S = []
    for p in permutations(F):
        m = dict(zip(o["operators"], p))
        S.append(
            (
                sum((ev(c["expression"], m) != c["result"] for c in o["calibration"])),
                sorted(m.items()),
            )
        )
    S.sort()
    m = dict(S[0][1])
    b = bytes((ev(e, m) for e in o["program"]))
    assert zlib.crc32(b) == o["crc32"]
    g = b.decode() + "|" + ",".join((f"{k}:{v}" for k, v in S[0][1]))
    o = d["cases"][1]["observations"][0]["json"]
    M = cp_model.CpModel()
    x = [M.NewIntVar(1, 8, str(i)) for i in range(64)]
    for i in range(8):
        M.AddAllDifferent(x[8 * i : 8 * i + 8])
        M.AddAllDifferent(x[i::8])
    for c in o["cages"]:
        M.Add(sum((x[i] for i in c["cells"])) == c["sum"])
    for i, v in o["givens"]:
        M.Add(x[i] == v)
    s = cp_model.CpSolver()
    assert s.Solve(M) in (2, 4)
    v = [s.Value(a) for a in x]
    bs = []
    for a, b in zip(x, v):
        q = M.NewBoolVar("")
        M.Add(a != b).OnlyEnforceIf(q)
        bs.append(q)
    M.AddBoolOr(bs)
    assert s.Solve(M) == cp_model.INFEASIBLE
    h = "".join(map(str, v))
    return [g, h]


def r05_black_pendulum_and_red_dispatch(d):
    o = d["cases"][0]["observations"][0]["json"]
    I = o["impulses"]
    lo, hi = o["final_velocity_bounds"]
    X0, V0 = (
        m.ravel() for m in np.meshgrid(np.arange(-150, 151), np.arange(-50, 51), indexing="ij")
    )
    r = []
    for q in range(12, 49):
        x, v = (X0.copy(), V0.copy())
        for i in I:
            v += i - x // q
            x += v
        k = (x == o["final_position"]) & (v >= lo) & (v <= hi)
        r += [(int(a), int(b), q, int(c)) for a, b, c in zip(X0[k], V0[k], v[k])]
    A = []
    for a, b, q, w in r:
        x, v = (a, b)
        P = []
        for i in I:
            v += i - x // q
            x += v
            P.append(x)
        for k in range(-3, 4):
            for g in o["gain_options"]:
                R = [
                    (z["tick"], z["sensor"] - g * P[z["tick"] + k])
                    for z in o["readings"]
                    if 0 <= z["tick"] + k < len(P)
                ]
                bi, n = Counter((y for _, y in R)).most_common(1)[0]
                if abs(bi) <= 600:
                    A.append(
                        (len(R) - n, (a, b, q, w, k, g, bi), sorted((t for t, y in R if y != bi)))
                    )
    A.sort()
    z = A[0]
    assert z[0] == o["corrupt_count"] < A[1][0]
    g = ",".join(map(str, z[1])) + "|" + ",".join(map(str, z[2]))
    o = d["cases"][1]["observations"][0]["json"]
    J, C = (o["jobs"], o["crews"])
    n = len(J)
    opt = []
    for c in range(7):
        L = []
        for a in range(n):
            if o["fees"][c][a] is None:
                continue
            s = max(J[a]["earliest"], C[c]["ready"] + o["initial_travel"][c][a])
            e = s + J[a]["duration"]
            if e > J[a]["latest_finish"]:
                continue
            for b in range(n):
                if a == b or o["fees"][c][b] is None:
                    continue
                s2 = max(J[b]["earliest"], e + o["transfer_time"][a][b])
                e2 = s2 + J[b]["duration"]
                if e2 > J[b]["latest_finish"]:
                    continue
                m = 0
                if J[a]["equipment"]:
                    m |= sum((1 << t for t in range(s, e)))
                if J[b]["equipment"]:
                    m |= sum((1 << t for t in range(s2, e2)))
                L.append(
                    (
                        o["fees"][c][a]
                        + o["fees"][c][b]
                        + o["transfer_fee"][a][b]
                        + o["initial_travel"][c][a] * o["travel_charge"],
                        a,
                        b,
                        m,
                    )
                )
        opt.append(sorted(L))
    INF = 10**9

    @lru_cache(None)
    def h(c, J):
        if c == 7:
            return 0
        return min(
            (
                w + h(c + 1, J | 1 << a | 1 << b)
                for w, a, b, m in opt[c]
                if not J >> a & 1 and (not J >> b & 1)
            ),
            default=INF,
        )

    best = [INF, ()]

    def go(c, J, m, w, p):
        if w + h(c, J) > best[0]:
            return
        if c == 7:
            if (w, p) < tuple(best):
                best[:] = [w, p]
            return
        for x, a, b, r in opt[c]:
            if J >> a & 1 or J >> b & 1 or r & m:
                continue
            go(c + 1, J | 1 << a | 1 << b, m | r, w + x, p + ((a, b),))

    go(0, 0, 0, 0, ())
    f = "|".join((f"C{i:02}:J{a:02}>J{b:02}" for i, (a, b) in enumerate(best[1]))) + f"|{best[0]}"
    return [g, f]


def r06_twofold_inventory_and_factory_interlock(d):
    o = d["cases"][0]["observations"][0]["json"]
    it = o["items"]
    cc = o["class_counts"]

    def enc(i):
        return (i["mass"], i["flux"]) + tuple((int(i["class"] == k) for k in range(5)))

    K = lambda t: (t[0] << 45 | t[1]) << 20 | sum((t[2 + k] << 4 * k for k in range(5)))

    def sums(X):
        s = [0]
        for i in X:
            k = K(enc(i))
            s += [y + k for y in s]
        return s

    T = K((o["total_mass"], o["total_flux"], *cc))
    a, b = (it[:18], it[18:])
    D = {}
    for m, s in enumerate(sums(a)):
        D.setdefault(s, []).append(m)
    S = []
    for m, s in enumerate(sums(b)):
        for q in D.get(T - s, []):
            S.append(
                [a[i] for i in range(18) if q >> i & 1] + [b[i] for i in range(18) if m >> i & 1]
            )
    assert (
        sum((i["mass"] for i in S[0])) == o["total_mass"]
        and sum((i["flux"] for i in S[0])) == o["total_flux"]
    )
    g = ",".join(sorted((i["id"] for i in S[0])))
    o = d["cases"][1]["observations"][0]["json"]
    J = o["jobs"]
    n = len(J)

    @lru_cache(None)
    def f(c, j, m):
        r = None
        for i in range(n):
            if c[i] < len(J[i]):
                k, t = J[i][c[i]]
                e = max(j[i], m[k]) + t
                x = f(
                    c[:i] + (c[i] + 1,) + c[i + 1 :],
                    j[:i] + (e,) + j[i + 1 :],
                    m[:k] + (e,) + m[k + 1 :],
                )
                y = (x[0], (i,) + x[1])
                if r is None or y < r:
                    r = y
        return r or (max(j), ())

    c, p = f((0,) * n, (0,) * n, (0,) * o["machines"])
    return [g, f"{c}|{','.join(map(str, p))}"]


def r07_trajectory_forge_and_latent_channel(d):
    o = d["cases"][0]["observations"][0]["json"]
    F = o["frames"]
    X = o["anchored_position"]
    P = [(f["tick"], {tuple(p) for p in f["points"]}) for f in F]
    R = []
    V = range(-20, 21)
    Ac = range(-3, 4)
    for vx in V:
        for ax in Ac:
            q = [(X[0] + vx * t + ax * t * (t - 1) // 2, s) for t, s in P]
            if any((not any((p[0] == x for p in s)) for x, s in q)):
                continue
            for vy in V:
                for ay in Ac:
                    T = [
                        (
                            X[0] + vx * t + ax * t * (t - 1) // 2,
                            X[1] + vy * t + ay * t * (t - 1) // 2,
                        )
                        for t, _ in P
                    ]
                    if all((z in s for z, (_, s) in zip(T, P))):
                        R.append(((*X, vx, vy, ax, ay), T))
    p, T = R[0]
    g = ",".join(map(str, p)) + "|" + ";".join((f"{x},{y}" for x, y in T))
    o = d["cases"][1]["observations"][0]["json"]
    S = o["states"]
    S = S if isinstance(S, str) else "".join(S)
    C, E, O = (o["transition_cost"], o["emission_cost"], o["observations"])
    n = len(S)
    f = [(0, "") if j == o["terminal"] else (10**9, "") for j in range(n)]
    for y in reversed(O[1:]):
        f = [
            min(((C[i][j] + E[j][y] + f[j][0], S[j] + f[j][1]) for j in range(n))) for i in range(n)
        ]
    c, p = min(((C[o["start"]][j] + E[j][O[0]] + f[j][0], S[j] + f[j][1]) for j in range(n)))
    return [g, f"{c}|{p}"]


def r08_state_bus_and_balanced_severance(d):
    o = d["cases"][0]["observations"][0]["json"]
    T = {(s, y): (i, n) for s, i, y, n in o["probes"]}
    s = 0
    g = ""
    for y in o["target"]:
        i, s = T[s, y]
        g += str(i)
    assert sha256(g.encode()).hexdigest() == o["answer_sha256"]
    o = d["cases"][1]["observations"][0]["json"]
    n = o["vertices"]
    Q = [(sum((1 << v for v in q["vertices"])), q["left_count"]) for q in o["quotas"]]
    b = None
    E = [(1 << u | 1 << v, w) for u, v, w in o["edges"]]
    for S in combinations(range(1, n), 10):
        m = 1
        for i in S:
            m |= 1 << i
        if any(((m & q).bit_count() != k for q, k in Q)):
            continue
        c = sum((w for e, w in E if (m & e).bit_count() == 1))
        t = (c, (0,) + S)
        if b is None or t < b:
            b = t
    return [g, f"{b[0]}|{','.join(map(str, b[1]))}"]


def r09_matching_vault_and_interference_spectrum(d):
    O = d["cases"][0]["observations"]
    L = O[0]["json"]["records"]
    r = O[1]["json"]
    R = r["records"]
    C = r["calibration"]
    tr = []
    for j in range(5):
        c = []
        for i in range(5):
            for s in (1, -1):
                k, n = Counter((b[j] - s * a[i] for a, b in C)).most_common(1)[0]
                c.append((n, i, s, k))
        c.sort(reverse=True)
        tr.append(c[0][1:])
    M = []
    for l in L:
        p = [s * l["signature"][i] + k for i, s, k in tr]
        m = [x["id"] for x in R if sum((a == b for a, b in zip(p, x["signature"]))) >= 4]
        assert len(m) == 1, (l, m)
        M.append((l["id"], m[0]))
    assert len({b for _, b in M}) == len(L)
    g = ",".join((f"{a}:{b}" for a, b in sorted(M)))
    o = d["cases"][1]["observations"][0]["json"]
    W = o["costs"]
    n = len(W)
    A = [[] for _ in W]
    for u, v in o["edges"]:
        A[max(u, v)].append(min(u, v))
    lb = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        lb[i] = lb[i + 1] + min(W[i])
    b = [10**9, None]
    a = [0] * n

    def go(i, c):
        if c + lb[i] >= b[0]:
            return
        if i == n:
            b[:] = [c, a[:]]
            return
        for k in range(4):
            if all((a[u] != k for u in A[i])):
                a[i] = k
                go(i + 1, c + W[i][k])

    go(0, 0)
    return [g, f"{b[0]}|{''.join(map(str, b[1]))}"]


def r10_numbered_shares_and_frozen_recurrence(d):
    o = d["cases"][0]["observations"][0]["json"]
    p = o["p"]

    def solve(M, n):
        M = [r[:] for r in M]
        r = 0
        pv = []
        for c in range(n):
            k = next((i for i in range(r, len(M)) if M[i][c] % p), None)
            if k is None:
                continue
            M[r], M[k] = (M[k], M[r])
            iv = pow(M[r][c], -1, p)
            M[r] = [x * iv % p for x in M[r]]
            for i in range(len(M)):
                if i != r and M[i][c]:
                    z = M[i][c]
                    M[i] = [(a - z * b) % p for a, b in zip(M[i], M[r])]
            pv.append(c)
            r += 1
        if any((M[i][n] for i in range(r, len(M)))):
            return (None, r)
        s = [0] * n
        for i, c in enumerate(pv):
            s[c] = M[i][n]
        return (s, r)

    inv = {((x * x + 17 * x + 9) % p, (x**3 + 3 * x) % p): x for x in range(1, 101)}
    P = [(inv[a, b], y) for a, b, y in o["shares"]]
    E = 9
    K = 12
    s, _ = solve(
        [
            [pow(x, i, p) for i in range(K + E)]
            + [-y * pow(x, i, p) % p for i in range(E)]
            + [y * pow(x, E, p) % p]
            for x, y in P
        ],
        K + 2 * E,
    )
    Q = s[: K + E]
    D = s[K + E :] + [1]
    q = [0] * K
    for i in range(K - 1, -1, -1):
        q[i] = Q[i + E]
        for j in range(E + 1):
            Q[i + j] = (Q[i + j] - q[i] * D[j]) % p
    sum((sum((c * pow(x, i, p) for i, c in enumerate(q))) % p != y for x, y in P))
    g = ",".join(map(str, q))
    assert sha256(g.encode()).hexdigest() == o["answer_sha256"]
    o = d["cases"][1]["observations"][0]["json"]
    p = o["modulus"]
    n = o["order"]
    T = o["traces"]
    random.seed(1)

    def run(c, s, k):
        s = list(s)
        for _ in range(k):
            s.append(sum((a * b for a, b in zip(c, s[: -n - 1 : -1]))) % p)
        return s[-k:]

    while True:
        S = random.sample(T, n)
        c, r = solve([t[:n][::-1] + [t[n]] for t in S], n)
        if c is None or r < n:
            continue
        e = [sum((a != b for a, b in zip(run(c, t[:n], 7), t[n:]))) for t in T]
        if sum((x <= 1 for x in e)) > len(T) // 2:
            break
    h = (
        ",".join(map(str, c))
        + "|"
        + ",".join(map(str, run(c, o["terminal_seed"], o["forecast_count"])))
    )
    return [g, h]


def r11_state_echo_and_threefold_budget(d):
    O = d["cases"][0]["observations"]
    o = O[0]["json"]
    rec = O[1]["json"]
    S = o["states"]
    A = o["input_symbols"]
    A = "".join(A)
    T = o["traces"]
    out = defaultdict(set)
    for t in T:
        out[t["start"], t["inputs"][0]].add(t["outputs"][0])
    assert all((len(out[s, a]) == 1 for s in S for a in A))
    out = {k: v.pop() for k, v in out.items()}
    V = defaultdict(Counter)
    for t in T:
        if len(t["inputs"]) == 1:
            V[t["start"], t["inputs"][0]][t["end"]] += 100
            continue
        for x in S:
            if out[x, t["inputs"][1]] == t["outputs"][1]:
                V[t["start"], t["inputs"][0]][x] += 1
    nx = {k: v.most_common(1)[0][0] for k, v in V.items()}

    def cost(nx):
        bad = Counter()
        for t in T:
            s = t["start"]
            for i, (a, y) in enumerate(zip(t["inputs"], t["outputs"])):
                if out[s, a] != y:
                    bad[i] += 1
                s = nx[s, a]
            if s != t["end"]:
                bad["end"] += 1
        return bad

    imp = True
    while imp:
        imp = False
        w = lambda b: sum((v for k, v in b.items() if k != 1)) * 100 + b[1]
        for k in list(nx):
            for x in S:
                q = {**nx, k: x}
                if w(cost(q)) < w(cost(nx)):
                    nx = q
                    imp = True
    s = rec["initial"]
    I = ""
    dec = {(s, y): a for (s, a), y in out.items()}
    for y in rec["encoded"]:
        if (s, y) not in dec:
            break
        a = dec[s, y]
        I += a
        s = nx[s, a]
    assert zlib.crc32(I.encode()) == rec["crc32"]
    tb = "\n".join((f"{s},{a},{out[s, a]},{nx[s, a]}" for s in S for a in A))
    g = I + "|" + sha256(tb.encode()).hexdigest()
    o = d["cases"][1]["observations"][0]["json"]
    it = o["items"]
    n = len(it)
    suf = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suf[i] = suf[i + 1] + it[i]["value"]
    b = [0, None]

    def go(i, r, v, p):
        if v + suf[i] < b[0]:
            return
        if v > b[0] or (v == b[0] and (b[1] is None or p < b[1])):
            b[:] = [v, p]
        if i == n:
            return
        c = it[i]["costs"]
        if all((x >= y for x, y in zip(r, c))):
            go(i + 1, [x - y for x, y in zip(r, c)], v + it[i]["value"], p + [it[i]["id"]])
        go(i + 1, r, v, p)

    go(0, o["budgets"], 0, [])
    h = f"{b[0]}|{','.join(b[1])}"
    return [g, h]


def r12_hidden_dendrite_and_fragmented_seating(d):
    o = d["cases"][0]["observations"][0]["json"]
    D = defaultdict(Counter)
    for a, b, h in o["replicates"]:
        D[min(a, b), max(a, b)][h] += 1
    H = {}
    for k, c in D.items():
        ((h, n),) = c.most_common(1)
        assert n >= 5, (k, c)
        H[k] = h
    C = {l: frozenset([l]) for l in o["leaves"]}
    out = []
    for h in sorted(set(H.values())):
        E = [k for k, v in H.items() if v == h]
        U = {C[x] for e in E for x in e}
        assert len(U) == 2
        A, B = U
        assert len(A) * len(B) == len(E)
        N = A | B
        out.append(f"{h}:{','.join(sorted(N))}")
        for x in N:
            C[x] = N
    assert len(out) == len(o["leaves"]) - 1
    g = ";".join(out)
    o = d["cases"][1]["observations"][0]["json"]
    N = o["names"]
    R = []
    for p in permutations(range(10)):
        q = dict(zip(N, p))
        for c in o["constraints"]:
            x = q[c["b"]] - q[c["a"]]
            k = c["kind"]
            v = c["value"]
            if not (
                abs(x) == v
                if k == "distance"
                else x > 0 if k == "before" else abs(x) % 2 == v if k == "parity" else abs(x) >= v
            ):
                break
        else:
            R.append(sorted(N, key=q.get))
    return [g, ",".join(R[0])]


def r13_weighted_syntax_and_ivory_mosaic(d):
    o = d["cases"][0]["observations"][0]["json"]
    w = o["terminals"]
    n = len(w)
    lc = o["leaf_costs"]
    lc = lc if isinstance(lc, dict) else {k: v for x in lc for k, v in x.items()}
    T = {}
    for i in range(n):
        T[i, i + 1] = {A: (lc[A][w[i]], f"{A}({w[i]})") for A in lc}
    for L in range(2, n + 1):
        for i in range(n - L + 1):
            j = i + L
            t = {}
            for k in range(i + 1, j):
                X, Y = (T[i, k], T[k, j])
                for A, B, C, c in o["rules"]:
                    if B in X and C in Y:
                        v = (c + X[B][0] + Y[C][0], f"{A}({X[B][1]},{Y[C][1]})")
                        if A not in t or v < t[A]:
                            t[A] = v
            T[i, j] = t
    r = T[0, n][o["root"]]
    g = f"{r[0]}|{r[1]}"
    o = d["cases"][1]["observations"][0]["json"]
    N = o["size"]
    M = cp_model.CpModel()
    x = [[M.NewBoolVar("") for _ in range(N)] for _ in range(N)]

    def line(v, c):
        M.Add(sum(v) == c["total"])
        tr = []
        s = 0
        tr.append((0, 0, 0))
        for q, r in enumerate(c["runs"]):
            for _ in range(r or 1):
                tr.append((s, 1, s + 1))
                s += 1
            if r is None:
                tr.append((s, 1, s))
            if q < len(c["runs"]) - 1:
                tr += [(s, 0, s + 1), (s + 1, 0, s + 1)]
                s += 1
            else:
                tr += [(s, 0, s + 1), (s + 1, 0, s + 1)]
                fin = [s, s + 1]
        M.AddAutomaton(v, 0, fin, tr)

    for i in range(N):
        line(x[i], o["rows"][i])
        line([x[j][i] for j in range(N)], o["columns"][i])
    h = N // 2
    for q, c in enumerate(o["quadrants"]):
        M.Add(sum((x[i + h * (q // 2)][j + h * (q % 2)] for i in range(h) for j in range(h))) == c)
    M.Add(sum((x[i][i] for i in range(N))) == o["diagonals"][0])
    M.Add(sum((x[i][N - 1 - i] for i in range(N))) == o["diagonals"][1])
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = 400
    s.Solve(M)
    v = [[s.Value(y) for y in r] for r in x]
    M.AddBoolOr([y.Not() if k else y for r, q in zip(x, v) for y, k in zip(r, q)])
    assert s.Solve(M) == cp_model.INFEASIBLE
    return [g, "".join((str(k) for r in v for k in r))]


def r14_network_projection_and_blackout_timetable(d):
    o = d["cases"][0]["observations"][0]["json"]
    N = o["nodes"]
    n = len(N)
    L = o["label_calibration"]
    perm = []
    for s in range(n):
        c = Counter({j: sum((a[j] == b[s] for a, b in L)) for j in range(n)}).most_common(2)
        assert c[0][1] >= len(L) - 2, c
        perm.append(c[0][0])
    assert sorted(perm) == list(range(n))
    P = np.array([t["probe"] for t in o["probe_tests"]], float)
    Y = np.array([t["measured"] for t in o["probe_tests"]], float)
    rng = np.random.default_rng(0)
    A = np.zeros((n, n), int)
    for s in range(n):
        while True:
            i = rng.choice(len(P), n, replace=False)
            try:
                x = np.linalg.solve(P[i], Y[i, s])
            except np.linalg.LinAlgError:
                continue
            r = np.rint(x)
            if (
                np.abs(x - r).max() < 0.0001
                and set(r) <= {0, 1}
                and ((P @ r != Y[:, s]).sum() <= 6)
            ):
                A[perm[s]] = r
                break
    g = (
        ",".join((f"{N[i]}>{N[j]}" for i in range(n) for j in range(i + 1, n) if A[i, j]))
        + "|"
        + ",".join(map(str, perm))
    )
    O = d["cases"][1]["observations"]
    G = {}
    for x in O[0]["json"]["gates"]:
        c = [
            (p, a, s)
            for p in range(3, 10)
            for a in range(p)
            for s in range(1, p)
            if sum((int((t - a) % p < s) != y for t, y in x["observations"])) == x["faults"]
        ]
        assert len(c) == 1, (x["gate"], c)
        G[x["gate"]] = c[0]
    o = O[1]["json"]
    V = o["nodes"]
    cp = o["checkpoints"]
    lab = {v: {} for v in V}

    def dom(a, b):
        return all((x <= y for x, y in zip(a[:4], b[:4]))) and (
            a[0] < b[0] or (a[4], a[5]) <= (b[4], b[5])
        )

    def add(v, k, l):
        S = lab[v].setdefault(k, [])
        if any((dom(a, l) for a in S)):
            return
        S[:] = [a for a in S if not dom(l, a)] + [l]

    def arr(v, k):
        c, m, cm, vo = k
        for i, x in enumerate(cp):
            if v == x:
                if cm == 0 and vo == 0:
                    vo = 1
                cm |= 1 << i
        return (c, m, cm, vo)

    add(V[0], arr(V[0], (-1, 0, 0, 0)), (0, 0, 0, 0, (V[0],), ""))
    out = {}
    for e in o["edges"]:
        out.setdefault(e[1], []).append(e)
    for v in V:
        for k, S in list(lab[v].items()):
            for c, t, en, ri, pa, ve in S:
                for i, _, w, toll, du, e, r, col, gt in out.get(v, []):
                    p, a, s = G[gt]
                    z = t
                    while (z - a) % p >= s:
                        z += 1
                    z += du
                    if z > o["deadline"] or en + e > o["energy"] or ri + r > o["risk"]:
                        continue
                    fee = o["change_fee"] if k[0] not in (-1, col) else 0
                    add(
                        w,
                        arr(w, (col, k[1] | 1 << col, k[2], k[3])),
                        (c + toll + fee, z, en + e, ri + r, pa + (w,), ve),
                    )
                    if k[3] == 1 and col == o["permit_color"]:
                        add(
                            w,
                            arr(w, (col, k[1] | 1 << col, k[2], 2)),
                            (
                                c + max(0, toll - o["permit_discount"]) + fee,
                                z,
                                en + e,
                                ri + r,
                                pa + (w,),
                                i,
                            ),
                        )
    F = sorted(
        (
            (l[0], l[1], l[4], l[5], l[2], l[3])
            for k, S in lab[V[-1]].items()
            if k[1] == 15 and k[2] == 3 and (k[3] == 2)
            for l in S
        )
    )
    f = F[0]
    h = (
        ";".join((f"{x}:{p},{a},{s}" for x, (p, a, s) in sorted(G.items())))
        + "|"
        + ">".join(f[2])
        + f"|{f[3]}|{f[0]}|{f[1]}"
    )
    return [g, h]


def r15_serial_operators_and_nonlinear_parity(d):
    o = d["cases"][0]["observations"][0]["json"]
    p = o["p"]
    Q = defaultdict(list)
    for k, x, y in o["probes"]:
        Q[k].append((x, y))
    F = {}
    for k, L in Q.items():
        c = Counter()
        for i, (x, y) in enumerate(L):
            for u, v in L[:i]:
                if x != u:
                    a = (y - v) * pow(x - u, -1, p) % p
                    c[a, (y - a * x) % p] += 1
        ((F[k], m),) = c.most_common(1)
    z = o["terminal"]
    for k in reversed("".join(o["program"])):
        a, b = F[k]
        z = (z - b) * pow(a, -1, p) % p
    g = str(z)
    assert sha256(g.encode()).hexdigest() == o["answer_sha256"]
    o = d["cases"][1]["observations"][0]["json"]
    E = o["examples"]
    random.seed(1)
    mon = [0] + [1 << i for i in range(8)] + [1 << i | 1 << j for i in range(8) for j in range(i)]
    row = lambda x: sum((1 << i for i, m in enumerate(mon) if x & m == m))
    rows = [row(x) for x in range(256)]
    T = [0] * 256
    for b in range(8):
        best = (999, None)
        for _ in range(3000):
            S = random.sample(E, len(E))
            B = {}
            for x, y in S:
                r = rows[x] | (y >> b & 1) << 37
                for h in sorted(B, reverse=True):
                    if r >> h & 1:
                        r ^= B[h]
                q = r & (1 << 37) - 1
                if q:
                    B[q.bit_length() - 1] = r
                if len(B) == 37:
                    break
            c = 0
            for h in sorted(B):
                r = B[h]
                v = r >> 37 & 1
                v ^= (r & (1 << h) - 1 & c).bit_count() & 1
                c |= v << h
            e = sum(((rows[x] & c).bit_count() & 1 != y >> b & 1 for x, y in E))
            if e < best[0]:
                best = (e, c)
        for x in range(256):
            T[x] |= ((rows[x] & best[1]).bit_count() & 1) << b
    assert sorted(T) == list(range(256))
    m = bytes((T.index(c) for c in o["ciphertext"]))
    assert zlib.crc32(m) == o["crc32"]
    return [g, m.decode() + "|" + bytes(T).hex()]


def r16_fracture_plane_and_locked_circuit(d):
    o = d["cases"][0]["observations"][0]["json"]
    W = o["diagonal_cost"]
    n = o["vertices"]
    T = {}
    for i in range(n - 1):
        T[i, i + 1] = (0, ())
    for L in range(2, n):
        for i in range(n - L):
            j = i + L
            b = None
            for k in range(i + 1, j):
                x, y = (T[i, k], T[k, j])
                c = x[0] + y[0]
                if b is None or c <= b[0]:
                    q = (c, tuple(sorted(x[1] + y[1])))
                    if b is None or q < b:
                        b = q
            if L < n - 1:
                b = (b[0] + W[i][j], tuple(sorted(b[1] + ((i, j),))))
            T[i, j] = b
    c, D = T[0, n - 1]
    assert len(D) == n - 3
    g = f"{c}|" + ",".join((f"{a}-{b}" for a, b in D))
    o = d["cases"][1]["observations"][0]["json"]
    R = o["rows"]
    M = [("D", 1, 0), ("L", 0, -1), ("R", 0, 1), ("U", -1, 0), ("W", 0, 0)]
    ((sr, sc),) = [(r, k) for r, x in enumerate(R) for k, ch in enumerate(x) if ch == "S"]

    def nb(s):
        r, c, k, dr, sw, t = s
        if R[r][c] == "X":
            return
        for m, a, b in M:
            if m == "W":
                yield (m, 1, (r, c, k, dr, sw, (t + 1) % 5))
                continue
            y, x = (r + a, c + b)
            if not (0 <= y < len(R) and 0 <= x < len(R[y])):
                continue
            ch = R[y][x]
            w = 3 if ch == "~" else 1
            K, DR, S = (k, dr, sw)
            if ch == "#":
                continue
            if ch in "abc":
                K |= 1 << "abc".index(ch)
            elif ch in "ABC":
                i = 1 << "ABC".index(ch)
                if not dr & i:
                    if not k & i:
                        continue
                    DR |= i
            elif ch in "1234":
                S ^= 1 << int(ch) - 1
            elif ch == "!" and sw != 15:
                continue
            elif ch == "%" and sw & 5 != 5:
                continue
            elif ch == "?" and (t + w) % 5 > 1:
                continue
            elif ch == "X" and (not (k == 7 and dr == 7 and (sw == 15))):
                continue
            yield (m, w, (y, x, K, DR, S, (t + w) % 5))

    s0 = (sr, sc, 0, 0, 0, 0)
    dist = {s0: 0}
    h = [(0, s0)]
    pred = {}
    while h:
        t, s = heapq.heappop(h)
        if t > dist[s] or t > o["time_limit"]:
            continue
        for m, w, q in nb(s):
            pred.setdefault(q, []).append((s, w))
            if t + w < dist.get(q, 10**9):
                dist[q] = t + w
                heapq.heappush(h, (t + w, q))
    G = [s for s in dist if R[s[0]][s[1]] == "X"]
    b = min((dist[s] for s in G))
    ok = {s for s in G if dist[s] == b}
    st = list(ok)
    while st:
        q = st.pop()
        for s, w in pred.get(q, []):
            if dist[s] + w == dist[q] and s not in ok:
                ok.add(s)
                st.append(s)
    s = s0
    p = ""
    while R[s[0]][s[1]] != "X":
        m, w, q = min(((m, w, q) for m, w, q in nb(s) if q in ok and dist[s] + w == dist[q]))
        p += m
        s = q
    return [g, f"{b}|{p}"]


def r17_clockwork_oracle_and_integer_lifts(d):
    O = d["cases"][0]["observations"]
    T = O[0]["json"]["compound_traces"]
    n = O[0]["json"]["registers"]
    pr = O[1]["json"]
    NM = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]
    rol = lambda x, k: (x << k | x >> 8 - k) & 255

    def step(r, nm, a, b, inv=False):
        if nm == "XOR":
            r[a] ^= b & 255
        elif nm == "ADD":
            r[a] = (r[a] + (-b if inv else b)) % 256
        elif nm == "ROL":
            r[a] = rol(r[a], (-b if inv else b) % 8)
        elif nm == "SWAP":
            r[a], r[b] = (r[b], r[a])
        elif nm == "MIX":
            r[a] = (r[a] + (-r[b] if inv else r[b])) % 256
        elif nm == "MUL":
            r[a] = r[a] * (pow(b | 1, -1, 256) if inv else b | 1) % 256
        else:
            r[a] ^= r[b]

    ops = sorted({i[0] for t in T for i in t["instructions"]} | {i[0] for i in pr["instructions"]})
    ok = []
    for p in permutations(NM):
        m = dict(zip(ops, p))
        C = [set(range(n)) for _ in range(n)]
        try:
            for t in T:
                r = list(bytes.fromhex(t["before"]))
                e = bytes.fromhex(t["exported_after"])
                for o, a, b in t["instructions"]:
                    step(r, m[o], a, b)
                if sorted(r) != sorted(e):
                    break
                for s in range(n):
                    C[s] = {c for c in C[s] if r[c] == e[s]}
            else:
                ok.append((m, C))
        except IndexError:
            pass
    m, C = ok[0]
    assert all((len(c) == 1 for c in C))
    P = [c.pop() for c in C]
    e = bytes.fromhex(pr["exported_terminal"])
    r = [0] * n
    for s, c in enumerate(P):
        r[c] = e[s]
    for o, a, b in reversed(pr["instructions"]):
        step(r, m[o], a, b, True)
    g = bytes(r).hex() + "|" + ",".join(map(str, P)) + "|" + ",".join((f"{k}:{m[k]}" for k in ops))
    o = d["cases"][1]["observations"][0]["json"]
    x = [int(v) for v in o["terminal"]]
    for i, j, c in reversed(o["operations"]):
        assert i != j
        x[i] -= c * x[j] ** 2
    h = ",".join(map(str, x))
    assert sha256(h.encode()).hexdigest() == o["answer_sha256"]
    return [g, h]


def r18_mixed_radix_and_subset_transcript(d):
    o = d["cases"][0]["observations"][0]["json"]
    B = o["bases"]
    n = len(B)

    def dg(x):
        r = []
        for b in B:
            x, q = divmod(x, b)
            r.append(q)
        return r

    C = [set(range(n)) for _ in B]
    for x, e in o["probes"]:
        q = dg(x)
        for s in range(n):
            C[s] = {c for c in C[s] if q[c] == e[s]}
    P = [c.pop() for c in C if len(c) == 1]
    assert len(set(P)) == n
    q = [0] * n
    for s, c in enumerate(P):
        q[c] = o["target"][s]
    v = 0
    for b, x in zip(reversed(B), reversed(q)):
        v = v * b + x
    g = str(v)
    assert sha256(g.encode()).hexdigest() == o["answer_sha256"]
    o = d["cases"][1]["observations"][0]["json"]
    W = o["weights"]
    K = 15
    h = 17

    def sums(r):
        s = [(0, 0, 0)]
        for i in r:
            s += [(a + W[i], b + (i + 1) ** 3, c + 1) for a, b, c in s]
        return s

    D = {}
    for m, t in enumerate(sums(range(h))):
        D.setdefault(t, []).append(m)
    for m, (a, b, c) in enumerate(sums(range(h, 34))):
        for z in D.get((o["sum"] - a, o["check"] - b, K - c), []):
            I = [i for i in range(34) if (z | m << h) >> i & 1]
            t = ",".join(map(str, I))
            k = sha256(t.encode()).hexdigest() == o["answer_sha256"]
            if k:
                return [g, t]


def dispatch(j):
    @lru_cache(None)
    def f(i, u, b):
        if i == len(j["layers"]):
            return (0, ())
        r = (10**9, ())
        for s, t, c, w in j["layers"][i]:
            if s == u and c <= b:
                x = f(i + 1, t, b - c)
                if x[0] < 10**8:
                    r = min(r, (x[0] - w, (t,) + x[1]))
        return r

    return "".join(j["glyphs"][i][t] for i, t in enumerate(f(0, 0, j["budget"])[1]))


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def open_docket(docket, answer):
    key = sha256(json.dumps(answer, separators=(",", ":"), ensure_ascii=True).encode()).digest()
    ct, nonce = bytes.fromhex(docket["ciphertext"]), bytes.fromhex(docket["nonce"])
    stream = b"".join(
        blake2s(nonce + struct.pack(">I", i), key=key, digest_size=32).digest()
        for i in range(len(ct) // 32 + 1)
    )
    pt = xor(ct, stream)
    assert (
        sha256(pt).hexdigest() == docket["digest"]
    ), f"wrong answer before docket {docket['number']}"
    return pt.decode()


def open_archive(sealed, token):
    desc = sealed["descriptor"]
    key, nonce = sha256(token.encode()).digest(), bytes.fromhex(desc["nonce"])
    ct = base64.b64decode(sealed["data"])
    stream = b"".join(
        hmac.new(key, nonce + struct.pack(">I", i), sha256).digest()
        for i in range(len(ct) // 32 + 1)
    )
    pt = zlib.decompress(xor(ct, stream))
    assert sha256(pt).hexdigest() == desc["sha256"] and len(pt) == desc["bytes"]
    return pt.decode()


def open_record(line, seq, previous):
    ct = base64.b85decode(line.split("|", 1)[1])
    stream = shake_256(b"WS" + struct.pack(">I", seq) + previous.encode()).digest(len(ct))
    return zlib.decompress(xor(ct, stream)).decode()


DOCKETS = [
    d01_two_couriers,
    d02_rooted_stores,
    d03_fuel_voucher,
    d04_departures,
    d05_alternating_checkpoints,
    d06_packing_list_corrections,
    d07_weekly_supply_inventory,
    d08_marked_bridge_repair,
    d09_crew_assignment,
    d10_crate_order,
    d11_quarantine_camps,
    d12_secure_perimeter,
    d13_inventory_ledger,
    d14_repair_crews,
    d15_sparse_route_alignment,
    d16_dormant_emergency_register,
    d17_alternating_departures,
    d18_convoy_grouping,
    d19_fifteen_day_watch,
    d20_tree_message_registers,
    d21_shelter_approach,
    d22_resource_allocations,
    d23_supply_game,
    d24_circular_delivery_manifest,
    d25_marked_night_tour,
    d26_ration_distribution,
    d27_uncertain_radio_route,
    d28_forbidden_dispatch_strings,
    d29_emergency_gate_network,
    d30_guard_posts_on_the_drainage_tree,
    d31_radio_dispatch_components,
    d32_inventory_checksum_windows,
    d33_dispatch_deadlines,
    d34_crate_dominos_on_a_damaged_floor,
    d35_balanced_cargo_partitions,
    d36_three_relief_depots,
    d37_alternating_slope_route,
    d38_damaged_manifest_alignment,
    d39_bridge_opening_schedule,
    d40_quota_constrained_courier_assignment,
    d41_multi_signature_route,
    d42_ration_budget_frontier,
    d43_five_alternate_escape_paths,
]
RECORDS = [
    r01_sable_grammar_and_mutual_preference,
    r02_polyform_foundry_and_single_pass_itinerary,
    r03_sequence_alignment_and_coupled_placement,
    r04_postfix_scriptorium_and_cipher_cages,
    r05_black_pendulum_and_red_dispatch,
    r06_twofold_inventory_and_factory_interlock,
    r07_trajectory_forge_and_latent_channel,
    r08_state_bus_and_balanced_severance,
    r09_matching_vault_and_interference_spectrum,
    r10_numbered_shares_and_frozen_recurrence,
    r11_state_echo_and_threefold_budget,
    r12_hidden_dendrite_and_fragmented_seating,
    r13_weighted_syntax_and_ivory_mosaic,
    r14_network_projection_and_blackout_timetable,
    r15_serial_operators_and_nonlinear_parity,
    r16_fracture_plane_and_locked_circuit,
    r17_clockwork_oracle_and_integer_lifts,
    r18_mixed_radix_and_subset_transcript,
]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "Silver_Lake_Supply_Run.txt"
    with open(path) as fh:
        book = json.load(fh)

    data, page = book["first_docket"]["data"], None
    for n, (solve, docket) in enumerate(zip(DOCKETS, book["remaining_dockets"], strict=True), 1):
        page = open_docket(docket, solve(data))
        print(f"[layer 1] docket {n:2} solved")
        if n < len(DOCKETS):
            data = json.loads(page)["data"]
    print(f"[layer 1] archive token {page}")

    lines = open_archive(book["sealed_archive"], page).split("\n")
    print("[archive] SHA-256 matches")
    previous = dispatch(json.loads(lines[0]))
    print(f"[layer 2] dispatch {previous}")
    for seq in range(1, len(RECORDS) + 1):
        previous = "\n".join(RECORDS[seq - 1](json.loads(open_record(lines[seq], seq, previous))))
        print(f"[layer 2] record {seq:2} solved")
    print("FLAG:", open_record(lines[len(RECORDS) + 1], len(RECORDS) + 1, previous))


if __name__ == "__main__":
    main()
