# Original PNG required. The WebP preview is not the input.
import base64, contextlib, itertools as it, random, sys
from pathlib import Path
from PIL import Image
import json,numpy as np,hashlib,hmac,zlib,io
f=Path(sys.argv[1]).read_bytes()
i=Image.open(io.BytesIO(f)); d=json.loads(i.info['Survey']);s=d['survey'];r=[]
for p in s['panels']:
 n=p['panel']; a=np.array(i)[:,31*n:31*n+31]
 b,c,e,*rest=[np.argwhere((a==v).all(2))[0] for v in s['anchor_colors']]
 def pos(x,y):return (b+(c-b)*x+(e-b)*y)%31
 assert all((pos(*xy)==v).all() for xy,v in zip(p['anchors'][3:],rest))
 m=np.array([[s['palette'].index(t) if t in s['palette'] else -1 for x in range(31) for t in [a[tuple(pos(x,y))].tolist()]] for y in range(31)])
 w=np.lib.stride_tricks.sliding_window_view(np.pad(m,2,mode='wrap'),(5,5))
 for t in p['sightings']:
  dist=np.minimum.reduce([(w!=np.rot90(u,k)).sum((2,3)) for u in [t,t[::-1]] for k in range(4)])
  (y,x),=np.argwhere(dist<=2).tolist();r.append([n,x,y])
