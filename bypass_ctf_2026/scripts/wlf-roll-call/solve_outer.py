"""WLF Roll Call, outer layer: puzzles C01-C35, one function each.

Usage: python3 solve_outer.py WLF_Roll_Call.csv      (prints each answer, then the archive token)
Every page after the first is authenticated by its SHA-256 digest, so a wrong answer cannot go unnoticed.
"""
import collections, itertools, json, sys, time
import z3
from chain import decrypt_page, load_rows


def grid(n, m, lo, hi, s, tag="x"):
    g = [[z3.Int(f"{tag}{r}_{c}") for c in range(m)] for r in range(n)]
    s.add([z3.And(v >= lo, v <= hi) for row in g for v in row])
    return g


def only(s, variables):
    """the solver's one and only model, as ints"""
    assert s.check() == z3.sat, "no solution"
    m = s.model()
    out = [m.eval(v, True) for v in variables]
    s.push()
    s.add(z3.Or([v != o for v, o in zip(variables, out)]))
    if s.check() != z3.unsat:
        print("   warning: more than one solution")
    s.pop()
    return [o.as_long() if z3.is_int_value(o) else z3.is_true(o) for o in out]


def rows_of(flat, m):
    return [flat[i:i + m] for i in range(0, len(flat), m)]


def c01(d):
    """skyscrapers"""
    n = len(d["left"])
    s = z3.Solver()
    g = grid(n, n, 1, n, s)
    s.add([z3.Distinct(r) for r in g] + [z3.Distinct(c) for c in zip(*g)])
    s.add([g[r][c] == v for r, c, v in d["givens"]])

    def seen(line, k):
        s.add(z3.Sum([z3.If(z3.And([line[j] < line[i] for j in range(i)]), 1, 0) for i in range(n)]) == k)
    for i in range(n):
        col = [g[r][i] for r in range(n)]
        seen(g[i], d["left"][i]); seen(g[i][::-1], d["right"][i])
        seen(col, d["top"][i]); seen(col[::-1], d["bottom"][i])
    return rows_of(only(s, [v for r in g for v in r]), n)


def c02(d):
    """futoshiki"""
    s = z3.Solver()
    g = grid(6, 6, 1, 6, s)
    s.add([z3.Distinct(r) for r in g] + [z3.Distinct(c) for c in zip(*g)])
    s.add([g[r][c] == v for r, c, v in d["givens"]])
    s.add([g[r][c] < g[r][c+1] if less else g[r][c] > g[r][c+1] for r, c, less in d["horizontal"]])
    s.add([g[r][c] < g[r+1][c] if less else g[r][c] > g[r+1][c] for r, c, less in d["vertical"]])
    return rows_of(only(s, [v for r in g for v in r]), 6)