H=lambda x:hashlib.sha256(x)
token=H(json.dumps(r,separators=(',',':')).encode()).hexdigest()
j=f.rindex(b'caPT'); l=int.from_bytes(f[j-4:j],'big');data=f[j+4:j+4+l];ar=d['archive']
key=H(token.encode()).digest()
stream=b''.join(hmac.digest(key,bytes.fromhex(ar['nonce'])+k.to_bytes(4,'big'),'sha256') for k in range((l+31)//32))
out=zlib.decompress(bytes(x^y for x,y in zip(data,stream)))
assert H(out).hexdigest()==ar['sha256']
im=Image.open(io.BytesIO(out)); a=np.array(im);d=json.loads(im.info['field-record'])
W=np.lib.stride_tricks.sliding_window_view(a[90:1050:10,35:995:10,0],(11,11))
L=[]
for x,y,h,n in d['plates']:
 t=a[y:y+275:25,x:x+275:25,0]
 l=[]
 for f in range(2):
  for k in range(4):
   v=(W!=np.rot90(t[::-1] if f else t,k)).sum((2,3))
   l.extend((int(v[i,j]),i,j,f,k) for i,j in np.argwhere(v<55))
 L.append(l)
P,=[p for p in it.product(*L) if sum((p[i][1]-p[j][1])**2+(p[i][2]-p[j][2])**2!=r for i,j,r in d['range2'])<=1]

# Bitmap templates transcribed from the numbered tags and atlas typeface.
def glyph(mask):
    mask = mask[mask.any(1)]
    mask = mask[:, mask.any(0)]
    return np.packbits(mask).tobytes().hex()
FONT = {
    '084218c5c0': 'J',
    '11952f8840': '4',
    '74422223e0': '2',
    '74610845c0': 'C',
    '746178c5e0': 'G',
    '746318c5c0': 'O',
    '74631ac9a0': 'Q',
    '7463f8c620': 'A',
    '7c20e087c0': 'S',
    '84210843e0': 'L',
    '8c54421080': 'Y',
    '8c6318a880': 'V',
    '8c6318c5c0': 'U',
    '8ca98a4a20': 'K',
    '8e6b38c620': 'N',
    '8eeb58c620': 'M',
    'f46318c7c0': 'D',
    'f463e8c7c0': 'B',
    'f463ea4a20': 'R',
    'f8444443e0': 'Z',
    'f9084213e0': 'I',
    'fc21e84200': 'F',
    'fc21e843e0': 'E',
}
TAGS = {
    '42c64a525f42e2': 14,
    '4b6492492fc0': 11,
    '4ed0505e5151ee': 16,
    '4ed141424448ff': 12,
    '4ed153555951ee': 10,
    '5ec1414e4141fe': 13,
    '5fd0505e4141fe': 15,
    '70a269aab2cfe22708': 4,
    '728e9aaaca8a77': 1,
    '73a309c2becc631738': 6,
    '73a31986a2c922877c': 2,
    '73a319c6aecc631738': 8,
    '73a319c6afc8621738': 9,
    '77a21986aec8621778': 3,
    '77e2198aa4ca228720': 7,
    '77e309c2bec8621778': 5,
}

letters = ''
for (_,i,j,f,k),(x,y,h,n) in zip(P,d['plates']):
    ids = np.arange(n*n).reshape(n,n)
    ids = np.rot90(ids[::-1] if f else ids,k)
    marked = {}
    for u,v in np.ndindex(n,n):
        tile = a[y+u*h:y+(u+1)*h,x+v*h:x+(v+1)*h,0]
        if not (tile==251).any():
            continue
        number = TAGS[glyph(tile==22)]
        U,V = np.argwhere(ids==u*n+v)[0]
        X,Y = 35+10*(j+V),90+10*(i+U)
        marked[number] = FONT[glyph(a[Y:Y+10,X:X+10,0]==22)]
    letters += ''.join(marked[t] for t in sorted(marked))
prev = base64.b32decode(letters + '=' * (-len(letters)%8))


def cover_offsets(records):
    random.seed(7)
    d, e = [u['json'] for u in records]
    B = set(it.product(range(9), repeat=2)) - set(map(tuple, d['holes']))
    A = {k: tuple(v) for k, v in d['anchors'].items()}
    D = {}
    for k, p in d['pieces'].items():
        X, Y = A[k]
        D[k] = set()
        for i, j, h in it.product([-1, 1], [-1, 1], [0, 1]):
            for a, b in p:
                t = frozenset(((X + i * (x - a), Y + j * (y - b)) if not h else (X + i * (y - b), Y + j * (x - a)) for x, y in p))
                if t <= B and len(t.intersection(A.values())) == 1:
                    D[k].add(t)

    def solve(d, r):
        if not d:
            return r
        k = min(d, key=lambda k: len(d[k]))
        for t in d[k]:
            s = solve({l: {q for q in v if not q & t} for l, v in d.items() if l != k}, dict(r, **{k: t}))
            if s:
                return s
    s = solve(D, {})
    print('|'.join((k + ':' + ','.join((f'{x}.{y}' for x, y in sorted(s[k], key=lambda t: t[::-1]))) for k in sorted(s))))
    C = e['constraints']
    for _ in range(5000):
        random.shuffle(C)
        P = {C[0][0]: 0}
        while True:
            n = len(P)
            for x, y, z in C:
                if x in P:
                    P.setdefault(y, P[x] + z)
                if y in P:
                    P.setdefault(x, P[y] - z)
            if n == len(P):
                break
        if sum((P[y] - P[x] != z for x, y, z in C)) == 6:
            break
    print(','.join(sorted(P, key=P.get)))


def nonogram_budget(records):
    d, e = [u['json'] for u in records]
    import numpy as np

    def gen(r, n, t):
        if not r:
            if not t:
                yield ('0' * n)
            return
        for w in [r[0]] if r[0] else range(1, t + 1):
            for j in range(n - t - len(r) + 2):
                for s in gen(r[1:], n - j - w - bool(r[1:]), t - w):
                    yield ('0' * j + '1' * w + '0' * bool(r[1:]) + s)
    L = [np.frombuffer(''.join(gen(q['runs'], 24, q['total'])).encode(), np.uint8).reshape(-1, 24) - 48 for q in d['rows'] + d['columns']]

    def solve(L):
        m = np.full((24, 24), 2)
        while True:
            old = m.copy()
            for i, l in enumerate(L):
                v = m[i] if i < 24 else m.T[i - 24]
                l = L[i] = l[((l == v) | (v == 2)).all(1)]
                if not len(l):
                    return
                v[:] = np.where(l.min(0) == l.max(0), l[0], 2)
            if (old == m).all():
                break
        if 2 not in m:
            if m.reshape(2, 12, 2, 12).sum((1, 3)).flatten().tolist() == d['quadrants'] and [m.trace(), m[:, ::-1].trace()] == d['diagonals']:
                return ''.join(map(str, m.flat))
            return
        i = min((i for i, l in enumerate(L) if len(l) > 1), key=lambda i: len(L[i]))
        for l in L[i]:
            a = L.copy()
            a[i] = l[None]
            s = solve(a)
            if s:
                return s
    print(solve(L))
    from functools import lru_cache

    @lru_cache(None)
    def go(i, b):
        if i == len(e['items']):
            return (0, [])
        q = e['items'][i]
        t = tuple((x - y for x, y in zip(b, q['costs'])))
        v, l = go(i + 1, b)
        if min(t) >= 0:
            w, r = go(i + 1, t)
            if w + q['value'] >= v:
                return (w + q['value'], [q['id']] + r)
        return (v, l)
    v, l = go(0, tuple(e['budgets']))
    print(str(v) + '|' + ','.join(l))


def matching_tree(records):
    d, e = [u['json'] for u in records]
    from collections import defaultdict
    from statistics import mode
    L, R, C = d.values()
    v, p = min(((sum((C[i][x] for i, x in enumerate(p))), p) for p in it.permutations(range(9)) if all((R[y].index(i) > R[y].index(p.index(y)) for i, x in enumerate(p) for y in L[i][:L[i].index(x)]))))
    print(v, ','.join(map(str, p)), sep='|')
    A = defaultdict(list)
    B = defaultdict(set)
    for x, y, z in e['replicates']:
        A[x, y].append(z)
    for t, l in A.items():
        B[mode(l)].update(t)
    print(';'.join((str(k) + ':' + ','.join(sorted(B[k])) for k in sorted(B))))


def chronology_landmarks(records):
    d, e = [u['json'] for u in records]
    import zlib, collections

    def go(i, p):
        if any((x in p and y in p and (p.index(x) > p.index(y)) for x, y in d['precedence'])):
            return
        if i == 6:
            t = ','.join(p)
            if zlib.crc32(t.encode()) == d['order_crc32']:
                print(t)
            return
        g = d['groups'][i]
        for q in it.permutations(sorted(g['members'])):
            if sum(((sorted(q).index(x) + 1) * (4 * i + j) for j, x in enumerate(q))) == g['weighted']:
                go(i + 1, p + q)
    go(0, ())
    for a, b, h, k in it.product([-1, 1], [-1, 1], [0, 1], range(2, 6)):
        P = {(a * k * t[h], b * k * t[1 - h]): l for l, *t in e['base']}
        Q = set(map(tuple, e['plate']))
        (u, v), n = collections.Counter(((x - i, y - j) for x, y in Q for i, j in P)).most_common(1)[0]
        if n >= 22:
            print(','.join(sorted((P[x - u, y - v] for x, y in Q if (x - u, y - v) in P))))


def polygon_language(records):
    d, e = [u['json'] for u in records]
    from functools import lru_cache

    @lru_cache(None)
    def dp(i, j):
        if j - i < 2:
            return (0, [])
        w = 0 if j - i == 55 else d['diagonal_cost'][i][j]
        return min(((w + a + b, sorted(l + r + ([(i, j)] if w else []))) for k in range(i + 1, j) for a, l in [dp(i, k)] for b, r in [dp(k, j)]))
    w, l = dp(0, 55)
    print(w, ','.join((f'{x}-{y}' for x, y in l)), sep='|')
    N = {}
    V = {}
    T = {'ak': 'past', 'es': 'future', 'um': 'present'}

    def parse(s):
        for t in s.split():
            if t[-2:] in T:
                v = t
            elif t.startswith('qu'):
                a = t
            else:
                b = t
        return (a, v, b)
    for q in e['examples']:
        a, v, b = parse(q['utterance'])
        g = q['gloss']
        for k, h, r in [(N, a[2:], g[0]), (N, b[2:], g[3]), (V, v[:-2], g[2])]:
            if r != '?':
                assert k.setdefault(h, r) == r

    def noun(t):
        return N.get(t[2:], N.get(t[2:-2] + ('il' if t.endswith('or') else 'or'))) + '-' + ('one' if t.endswith('il') else 'many')
    print('|'.join(('-'.join([noun(a), V[v[:-2]], noun(b), T[v[-2:]]]) for a, v, b in map(parse, e['queries']))))


def shipment_cut(records):
    d, e = [u['json'] for u in records]
    L = [[(sum((x['mass'] for x in t)), [x['id'] for x in t]) for t in it.combinations([x for x in d['items'] if x['class'] == i], n)] for i, n in enumerate(d['class_counts'])]

    def options(l):
        for t in it.product(*l):
            yield (sum((x for x, y in t)), sum([y for x, y in t], []))
    A = dict(options(L[:3]))
    for x, y in options(L[3:]):
        if d['total_mass'] - x in A:
            s = A[d['total_mass'] - x] + y
            if sum((t['flux'] for t in d['items'] if t['id'] in s)) == d['total_flux']:
                print(','.join(sorted(s)))
                break
    Q = [(set(t['vertices']), t['left_count']) for t in e['quotas']]
    w, l = min(((sum((w for x, y, w in e['edges'] if (x in s) != (y in s))), t) for t in it.combinations(range(1, 22), 10) for s in [{0, *t}] if all((len(s & q) == n for q, n in Q))))
    print(w, '0,' + ','.join(map(str, l)), sep='|')


def route_map(records):
    d, e = [u['json'] for u in records]
    G = {x: [] for x in d['nodes']}
    for t in d['edges']:
        G[t[1]].append(t)
    best = (99999,)

    def go(x, T, E, R, C, L, M, V, P):
        nonlocal best
        if C > best[0] or E > 48 or R > 32 or (T > 102):
            return
        if x == 'N48':
            if M == 15 and V:
                best = min(best, (C, T, P, V))
            return
        for i, _, y, w, t, g, r, c, p, h, s in G[x]:
            if x < 'N15' < y or x < 'N32' < y:
                continue
            a = (T - h) % p
            u = T + t + (p - a if a >= s else 0)
            for b in range(1 + int(x >= 'N15' and (not V) and (c == 2))):
                go(y, u, E + g, R + r, C + max(0, w - 17 * b) + 5 * (L != None and L != c), c, M | 1 << c, i if b else V, P + '>' + y)
    go('N00', 0, 0, 0, 0, None, 0, '', 'N00')
    c, t, p, v = best
    print(p, v, c, t, sep='|')
    for q in it.permutations([(1, 0), (0, 1), (-1, 0), (0, -1)]):
        for i, j in it.product(range(27), range(len(e['base']))):
            x, y = (i, j)
            f = 0
            for m, z in zip([None] + e['moves'], e['observations']):
                if m != None:
                    x += q[m][0]
                    y += q[m][1]
                if not (0 <= x < 27 and 0 <= y < len(e['base'])):
                    break
                f += e['base'][y][x] != z
                if f > 7:
                    break
            else:
                print(f'{i},{j}|{x},{y}')


def itinerary_stars(records):
    d, e, g = [u['json'] for u in records]
    from functools import lru_cache

    @lru_cache(None)
    def dp(i, S):
        if not S:
            return (d['costs'][i][14] or 99999, [14])
        return min([(c + w, [j] + t) for j in S if (c := d['costs'][i][j]) and (not any((b == j and a in S for a, b in d['precedence']))) for w, t in [dp(j, S - {j})]], default=(99999, []))
    w, t = dp(0, frozenset(range(1, 14)))
    print(w, ','.join(map(str, [0] + t)), sep='|')
    import numpy as np
    F = np.array([complex(*p) for p in g['fiducials']])
    D = np.array([complex(*p) for p in g['detected_stars']])
    I = np.array([int(t[1:]) for t in g['possible_fiducial_ids']])
    u, v = np.unravel_index(abs(F[:, None] - F).argmax(), (5, 5))

    def fmt(l):
        return ','.join((f'S{i:04}' for i in sorted(l)))
    Z = np.array([complex(x, y) for _, x, y in e['stars']])
    for z in [Z, Z.conj()]:
        for i, j in it.permutations(I, 2):
            a = (F[u] - F[v]) / (z[i] - z[j])
            b = F[u] - a * z[i]
            if not 0.79 < abs(a) < 2.41:
                continue
            r = abs(a * z[I] + b - F[:, None])
            if r.min(1).max() > 9:
                continue
            ids = I[r.argmin(1)]
            X = z[ids]
            Y = F
            for k in range(4):
                a, b = np.linalg.lstsq(np.stack([X, np.ones(len(X))], 1), Y, rcond=None)[0]
                r = abs(a * z + b - D[:, None])
                m = r.min(1) < (6 if not k else 4)
                l = r.argmin(1)[m]
                X = np.r_[z[ids], z[l]]
                Y = np.r_[F, D[m]]
            print(fmt(l), fmt(ids), sep='|')


def clocks_flow(records):
    d, e = [u['json'] for u in records]
    import numpy as np
    from scipy.optimize import linprog
    r = []
    for h, t in d['targets']:
        p = [(x, y) for i, x, y in d['tie_points'] if i == h]
        for q in it.combinations(p, 3):
            a, b, c = map(round, np.polyfit(*zip(*q), 2))
            if sum((a * x * x + b * x + c == y for x, y in p)) > len(p) // 2:
                break
        r.append(next((x for x in range(100000) if a * x * x + b * x + c == t)))
    print(','.join(map(str, r)))
    I, X, Y, C, W = zip(*e['edges'])
    M = np.eye(31)
    z = linprog(W, A_eq=(M[list(X)] - M[list(Y)]).T, b_eq=21 * (M[0] - M[-1]), bounds=[(0, c) for c in C])
    print(round(z.fun), ','.join((f'{i}:{round(x)}' for i, x in zip(I, z.x) if x > 0.5)), sep='|')


def projection_seating(records):
    d, e = [u['json'] for u in records]
    import numpy as np
    from fractions import Fraction
    A = []
    B = []
    for x, y, u, v in d['control']:
        for k, z in enumerate([u, v]):
            z = float(Fraction(z))
            A.append([0] * 3 * k + [x, y, 1] + [0] * 3 * (1 - k) + [-x * z, -y * z])
            B.append(101 * z)
    for t in it.combinations(range(len(A) // 2), 4):
        I = np.ravel([[2 * i, 2 * i + 1] for i in t])
        r = np.linalg.lstsq(np.array(A)[I], np.array(B)[I], rcond=None)[0]
        if sum(abs(A @ r - B) > 1e-06) <= 10:
            break
    p = np.linalg.solve(np.r_[r, 101].reshape(3, 3), [float(Fraction(t)) for t in d['photograph']] + [1])
    print(round(p[0] / p[2]), round(p[1] / p[2]), sep=',')

    def go(P):
        for a, b, k, v in map(dict.values, e['constraints']):
            if a in P and b in P:
                z = abs(P[a] - P[b])
                if not dict(distance=z == v, before=P[a] < P[b], parity=z % 2 == v, gap=z >= v)[k]:
                    return
        if len(P) == 10:
            print(','.join(sorted(P, key=P.get)))
            return
        for i in set(range(10)) - set(P.values()):
            go({**P, e['names'][len(P)]: i})
    go({})


def beacon_clouds(records):
    d, e, g = [u['json'] for u in records]
    import numpy as np, collections

    def fit(X, Y, scales, n):
        for p, s, k in it.product(it.permutations(range(3)), it.product([-1, 1], repeat=3), scales):
            M = np.eye(3, dtype=int)[list(p)] * np.array(s)[:, None] * k
            Z = X @ M.T
            t, c = collections.Counter(map(tuple, Y - Z if n == 10 else (Y[:, None] - Z).reshape(-1, 3))).most_common(1)[0]
            if c == n:
                return (M, np.array(t), p, s)
    F = {'F0': (np.eye(3, dtype=int), 0)}

    def tr(i, x):
        m, t = F[i]
        return m @ x + t
    while len(F) < 5:
        for i, j in it.permutations(e['frames'], 2):
            if i not in F or j in F:
                continue
            l = [(tr(i, t['a_local']), t['b_local']) if t['a'] == i else (tr(i, t['b_local']), t['a_local']) for t in e['ties'] if {t['a'], t['b']} == {i, j}]
            if l:
                Y, X = map(np.array, zip(*l))
                F[j] = fit(X, Y, [1, 2, 3], 10)[:2]
    bad = sorted((h for h, i, j, x, y in map(dict.values, e['ties']) if any(tr(i, x) != tr(j, y))))
    S = d['stations']
    X = np.array([tr(t['frame'], t['local']) for t in S])
    R = np.array([t['squared_range'] for t in S])
    B = (X * X).sum(1) - R
    fmt = lambda t: ','.join(map(str, t))
    for i, *l in it.combinations(range(len(X)), 4):
        v = np.rint(np.linalg.lstsq(2 * (X[l] - X[i]), B[l] - B[i], rcond=None)[0]).astype(int)
        m = ((X - v) ** 2).sum(1) == R
        if m.sum() == 17:
            print(fmt(v), fmt(bad), fmt(sorted((t['id'] for t, b in zip(S, m) if not b))), sep='|')
            break
    L = []
    for t in g['scans']:
        _, u, p, s = fit(np.array(t['points']), np.array(g['global']), [1], 21)
        L.append(t['id'] + ':' + fmt([*p, *s, *u]))
    print(';'.join(sorted(L)))


def accounts_placement(records):
    d, e, g, h = [u['json'] for u in records]
    from collections import defaultdict
    U = lambda l: {t['id']: t for t in l}
    B, R = d.values()
    C = defaultdict(list)
    P = U(g['events'])
    D = {}

    def conv(r, m):
        n, b = e['rates'][r]
        return (2 * n * m + b) // (2 * b)
    for _, t, a, r, u, x, m in map(dict.values, U(e['credits']).values()):
        C[t, a, r, m].append((u, x))
    for l in C.values():
        l.sort(reverse=True)
    for i, t, a, r, u, x, m in sorted(map(dict.values, P.values()), key=lambda l: list(l)[4]):
        n = conv(r, m)
        _, y = C[t, a, r, n].pop()
        D[i] = y
        B[x] -= m
        B[y] += n
    for _, i, m in map(dict.values, U(g['refunds']).values()):
        B[P[i]['source']] += m
        B[D[i]] -= conv(P[i]['rate'], m)
    print(','.join((f'{i}:{R[i] - B[i]}' for i in sorted(B) if R[i] != B[i])))
    _, M, A, W = h.values()
    best = (10 ** 9,)

    def go(p, S, c):
        nonlocal best
        if c >= best[0]:
            return
        if not S:
            best = (c, p)
            return
        i = len(p)
        for j in S:
            if A[i][j] != None:
                go(p + [j], S - {j}, c + A[i][j] + sum((W[i][k] * M[j][x] for k, x in enumerate(p))))
    go([], set(range(11)), 0)
    print(','.join(map(str, best[1])), best[0], sep='|')


def alignment_packing(records):
    d, e = [u['json'] for u in records]
    from functools import lru_cache
    A, B, M, D, I = d.values()

    @lru_cache(None)
    def f(i, j):
        l = []
        if i < len(A):
            c, s = f(i + 1, j)
            l.append((c + D[A[i]], 'D' + s))
        if j < len(B):
            c, s = f(i, j + 1)
            l.append((c + I[B[j]], 'I' + s))
        if i < len(A) and j < len(B):
            c, s = f(i + 1, j + 1)
            l.append((c + M[A[i]][B[j]], 'M' + s))
        return min(l, default=(0, ''))
    print(*f(0, 0), sep='|')
    W, C, Q = e.values()
    L = [[] for _ in W]
    for n in range(1, 7):
        for t in it.combinations(range(15), n):
            if sum((W[i] for i in t)) <= C and (not any((i in t and j in t for i, j in Q))):
                L[t[0]].append((sum((1 << i for i in t)), t))

    @lru_cache(None)
    def g(m):
        if not m:
            return (0, [])
        return min(((n + 1, [t] + l) for b, t in L[(m & -m).bit_length() - 1] if b & m == b for n, l in [g(m ^ b)]))
    n, l = g(32767)
    print(n, ';'.join((','.join(map(str, t)) for t in l)), sep='|')


def clocks_crews(records):
    d, e = [u['json'] for u in records]
    from collections import Counter
    P = {}
    for i, h, t in d['logs']:
        (a, b), _ = Counter(((a, (y - a * x) % 10007) for j, x, y in d['calibration'] if i == j for a in range(2, 8))).most_common(1)[0]
        P[h] = (t - b) * pow(a, -1, 10007) % 10007
    print(','.join(sorted(P, key=P.get)))
    J, C, F, A, T, W, r = e.values()
    L = []
    for k, c in enumerate(C):
        l = []
        for i, j in it.permutations(range(14), 2):
            if not F[k][i] or not F[k][j]:
                continue
            t = c['ready'] + A[k][i]
            m = 0
            for x in [i, j]:
                _, a, b, u, h = J[x].values()
                t = max(t, a)
                if t + u > b:
                    break
                if h:
                    m |= (1 << u) - 1 << t
                t += u + T[i][j]
            else:
                l.append((F[k][i] + F[k][j] + W[i][j] + A[k][i] * r, i, j, 1 << i | 1 << j, m))
        L.append(sorted(l))
    best = (10 ** 8,)

    def go(k, b, m, w, p):
        nonlocal best
        if k == 7:
            best = min(best, (w, p))
            return
        for v, i, j, a, h in L[k]:
            if w + v + sum((t[0][0] for t in L[k + 1:])) > best[0]:
                break
            if not (a & b or h & m):
                go(k + 1, b | a, m | h, w + v, p + f'C{k:02}:J{i:02}>J{j:02}|')
    go(0, 0, 0, 0, '')
    print(best[1] + str(best[0]))


def rays_gates(records):
    a, b, d = [u['json'] for u in records]
    import numpy as np
    I, X, V = map(np.array, zip(*a['rays']))
    for i, j in it.combinations(range(len(I)), 2):
        t = np.linalg.lstsq(np.array([V[i], -V[j]]).T, X[j] - X[i], rcond=None)[0][0]
        p = X[i] + round(t) * V[i]
        m = (np.cross(p - X, V) == 0).all(1) & (((p - X) * V).sum(1) >= 0)
        if m.sum() == 18:
            print(','.join(map(str, p)), ','.join(sorted(I[~m])), sep='|')
            break
    H = {}
    for h in b['gates']:
        H[h['gate']], = [(p, u, s) for p in range(3, 10) for u in range(p) for s in range(1, p) if sum((((t - u) % p < s) != z for t, z in h['observations'])) == h['faults']]
    print(';'.join((k + ':' + ','.join(map(str, H[k])) for k in sorted(H))), end='|')
    for t in d['edges']:
        t[-1:] = H[t[-1]]
    G = {x: [] for x in d['nodes']}
    for t in d['edges']:
        G[t[1]].append(t)
    best = (99999,)

    def go(x, T, E, R, C, L, M, V, P):
        nonlocal best
        if C > best[0] or E > 42 or R > 31 or (T > 100):
            return
        if x == 'N35':
            if M == 15 and V:
                best = min(best, (C, T, P, V))
            return
        for i, _, y, w, t, g, r, c, p, h, s in G[x]:
            if x < 'N11' < y or x < 'N24' < y:
                continue
            a = (T - h) % p
            u = T + t + (p - a if a >= s else 0)
            for b in range(1 + int(x >= 'N11' and (not V) and (c == 1))):
                go(y, u, E + g, R + r, C + max(0, w - 19 * b) + 6 * (L != None and L != c), c, M | 1 << c, i if b else V, P + '>' + y)
    go('N00', 0, 0, 0, 0, None, 0, '', 'N00')
    c, t, p, v = best
    print(p, v, c, t, sep='|')


def aliases_landmarks(records):
    d, e = [u['json'] for u in records]
    import zlib, collections
    L = [[k for k, v in d['locations'] if sum((x != y for x, y in zip(t, v))) == 11] for _, t in d['aliases']]
    for p in it.product(*L):
        if len(p) == len(set(p)):
            print(','.join(p))
    for a, b, h in it.product(range(2, 7), range(2, 7), [0, 1]):
        P = {(a * t[h], b * t[1 - h]): l for l, *t in e['base']}
        Q = set(map(tuple, e['unlabelled']))
        (u, v), n = collections.Counter(((x - i, y - j) for x, y in Q for i, j in P)).most_common(1)[0]
        if n >= 23:
            print(','.join(sorted((P[x - u, y - v] for x, y in Q if (x - u, y - v) in P))))

solvers = [
    cover_offsets,
    nonogram_budget,
    matching_tree,
    chronology_landmarks,
    polygon_language,
    shipment_cut,
    route_map,
    itinerary_stars,
    clocks_flow,
    projection_seating,
    beacon_clouds,
    accounts_placement,
    alignment_packing,
    clocks_crews,
    rays_gates,
    aliases_landmarks,
]

# Only the two printed answers, separated by LF, feed the next record.
j = 8
while j < len(out):
    length = int.from_bytes(out[j:j+4],'big')
    payload = out[j+8:j+8+length]
    kind = out[j+4:j+8]
    j += length+12
    if kind != b'aSTr':
        continue
    n = int.from_bytes(payload[:4],'big')
    stream = hashlib.shake_256(b'BT'+payload[:4]+prev).digest(length-4)
    plain = zlib.decompress(bytes(x^y for x,y in zip(payload[4:],stream))).decode()
    if n == 17:
        print(plain)
        break
    records = []
    for block in plain.split('application/json">')[1:]:
        records.extend(json.loads(block.split('</script>')[0]))
    with contextlib.redirect_stdout(io.StringIO()) as answers:
        solvers[n-1](records)
    prev = answers.getvalue().strip().encode()
    assert prev.count(b'\n') == 1, n
else:
    raise ValueError('Missing terminal record')