def c03(d):
    """binairo"""
    n = d["n"]
    s = z3.Solver()
    g = grid(n, n, 0, 1, s)
    s.add([g[r][c] == v for r, c, v in d["givens"]])
    for lines in (g, list(zip(*g))):
        for a in lines:
            s.add(z3.Sum(list(a)) == n // 2)
            for i in range(n - 2):
                t = a[i] + a[i+1] + a[i+2]
                s.add(t > 0, t < 3)
        s.add([z3.Or([x != y for x, y in zip(a, b)]) for a, b in itertools.combinations(lines, 2)])
    return rows_of(only(s, [v for r in g for v in r]), n)


def c04(d):
    """star battle"""
    R, bad = d["regions"], {tuple(c) for c in d["forbidden"]}
    n = len(R)
    found = [p for p in itertools.permutations(range(n))
             if all(abs(a - b) > 1 for a, b in zip(p, p[1:]))
             and len({R[r][c] for r, c in enumerate(p)}) == n
             and not any((r, c) in bad for r, c in enumerate(p))]
    assert len(found) == 1
    return list(found[0])


def exact_cover(options, cells):
    """options: list (one entry per piece) of lists of frozensets; choose one each, covering cells exactly"""
    def go(left, free):
        if not left:
            if not free:
                yield {}
            return
        k = min(left, key=lambda i: sum(o <= free for o in options[i]))
        for o in options[k]:
            if o <= free:
                for rest in go(left - {k}, free - o):
                    yield {k: o, **rest}
    return list(go(frozenset(range(len(options))), frozenset(cells)))


def c05(d):
    """shikaku"""
    n, clues = d["size"], d["clues"]
    options, box = [], {}
    for r, c, area in clues:
        fit = []
        for h in (h for h in range(1, n + 1) if area % h == 0 and area // h <= n):
            w = area // h
            for t in range(max(0, r - h + 1), min(r, n - h) + 1):
                for l in range(max(0, c - w + 1), min(c, n - w) + 1):
                    if sum(t <= y < t + h and l <= x < l + w for y, x, _ in clues) == 1:
                        o = frozenset((y, x) for y in range(t, t + h) for x in range(l, l + w))
                        fit.append(o)
                        box[o] = [t, l, t + h, l + w]
        options.append(fit)
    (found,) = exact_cover(options, itertools.product(range(n), repeat=2))
    return [box[found[i]] for i in range(len(clues))]


def c06(d):
    """minesweeper"""
    n = d["size"]
    s = z3.Solver()
    g = grid(n, n, 0, 1, s)
    s.add(z3.Sum([v for r in g for v in r]) == d["mine_count"])
    for r, c, k in d["clues"]:
        s.add(g[r][c] == 0)
        s.add(z3.Sum([g[y][x] for y in range(max(0, r-1), min(n, r+2)) for x in range(max(0, c-1), min(n, c+2))]) == k)
    flat = only(s, [v for r in g for v in r])
    return [[i // n, i % n] for i, v in enumerate(flat) if v]


def c07(d):
    """tents and trees"""
    n, trees = d["size"], [tuple(t) for t in d["trees"]]
    bad = {tuple(c) for c in d["forbidden"]} | set(trees)
    beside = [[(r+a, c+b) for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0))
               if 0 <= r+a < n and 0 <= c+b < n and (r+a, c+b) not in bad] for r, c in trees]
    found = set()
    for tents in itertools.product(*beside):
        if [sum(r == i for r, _ in tents) for i in range(n)] == d["row_counts"] \
                and [sum(c == i for _, c in tents) for i in range(n)] == d["col_counts"] \
                and all(max(abs(a - x), abs(b - y)) > 1 for (a, b), (x, y) in itertools.combinations(tents, 2)):
            found.add(tuple(sorted(tents)))
    (found,) = found
    return [list(t) for t in found]


def c08(d):
    """knights and knaves: honest people make only true statements, liars only false ones"""
    said = [[(int(m, 16), k) for m, k in p] for p in d["statements"]]
    found = [h for h in range(1 << d["people"])
             if all(((h & m).bit_count() == k) == (h >> i & 1) for i, p in enumerate(said) for m, k in p)]
    assert len(found) == 1
    return [i for i in range(d["people"]) if found[0] >> i & 1]


def c09(d):
    """mastermind with exact matches only"""
    (found,) = [p for p in itertools.permutations(range(9))
                if all(sum(a == b for a, b in zip(p, g)) == k for g, k in d["guesses"])]
    return list(found)


def c10(d):
    """alphametic in another base"""
    found = []
    for p in itertools.permutations(range(d["base"]), 8):
        v = dict(zip("ABCDEFGH", p))
        num = lambda w: sum(v[ch] * d["base"] ** i for i, ch in enumerate(reversed(w)))
        if all(num(a) + num(b) == num(c) and all(len(w) == 1 or v[w[0]] for w in (a, b, c)) for a, b, c in d["equations"]):
            found.append(p)
    assert len(found) == 1
    return list(found[0])


def c11(d):
    """word square from two lists"""
    cols, n = set(d["columns"]), 6
    prefixes = {w[:i] for w in cols for i in range(n + 1)}

    def go(square):
        if len(square) == n:
            yield square
            return
        for w in dict.fromkeys(d["rows"]):
            r = len(square)
            if all(w[c] == ch for y, c, ch in d["fixed"] if y == r):
                new = square + [w]
                if all("".join(x[c] for x in new) in prefixes for c in range(n)):
                    yield from go(new)
    found = list(go([]))
    assert len(found) == 1, found
    return found[0]


def c12(d):
    """battleships"""
    n, found = d["size"], set()

    def go(left, used, near):
        if not left:
            if [sum(r == i for r, _ in used) for i in range(n)] == d["rows"] \
                    and [sum(c == i for _, c in used) for i in range(n)] == d["columns"]:
                found.add(tuple(sorted(used)))
            return
        k = left[0]
        for r, c, (a, b) in itertools.product(range(n), range(n), ((0, 1), (1, 0)) if k > 1 else ((0, 1),)):
            ship = {(r + a * i, c + b * i) for i in range(k)}
            if r + a * (k-1) < n and c + b * (k-1) < n and not ship & near \
                    and all(d["rows"][y] and d["columns"][x] for y, x in ship):
                go(left[1:], used | ship,
                   near | {(y + p, x + q) for y, x in ship for p in (-1, 0, 1) for q in (-1, 0, 1)})
    go(d["fleet"], frozenset(), frozenset(map(tuple, d["water"])))
    (found,) = found
    return [list(c) for c in found]


def c13(d):
    """hashiwokakero on a fixed edge list"""
    E, deg, fixed = d["edges"], d["degree"], dict(d["fixed"])
    last = {}
    for i, (a, b) in enumerate(E):
        last[a] = last[b] = i
    found = []

    def go(i, left, x):
        if i == len(E):
            reach, todo = {0}, [0]
            while todo:
                u = todo.pop()
                for (a, b), k in zip(E, x):
                    if k and u in (a, b) and a + b - u not in reach:
                        reach.add(a + b - u); todo.append(a + b - u)
            if len(reach) == len(deg):
                found.append(x)
            return
        a, b = E[i]
        for k in [fixed[i]] if i in fixed else range(3):
            new = list(left)
            new[a] -= k; new[b] -= k
            if min(new[a], new[b]) >= 0 and not (last[a] == i and new[a]) and not (last[b] == i and new[b]):
                go(i + 1, new, x + [k])
    go(0, deg, [])
    assert len(found) == 1
    return found[0]


def c14(d):
    """mirror survey"""
    n, at = d["size"], {tuple(m): i for i, m in enumerate(d["mirrors"])}

    def trace(bits, r, c, k):
        steps, seen = 0, set()
        while True:
            r += (0, 1, 0, -1)[k]; c += (1, 0, -1, 0)[k]; steps += 1
            if not (0 <= r < n and 0 <= c < n):
                return [r, c, steps]
            if (r, c) in at:
                k = k ^ 1 if bits[at[r, c]] else 3 - k
            if (r, c, k) in seen:
                return [-9, -9, steps]
            seen.add((r, c, k))
    (found,) = [b for b in itertools.product((0, 1), repeat=len(at))
                if all(b[i] == v for i, v in d["fixed"]) and all(trace(b, *p) == out for p, out in d["probes"])]
    return list(found)


def c15(d):
    """kakuro"""
    n = d["size"]
    s = z3.Solver()
    g = grid(n, n, 1, 9, s)
    for cells, total in d["runs"]:
        v = [g[r][c] for r, c in cells]
        s.add(z3.Sum(v) == total)
        if len(v) > 1:
            s.add(z3.Distinct(v))
    s.add([g[r][c] == v for (r, c), v in d["fixed"]])
    return only(s, [g[r][c] for r in range(n) for c in range(n) if [r, c] not in d["black"]])


def loops(edges, bits):
    """number of connected pieces among the chosen edges"""
    group = {}
    find = lambda u: u if group.setdefault(u, u) == u else find(group[u])
    for (a, b), on in zip(edges, bits):
        if on:
            group[find(tuple(a))] = find(tuple(b))
    return len({find(u) for u in list(group)})


def c16(d):
    """slitherlink"""
    E, n = [tuple(map(tuple, e)) for e in d["edges"]], d["size"]
    x = dict(zip(E, z3.Ints(" ".join(f"e{i}" for i in range(len(E))))))
    s = z3.Solver()
    s.add([z3.And(v >= 0, v <= 1) for v in x.values()])
    s.add([x[E[i]] == v for i, v in d["fixed"]])
    for p in {q for e in E for q in e}:
        t = z3.Sum([v for e, v in x.items() if p in e])
        s.add(z3.Or(t == 0, t == 2))
    for r in range(n):
        for c in range(n):
            if d["clues"][r][c] is not None:
                s.add(x[(r, c), (r, c+1)] + x[(r+1, c), (r+1, c+1)] + x[(r, c), (r+1, c)] + x[(r, c+1), (r+1, c+1)] == d["clues"][r][c])
    found = []
    while s.check() == z3.sat:
        bits = [s.model().eval(v, True).as_long() for v in x.values()]
        if loops(E, bits) == 1:
            found.append(bits)
        s.add(z3.Or([v != b for v, b in zip(x.values(), bits)]))
    assert len(found) == 1
    return found[0]


def c17(d):
    """n queens"""
    bad, fixed = {tuple(b) for b in d["blocked"]}, dict(d["fixed"])

    def go(p):
        r = len(p)
        if r == d["size"]:
            yield p
            return
        for c in [fixed[r]] if r in fixed else range(d["size"]):
            if (r, c) not in bad and all(c != q and abs(c - q) != r - i for i, q in enumerate(p)):
                yield from go(p + [c])
    (found,) = go([])
    return found


def c18(d):
    """dominosa: each domino covers two cells and one value pair, so it is an exact cover"""
    G = d["grid"]
    h, w = len(G), len(G[0])
    place = collections.defaultdict(list)
    for r in range(h):
        for c in range(w):
            for y, x in ((r, c+1), (r+1, c)):
                if y < h and x < w:
                    place[tuple(sorted((G[r][c], G[y][x])))].append(frozenset({(r, c), (y, x)}))
    for f in d["fixed"]:
        f = frozenset(map(tuple, f))
        place[tuple(sorted(G[r][c] for r, c in f))] = [f]
    (found,) = exact_cover(list(place.values()), itertools.product(range(h), range(w)))
    return sorted(sorted(map(list, o)) for o in found.values())


def c19(d):
    """hidato"""
    n, at = d["size"], {k: (r, c) for k, r, c in d["givens"]}
    taken, found = set(at.values()), []

    def go(path):
        k = len(path) + 1
        if k > n * n:
            found.append(path)
            return
        r, c = path[-1]
        for y in range(max(0, r-1), min(n, r+2)):
            for x in range(max(0, c-1), min(n, c+2)):
                if (at.get(k) == (y, x) or k not in at and (y, x) not in taken) and (y, x) not in path:
                    go(path + [(y, x)])
    go([at[1]])
    assert len(found) == 1
    return [[found[0].index((r, c)) + 1 for c in range(n)] for r in range(n)]


def c20(d):
    """kenken"""
    n = d["size"]
    s = z3.Solver()
    g = grid(n, n, 1, n, s)
    s.add([z3.Distinct(r) for r in g] + [z3.Distinct(c) for c in zip(*g)])
    for cells, op, k in d["cages"]:
        v = [g[r][c] for r, c in cells]
        s.add({"=": lambda: v[0] == k, "+": lambda: z3.Sum(v) == k, "*": lambda: z3.Product(v) == k,
               "-": lambda: z3.Or(v[0] - v[1] == k, v[1] - v[0] == k)}[op]())
    s.add([g[r][c] == v for r, c, v in d["fixed"]])
    return rows_of(only(s, [v for r in g for v in r]), n)


def c21(d):
    """paired permutations"""
    n = d["people"]
    s = z3.Solver()
    first, second = grid(2, n, 0, n - 1, s)
    s.add(z3.Distinct(first), z3.Distinct(second))
    for i, kind, *v in d["clues"]:
        s.add(first[i] + second[i] == v[0] if kind == "sum" else
              first[i] - second[v[0]] == v[1] if kind == "cross" else first[i] == v[0])
    return rows_of(only(s, first + second), n)


def c22(d):
    """linear relations mod 5 with exact colour totals"""
    n = sum(d["totals"])
    s = z3.Solver()
    (x,) = grid(1, n, 0, 4, s)
    for i, j, a, b, v in d["relations"]:
        s.add((a * x[i] + b * x[j]) % 5 == v)
    s.add([z3.Sum([z3.If(v == k, 1, 0) for v in x]) == t for k, t in enumerate(d["totals"])])
    return only(s, x)


def c23(d):
    """diagonal sudoku"""
    s = z3.Solver()
    g = grid(9, 9, 1, 9, s)
    units = g + list(zip(*g)) + [[g[i][i] for i in range(9)], [g[i][8 - i] for i in range(9)]]
    units += [[g[r + i][c + j] for i in range(3) for j in range(3)] for r in (0, 3, 6) for c in (0, 3, 6)]
    s.add([z3.Distinct(list(u)) for u in units])
    s.add([g[r][c] == v for r, c, v in d["givens"]])
    return rows_of(only(s, [v for r in g for v in r]), 9)


def c24(d):
    """nonogram"""
    h, w = len(d["rows"]), len(d["columns"])
    runs = lambda line: [len(list(g)) for bit, g in itertools.groupby(line) if bit]
    lines = {n: [(b, runs(b)) for b in itertools.product((0, 1), repeat=n)] for n in {h, w}}
    fits = lambda clue, n: [b for b, r in lines[n] if r == [k for k in clue if k]]
    cols, found = [fits(c, h) for c in d["columns"]], []

    def go(g, cols):
        r = len(g)
        if r == h:
            found.append([list(x) for x in g])
            return
        for b in fits(d["rows"][r], w):
            if all(b[c] == v for y, c, v in d["givens"] if y == r):
                left = [[o for o in opts if o[r] == b[c]] for c, opts in enumerate(cols)]
                if all(left):
                    go(g + [b], left)
    go([], cols)
    assert len(found) == 1
    return found[0]


def c25(d):
    """kropki"""
    s = z3.Solver()
    g = grid(5, 5, 1, 5, s)
    s.add([z3.Distinct(r) for r in g] + [z3.Distinct(c) for c in zip(*g)])
    s.add([g[r][c] == v for r, c, v in d["givens"]])
    for key, a, b in (("horizontal", 0, 1), ("vertical", 1, 0)):
        for r, c, code in d[key]:
            u, v = g[r][c], g[r + a][c + b]
            s.add(z3.Or(u - v == 1, v - u == 1) == bool(code & 1), z3.Or(u == 2 * v, v == 2 * u) == bool(code & 2))
    return rows_of(only(s, [v for r in g for v in r]), 5)


def c26(d):
    """latin square with pair sums"""
    s = z3.Solver()
    g = grid(6, 6, 1, 6, s)
    s.add([z3.Distinct(r) for r in g] + [z3.Distinct(c) for c in zip(*g)])
    s.add([g[a][b] + g[r][c] == k for a, b, r, c, k in d["sums"]])
    s.add([g[r][c] == v for r, c, v in d["givens"]])
    return rows_of(only(s, [v for r in g for v in r]), 6)


def c27(d):
    """zebra puzzle"""
    P = list(itertools.permutations(range(5)))
    (found,) = [a for a in (((0, 1, 2, 3, 4),) + p for p in itertools.product(P, repeat=3))
                if all(a[p].index(v) == a[q].index(w) for p, v, q, w in d["clues"])]
    return [list(t) for t in zip(*found[1:])]


def c28(d):
    """three-colour mosaic"""
    s = z3.Solver()
    g = grid(5, 5, 0, 2, s)

    def count(cells, want):
        s.add([z3.Sum([z3.If(v == k, 1, 0) for v in cells]) == n for k, n in enumerate(want)])
    for i in range(5):
        count(g[i], d["rows"][i])
        count([g[r][i] for r in range(5)], d["cols"][i])
    for r, c, *want in d["windows"]:
        count([g[r + a][c + b] for a in (0, 1) for b in (0, 1)], want)
    s.add([g[r][c] == v for r, c, v in d["givens"]])
    return rows_of(only(s, [v for r in g for v in r]), 5)


def c29(d):
    """ranking from comparisons"""
    (found,) = [p for p in itertools.permutations(range(d["residents"]))
                if all((p[a] < p[b]) == bool(v) for a, b, v in d["comparisons"])]
    return list(found)


def c30(d):
    """akari"""
    n, wall = d["size"], {(r, c): k for r, c, k in d["walls"]}
    s = z3.Solver()
    x = {(r, c): z3.Int(f"b{r}_{c}") for r in range(n) for c in range(n) if (r, c) not in wall}
    s.add([z3.And(v >= 0, v <= 1) for v in x.values()])
    for r, c in x:
        sees = []
        for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            y, z = r + a, c + b
            while (y, z) in x:
                sees.append(x[y, z]); y += a; z += b
        s.add(z3.Sum([x[r, c]] + sees) >= 1)
        s.add([z3.Not(z3.And(x[r, c] == 1, v == 1)) for v in sees])
    for (r, c), k in wall.items():
        if k is not None:
            s.add(z3.Sum([x[p] for p in ((r, c+1), (r, c-1), (r+1, c), (r-1, c)) if p in x] + [z3.IntVal(0)]) == k)
    s.add([x[r, c] == v for r, c, v in d["anchors"]])
    return sorted(list(p) for p, v in zip(x, only(s, list(x.values()))) if v)


def c31(d):
    """hitori"""
    V = d["values"]
    n = len(V)
    cells, found = set(itertools.product(range(n), repeat=2)), []
    for shaded in itertools.combinations(sorted(cells), d["shaded_count"]):
        dark = set(shaded)
        if any((r, c+1) in dark or (r+1, c) in dark for r, c in shaded) \
                or any(((r, c) in dark) != bool(v) for r, c, v in d["anchors"]):
            continue
        light = cells - dark
        if len({(r, V[r][c]) for r, c in light}) < len(light) or len({(c, V[r][c]) for r, c in light}) < len(light):
            continue
        seen = {min(light)}
        todo = list(seen)
        while todo:
            r, c = todo.pop()
            new = {(r, c+1), (r, c-1), (r+1, c), (r-1, c)} & light - seen
            seen |= new; todo += new
        if seen == light:
            found.append(shaded)
    assert len(found) == 1
    return [list(p) for p in found[0]]


def c32(d):
    """permutation from subset sums"""
    (found,) = [p for p in itertools.permutations(range(1, 9))
                if all(sum(p[i] for i in ix) == t for ix, t in d["clues"]) and all(p[i] == v for i, v in d["givens"])]
    return list(found)


def c33(d):
    """fill-a-pix"""
    n = 5
    s = z3.Solver()
    g = grid(n, n, 0, 1, s)
    s.add([g[r][c] == v for r, c, v in d["anchors"]])
    for r, c, k in d["clues"]:
        s.add(z3.Sum([g[y][x] for y in range(max(0, r-1), min(n, r+2)) for x in range(max(0, c-1), min(n, c+2))]) == k)
    return rows_of(only(s, [v for r in g for v in r]), n)


def c34(d):
    """line order from offsets"""
    (found,) = [p for p in itertools.permutations(range(8))
                if all(p.index(b) - p.index(a) == k for a, b, k in d["offsets"])]
    return list(found)


def c35(d):
    """parity equations"""
    (found,) = [b for b in itertools.product((0, 1), repeat=7)
                if all(sum(b[i] for i in ix) % 2 == v for ix, v in d["groups"]) and all(b[i] == v for i, v in d["anchors"])]
    return list(found)


if __name__ == "__main__":
    rows = load_rows(sys.argv[1])
    page = json.loads(rows["district", 1])
    n = 1
    while f"c{n:02}" in globals():
        t = time.time()
        answer = globals()[f"c{n:02}"](page["data"])
        text = decrypt_page(rows, n + 1, answer)        # raises if the digest does not match
        print(f"[ok] {page['id']} {page['district']} ({time.time()-t:.1f}s): {json.dumps(answer, separators=(',', ':'))[:90]}", flush=True)
        n += 1
        if n == 36:
            print("archive token:", text)
            break
        page = json.loads(text)
    else:
        print(f"--- next: {json.dumps(page)}")
