import json, sys, base64, hashlib, zlib, struct, itertools, random, math, io, wave
from collections import Counter, defaultdict
from fractions import Fraction as Fr
from functools import lru_cache
import numpy as np
import cv2
import networkx as nx
from ortools.sat.python import cp_model

sys.setrecursionlimit(100000)
REG = {}


def reg(*names):
    def d(f):
        for n in names:
            REG[n] = f
        return f
    return d


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def J(cs):
    return {o['name']: o['json'] for o in cs['observations'] if 'json' in o}


def J0(cs):
    return cs['observations'][0]['json']


def B64(cs):
    return {o['name']: base64.b64decode(o['base64']) for o in cs['observations'] if 'base64' in o}


def cpsat(m, t=None):
    s = cp_model.CpSolver()
    s.parameters.num_workers = 2
    if t:
        s.parameters.max_time_in_seconds = t
    return s, s.Solve(m)


def gauss(M, p, ncols):
    M = [r[:] for r in M]
    r = 0
    piv = []
    for col in range(ncols):
        pr = next((i for i in range(r, len(M)) if M[i][col] % p), None)
        if pr is None:
            continue
        M[r], M[pr] = M[pr], M[r]
        iv = pow(M[r][col], -1, p)
        M[r] = [v * iv % p for v in M[r]]
        for i in range(len(M)):
            if i != r and M[i][col] % p:
                f = M[i][col]
                M[i] = [(a - f * b) % p for a, b in zip(M[i], M[r])]
        piv.append(col)
        r += 1
    return M, piv


def gsolve(rows, p, n):
    M, piv = gauss(rows, p, n)
    if piv != list(range(n)) or any(any(v % p for v in M[i][n:]) for i in range(n, len(M))):
        return None
    return [M[i][n:] for i in range(n)]


def crt(items):
    x, M = 0, 1
    for r, p in items:
        t = (r - x) * pow(M, -1, p) % p
        x += M * t
        M *= p
    return x


def gf2_solve(rows, nv):
    piv = {}
    for mask, v in rows:
        for b, (pm, pv) in piv.items():
            if mask >> b & 1:
                mask ^= pm
                v ^= pv
        if mask:
            b = mask.bit_length() - 1
            for bb in list(piv):
                if piv[bb][0] >> b & 1:
                    piv[bb] = [piv[bb][0] ^ mask, piv[bb][1] ^ v]
            piv[b] = [mask, v]
        elif v:
            return None
    if len(piv) < nv:
        return 'under'
    return [piv[b][1] for b in range(nv)]


def label_perm(pairs, n, a='canonical', b='exported'):
    votes = [Counter() for _ in range(n)]
    for lab in pairs:
        pos = {v: i for i, v in enumerate(lab[a])}
        for j, v in enumerate(lab[b]):
            if v in pos:
                votes[j][pos[v]] += 1
    return [v.most_common(1)[0][0] for v in votes]


def trilaterate2(R, ok=lambda X, Y: True):
    cands = {}
    for a, b, c in itertools.combinations(R, 3):
        rows = []
        for p, q in ((a, b), (a, c)):
            rows.append((2 * (q[1] - p[1]), 2 * (q[2] - p[2]),
                         p[3] - q[3] + q[1] ** 2 - p[1] ** 2 + q[2] ** 2 - p[2] ** 2))
        (a1, b1, c1), (a2, b2, c2) = rows
        det = a1 * b2 - a2 * b1
        if det == 0:
            continue
        X = Fr(c1 * b2 - c2 * b1, det)
        Y = Fr(a1 * c2 - a2 * c1, det)
        if X.denominator != 1 or Y.denominator != 1:
            continue
        X, Y = int(X), int(Y)
        if not ok(X, Y) or (X - a[1]) ** 2 + (Y - a[2]) ** 2 != a[3] or (X, Y) in cands:
            continue
        cands[(X, Y)] = [r[0] for r in R if (X - r[1]) ** 2 + (Y - r[2]) ** 2 == r[3]]
    return sorted(cands.items(), key=lambda kv: -len(kv[1]))


@reg('Carry Cipher')
def carry(cs):
    o = J0(cs)
    P = 257

    def enc(a, b, S, xs):
        out = []
        for x in xs:
            y = (a * x + b + S) % P
            out.append(y)
            S = (3 * S + 5 * x + y) % P
        return out
    for a in range(1, P):
        for S0 in range(P):
            x, y = o['probes'][0]
            b = (y[0] - a * x[0] - S0) % P
            if b and all(enc(a, b, S0, xs) == ys for xs, ys in o['probes']):
                ai = pow(a, -1, P)
                S = S0
                m = []
                for y in o['target']:
                    x = (y - b - S) * ai % P
                    m.append(x)
                    S = (3 * S + 5 * x + y) % P
                return bytes(m).decode()


def ppm(b):
    i = 0
    toks = []
    while len(toks) < 4:
        while b[i:i + 1].isspace():
            i += 1
        if b[i:i + 1] == b'#':
            while b[i:i + 1] != b'\n':
                i += 1
            continue
        j = i
        while not b[j:j + 1].isspace():
            j += 1
        toks.append(b[i:j])
        i = j
    i += 1
    w, h = int(toks[1]), int(toks[2])
    return np.frombuffer(b[i:i + w * h * 3], np.uint8).reshape(h, w, 3).astype(int)


@reg('Mosaic of Salt: Damaged Tesserae')
def mosaic(cs):
    card = [o['json'] for o in cs['observations'] if o['name'].endswith('.json')][0]
    tiles = {o['name'].split('/')[-1].rsplit('.', 1)[0]: ppm(base64.b64decode(o['base64']))
             for o in cs['observations'] if 'base64' in o}
    N, T, anc = card['size'], card['threshold'], card['anchor']

    def edges(im):
        return [im[0, 1:-1], im[1:-1, -1], im[-1, 1:-1][::-1], im[1:-1, 0][::-1]]
    E = {t: edges(im) for t, im in tiles.items()}

    def ed(t, k, d):
        return E[t][(d - k) % 4]

    def dark(e):
        return (e <= 6).all()

    def dist(a, b):
        return np.abs(a - b[::-1]).sum()
    ids = sorted(tiles)
    sols = []
    grid = [None] * (N * N)
    used = set()

    def ok(t, k, pos):
        r, c = divmod(pos, N)
        for d, cond in enumerate([r == 0, c == N - 1, r == N - 1, c == 0]):
            if cond != dark(ed(t, k, d)):
                return False
        if c > 0:
            lt, lk = grid[pos - 1]
            if dist(ed(lt, lk, 1), ed(t, k, 3)) > T:
                return False
        if r > 0:
            ut, uk = grid[pos - N]
            if dist(ed(ut, uk, 2), ed(t, k, 0)) > T:
                return False
        return True

    def bt(pos):
        if sols:
            return
        if pos == N * N:
            sols.append(list(grid))
            return
        for t in ([anc] if pos == 0 else ids):
            if t in used:
                continue
            for k in range(4):
                if ok(t, k, pos):
                    grid[pos] = (t, k)
                    used.add(t)
                    bt(pos + 1)
                    used.discard(t)
                    grid[pos] = None
    bt(0)
    return ','.join(f'{t}:{k}' for t, k in sols[0])


@reg('Road Time Audit')
def road(cs):
    o = J0(cs)
    E = [tuple(sorted(e)) for e in o['edges']]
    idx = {e: i for i, e in enumerate(E)}
    m = cp_model.CpModel()
    w = [m.NewIntVar(2, 41, '') for _ in E]
    g = []
    for path, tot in o['itineraries']:
        cnt = [0] * len(E)
        for a, b in zip(path, path[1:]):
            cnt[idx[tuple(sorted((a, b)))]] += 1
        b = m.NewBoolVar('')
        g.append(b)
        m.Add(sum(c * w[i] for i, c in enumerate(cnt) if c) == tot).OnlyEnforceIf(b)
    m.Maximize(sum(g))
    s, _ = cpsat(m, 60)
    return ','.join(str(s.Value(x)) for x in w)


@reg('Network Projection')
def netproj(cs):
    o = J0(cs)
    nodes = o['nodes']
    n = len(nodes)
    votes = [Counter() for _ in range(n)]
    for cin, cout in o['label_calibration']:
        pos = {v: i for i, v in enumerate(cin)}
        for j, v in enumerate(cout):
            if v in pos:
                votes[j][pos[v]] += 1
    perm = [v.most_common(1)[0][0] for v in votes]
    A = [[0] * n for _ in range(n)]
    for j in range(n):
        v = perm[j]
        m = cp_model.CpModel()
        x = [m.NewBoolVar('') for _ in range(n)]
        m.Add(x[v] == 0)
        g = []
        for t in o['probe_tests']:
            b = m.NewBoolVar('')
            g.append(b)
            m.Add(sum(p * x[u] for u, p in enumerate(t['probe']) if p) == t['measured'][j]).OnlyEnforceIf(b)
        m.Maximize(sum(g))
        s, _ = cpsat(m)
        for u in range(n):
            A[v][u] = s.Value(x[u])
    ed = sorted(f'{nodes[i]}>{nodes[j]}' for i in range(n) for j in range(i + 1, n) if A[i][j])
    return ','.join(ed) + '|' + ','.join(map(str, perm))


def hamming74(p):
    p = p[:]
    s = (p[0] ^ p[2] ^ p[4] ^ p[6]) | ((p[1] ^ p[2] ^ p[5] ^ p[6]) << 1) | ((p[3] ^ p[4] ^ p[5] ^ p[6]) << 2)
    if s:
        p[s - 1] ^= 1
    return (p[2] << 3) | (p[4] << 2) | (p[5] << 1) | p[6]


@reg('Quiet Carrier: Overlapping Frames')
def dsss(cs):
    ob = {o['name']: o for o in cs['observations']}
    cap = np.frombuffer(base64.b64decode(ob['capture.i16']['base64']), '<i2').astype(float)
    pil = np.frombuffer(base64.b64decode(ob['pilot.i16']['base64']), '<i2')
    R = ob['receiver.json']['json']
    s = np.sign(pil)
    runs = []
    cur = s[0]
    ln = 0
    for v in s:
        if v == cur:
            ln += 1
        else:
            runs.append(ln)
            cur = v
            ln = 1
    base = min(runs)
    P = [i + 1 for i, r in enumerate(runs) if r > base][0]
    NB = len(R['sync']) + R['payload_bytes'] * 2 * 7
    NC = NB * 31
    st = np.array([base * i + i // P for i in range(NC)])
    lnv = np.array([base + (1 if (i + 1) % P == 0 else 0) for i in range(NC)])
    csum = np.concatenate([[0], np.cumsum(cap)])
    sync = np.array([1 if ch == '1' else -1 for ch in R['sync']])
    res = []
    for off in range(R['start_interval'][0], R['start_interval'][1] + 1):
        if off + st[-1] + lnv[-1] > len(cap):
            break
        chips = (csum[off + st + lnv] - csum[off + st]) / lnv
        for code in R['chip_candidates']:
            bits = (chips.reshape(NB, 31) * np.array(code)).sum(1)
            sc = (bits[:16] * sync).sum()
            res.append((abs(sc), off, np.sign(sc), bits))
    res.sort(key=lambda r: -r[0])
    for sc, off, pol, bits in res[:6]:
        b = [1 if v * pol > 0 else 0 for v in bits[16:]]
        K = len(b) // 7
        nib = [hamming74([b[pos * K + k] for pos in range(7)]) for k in range(K)]
        by = bytes((nib[i] << 4) | nib[i + 1] for i in range(0, K, 2))
        if zlib.crc32(by[:32]) == int.from_bytes(by[32:], 'big'):
            return by[:32].decode()


@reg('Factory Interlock')
def jobshop(cs):
    o = J0(cs)
    Jb, M = o['jobs'], o['machines']
    n = len(Jb)

    def step(st, j):
        cnt, jr, mr = st
        k = cnt[j]
        m, d = Jb[j][k]
        e = max(jr[j], mr[m]) + d
        return (cnt[:j] + (k + 1,) + cnt[j + 1:], jr[:j] + (e,) + jr[j + 1:], mr[:m] + (e,) + mr[m + 1:])

    @lru_cache(None)
    def best(st):
        cnt, jr, mr = st
        if all(c == len(Jb[i]) for i, c in enumerate(cnt)):
            return max(jr)
        return min(best(step(st, j)) for j in range(n) if cnt[j] < len(Jb[j]))
    st = ((0,) * n, (0,) * n, (0,) * M)
    opt = best(st)
    seq = []
    while len(seq) < sum(map(len, Jb)):
        for j in range(n):
            if st[0][j] < len(Jb[j]) and best(step(st, j)) == opt:
                seq.append(j)
                st = step(st, j)
                break
    return f'{opt}|' + ','.join(map(str, seq))


@reg('Adjacent Powers')
def adjpow(cs):
    o = J0(cs)
    inv = {a[2]: a[1] for a in o['probes']}
    return ','.join(str(inv[t]) for t in o['target'])


@reg('Mixed Radix')
def mixedradix(cs):
    o = J0(cs)
    B = o['bases']
    n = len(B)

    def dig(v):
        d = []
        for b in B:
            d.append(v % b)
            v //= b
        return d
    D = [dig(v) for v, _ in o['probes']]
    pm = [[i for i in range(n) if all(D[k][i] == e[j] for k, (v, e) in enumerate(o['probes']))][0] for j in range(n)]
    d = [0] * n
    for j, i in enumerate(pm):
        d[i] = o['target'][j]
    v = 0
    for i in reversed(range(n)):
        v = v * B[i] + d[i]
    return str(v)


@reg('Black Pendulum: Phantom Clock')
def pendulum(cs):
    o = J0(cs)
    imp = o['impulses']
    X0, V0 = np.meshgrid(np.arange(o['initial_x_bounds'][0], o['initial_x_bounds'][1] + 1),
                         np.arange(o['initial_v_bounds'][0], o['initial_v_bounds'][1] + 1), indexing='ij')
    X0, V0 = X0.ravel(), V0.ravel()
    out = []
    for d in range(o['divisors'][0], o['divisors'][1] + 1):
        x, v = X0.copy(), V0.copy()
        hist = [x.copy()]
        for t in range(len(imp)):
            v = v + imp[t] - np.floor_divide(x, d)
            x = x + v
            hist.append(x.copy())
        H = np.array(hist)
        for i in np.where(x == o['final_position'])[0]:
            if not (o['final_velocity_bounds'][0] <= v[i] <= o['final_velocity_bounds'][1]):
                continue
            traj = H[:, i]
            for base in (0, 1):
                for k in range(o['clock_shifts'][0], o['clock_shifts'][1] + 1):
                    for g in o['gain_options']:
                        bs = []
                        for r in o['readings']:
                            idx = r['tick'] + k + 1 - base
                            bs.append(r['sensor'] - g * traj[idx] if 0 <= idx < len(traj) else None)
                        cnt = Counter(b for b in bs if b is not None)
                        if not cnt:
                            continue
                        b, c = cnt.most_common(1)[0]
                        if c >= len(o['readings']) - o['corrupt_count'] and o['bias_bounds'][0] <= b <= o['bias_bounds'][1]:
                            bad = sorted(r['tick'] for r, bb in zip(o['readings'], bs) if bb != b)
                            out.append((int(X0[i]), int(V0[i]), d, int(v[i]), k, g, int(b), bad))
    r = [r for r in out if len(r[-1]) == o['corrupt_count']][0]
    return ','.join(map(str, r[:7])) + '|' + ','.join(map(str, r[7]))


@reg('State Echo')
def mealy(cs):
    ob = J(cs)
    T, R = ob['compound-traces.json'], ob['recording.json']
    S, A = T['states'], T['input_symbols']
    si = {s: i for i, s in enumerate(S)}
    n = len(S)
    O = [[Counter() for _ in A] for _ in S]
    for t in T['traces']:
        O[si[t['start']]][A.index(t['inputs'][0])][t['outputs'][0]] += 1
    O = [[O[s][a].most_common(1)[0][0] for a in range(len(A))] for s in range(n)]
    m = cp_model.CpModel()
    D = [[[m.NewBoolVar('') for _ in S] for _ in A] for _ in S]
    for s in range(n):
        for a in range(len(A)):
            m.AddExactlyOne(D[s][a])
    pen = []
    for t in T['traces']:
        L = len(t['inputs'])
        st = [[m.NewBoolVar('') for _ in S] for _ in range(L + 1)]
        for row in st:
            m.AddExactlyOne(row)
        m.Add(st[0][si[t['start']]] == 1)
        m.Add(st[L][si[t['end']]] == 1)
        for i, ch in enumerate(t['inputs']):
            a = A.index(ch)
            for s in range(n):
                for u in range(n):
                    m.AddBoolOr([st[i][s].Not(), D[s][a][u].Not(), st[i + 1][u]])
            for s in range(n):
                if O[s][a] != t['outputs'][i]:
                    pen.append(st[i][s])
    m.Minimize(sum(pen))
    sv, _ = cpsat(m, 120)
    d = [[next(u for u in range(n) if sv.Value(D[s][a][u])) for a in range(len(A))] for s in range(n)]
    s = si[R['initial']]
    inp = ''
    for b in R['encoded']:
        a = O[s].index(b)
        inp += A[a]
        s = d[s][a]
    tab = '\n'.join(f'{S[s]},{A[a]},{O[s][a]},{S[d[s][a]]}' for s in range(n) for a in range(len(A)))
    return inp + '|' + hashlib.sha256(tab.encode()).hexdigest()


@reg('Sealed Cargo')
def cargo(cs):
    o = J0(cs)
    W, C = o['weights'], o['capacity']
    n = len(W)
    inc = set(map(tuple, map(sorted, o['incompatibilities'])))

    def parts(K):
        res = []
        bins = []

        def dfs(i):
            if i == n:
                res.append(sorted(sorted(b) for b in bins))
                return
            for b in bins:
                if sum(W[j] for j in b) + W[i] <= C and all(tuple(sorted((i, j))) not in inc for j in b):
                    b.append(i)
                    dfs(i + 1)
                    b.pop()
            if len(bins) < K:
                bins.append([i])
                dfs(i + 1)
                bins.pop()
        dfs(0)
        return res
    for K in range(1, n + 1):
        r = parts(K)
        if r:
            break
    return f'{K}|' + ';'.join(','.join(map(str, c)) for c in min(r))


def timetable(o, gate_of):
    N = o['nodes']
    ni = {v: i for i, v in enumerate(N)}
    E = o['edges']
    cols = sorted(set(e[7] for e in E))
    full = sum(1 << c for c in cols)
    cp1, cp2 = ni[o['checkpoints'][0]], ni[o['checkpoints'][1]]
    out = defaultdict(list)
    for e in E:
        out[ni[e[1]]].append(e)
    start, goal = 0, len(N) - 1
    frontier = defaultdict(dict)
    frontier[start][(start, 0, 0, 0, -1, 0, 1 if start == cp1 else 0, 0)] = (0, (start,), '')
    res = []
    for u in range(len(N)):
        for s, (cost, seq, vid) in frontier[u].items():
            node, t, en, ri, lc, mask, stage, vu = s
            if node == goal and stage == 2 and vu and mask == full:
                res.append((cost, t, seq, vid))
            for e in out[u]:
                eid, _, dst, toll, dur, ene, rk, col = e[:8]
                per, ph, span = gate_of(e)
                v = ni[dst]
                ne, nr = en + ene, ri + rk
                if ne > o['energy'] or nr > o['risk']:
                    continue
                d = t
                while (d - ph) % per >= span:
                    d += 1
                arr = d + dur
                if arr > o['deadline']:
                    continue
                fee = o['change_fee'] if lc != -1 and lc != col else 0
                nst = stage
                if stage == 0 and v == cp1:
                    nst = 1
                elif stage == 1 and v == cp2:
                    nst = 2
                opts = [(toll, vu, vid)]
                if stage >= 1 and not vu and col == o['permit_color']:
                    opts.append((max(0, toll - o['permit_discount']), 1, eid))
                for tl, nvu, nvid in opts:
                    ns = (v, arr, ne, nr, col, mask | (1 << col), nst, nvu)
                    val = (cost + fee + tl, seq + (v,), nvid)
                    if ns not in frontier[v] or val < frontier[v][ns]:
                        frontier[v][ns] = val
    res.sort()
    c, t, seq, vid = res[0]
    return '>'.join(N[i] for i in seq) + f'|{vid}|{c}|{t}'


@reg('Violet Transit: Curfew Network')
def transit(cs):
    return timetable(J0(cs), lambda e: (e[8], e[9], e[10]))


@reg('Walking Survey')
def walk(cs):
    o = J0(cs)
    B = o['base']
    H, W = len(B), len(B[0])
    dirs = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    maps = []
    for r in range(4):
        for f in (0, 1):
            maps.append([((-1 if f else 1) * dirs[(s + r) % 4][0], dirs[(s + r) % 4][1]) for s in range(4)])
    sols = set()
    for m in maps:
        for y0 in range(H):
            for x0 in range(W):
                x, y = x0, y0
                bad = int(B[y][x] != o['observations'][0])
                ok = True
                for i, mv in enumerate(o['moves']):
                    x += m[mv][0]
                    y += m[mv][1]
                    if not (0 <= x < W and 0 <= y < H):
                        ok = False
                        break
                    bad += B[y][x] != o['observations'][i + 1]
                    if bad > 7:
                        ok = False
                        break
                if ok and bad == 7:
                    sols.add((x0, y0, x, y))
    for s in sols:
        for a in (f'{s[0]},{s[1]}|{s[2]},{s[3]}', f'{s[1]},{s[0]}|{s[3]},{s[2]}'):
            if sha(a) == o['answer_sha256']:
                return a


@reg('Differential Stream')
def diffstream(cs):
    frames = []
    for x in cs['observations']:
        if 'base64' not in x:
            continue
        b = base64.b64decode(x['base64'])
        seq, par, ln, crc = struct.unpack('>HIHI', b[:12])
        pl = b[12:]
        if len(pl) != ln:
            continue
        K = (par ^ (seq * 41)) & 255
        p = bytearray()
        prev = 0
        for s in pl:
            v = s ^ prev ^ K
            p.append(v)
            prev = v
        if zlib.crc32(p) == crc:
            frames.append((seq, par, crc, bytes(p)))
    frames.sort()
    out = b''
    used = set()
    for f in frames:
        if f[0] not in used:
            out += f[3]
            used.add(f[0])
    return out[256:304].decode()


@reg('Residue Chronicle')
def residue(cs):
    ob = J(cs)
    cap, cal = ob['captures.json'], ob['channel-calibration.json']
    R = {}
    for ch in cal['channels']:
        p = ch['modulus']
        vote = Counter()
        for (x1, y1), (x2, y2) in itertools.combinations(ch['test_vectors'], 2):
            dx = (x1 - x2) % p
            if dx == 0:
                continue
            g = (y1 - y2) * pow(dx, -1, p) % p
            b = (y1 - g * x1) % p
            if g and b:
                vote[(g, b)] += 1
        (g, b), _ = vote.most_common(1)[0]
        R[ch['channel']] = (p, g, b)
    caps = {r['channel']: r['captured'] for r in cap['records']}
    R = {k: ((caps[k] - b) * pow(g, -1, p) % p, p) for k, (p, g, b) in R.items()}
    ks = sorted(R)
    for bad in itertools.combinations(ks, cap['faults']):
        x = crt([R[k] for k in ks if k not in bad])
        if x < 2 ** cap['bit_limit'] and hashlib.sha256(x.to_bytes(19, 'big')).hexdigest() == cap['sha256']:
            return f'{x}|' + ','.join(bad)


@reg('Interference Spectrum')
def coloring(cs):
    o = J0(cs)
    C = o['costs']
    n, K = len(C), len(C[0])

    def build(fix):
        m = cp_model.CpModel()
        x = [[m.NewBoolVar('') for _ in range(K)] for _ in range(n)]
        for r in x:
            m.AddExactlyOne(r)
        for a, b in o['edges']:
            for k in range(K):
                m.AddBoolOr([x[a][k].Not(), x[b][k].Not()])
        for i, k in fix.items():
            m.Add(x[i][k] == 1)
        m.Minimize(sum(C[i][k] * x[i][k] for i in range(n) for k in range(K)))
        s, r = cpsat(m)
        return s.ObjectiveValue() if r == cp_model.OPTIMAL else None
    opt = build({})
    fix = {}
    for i in range(n):
        for k in range(K):
            if build({**fix, i: k}) == opt:
                fix[i] = k
                break
    return f'{int(opt)}|' + ''.join(str(fix[i]) for i in range(n))


@reg('Glass Orchard: False Plates')
def glass(cs):
    ob = {o['name']: o for o in cs['observations']}
    card = ob['plate-card.json']['json']
    FB = card['frame_bytes']

    def bmp(n):
        return cv2.imdecode(np.frombuffer(base64.b64decode(ob[n]['base64']), np.uint8), cv2.IMREAD_UNCHANGED).astype(int)
    frames = []
    for p in range(4):
        R, X = bmp(f'plate-{p}-reference.bmp'), bmp(f'plate-{p}-exposed.bmp')
        H, W = R.shape[:2]
        pts = [list(zip(*np.where((R == f).all(axis=2))[::-1])) for f in card['fiducial_bgr']]
        for o, a, b in itertools.product(*pts):
            u = (a[0] - o[0], a[1] - o[1])
            v = (b[0] - o[0], b[1] - o[1])
            if u[0] * v[0] + u[1] * v[1] != 0 or u[0] ** 2 + u[1] ** 2 != v[0] ** 2 + v[1] ** 2 or u == (0, 0):
                continue
            if not ((u[0] == 0 or u[1] == 0) and (v[0] == 0 or v[1] == 0)):
                continue
            cells = [(o[0] + x * u[0] + y * v[0], o[1] + x * u[1] + y * v[1]) for y in range(16) for x in range(16)]
            if not all(0 <= cx < W and 0 <= cy < H for cx, cy in cells):
                continue
            for c in range(3):
                bits = []
                for y in range(1, 16):
                    for x in range(1, 16):
                        cx, cy = o[0] + x * u[0] + y * v[0], o[1] + x * u[1] + y * v[1]
                        ch = (x + 2 * y + c) % 3
                        bits.append((X[cy, cx, ch] ^ R[cy, cx, ch]) & 1)
                by = bytes(int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, FB * 8, 8))
                if zlib.crc32(by[:22]) == int.from_bytes(by[22:26], 'big'):
                    frames.append(by)
    parts = {}
    for f in frames:
        parts.setdefault(f[0], []).append(f[2:22].decode())
    for combo in itertools.product(*[parts[i] for i in sorted(parts)]):
        m = ''.join(combo)
        if zlib.crc32(m.encode()) == card['combined_crc32']:
            return m


@reg('Weighted Syntax')
def cky(cs):
    o = J0(cs)
    T, S = o['terminals'], o['symbols']
    n = len(T)
    best = {}
    for i, t in enumerate(T):
        for A in S:
            best[(i, i + 1, A)] = (o['leaf_costs'][A][t], f'{A}({t})')
    for L in range(2, n + 1):
        for i in range(n - L + 1):
            j = i + L
            for P, Lf, Rt, c in o['rules']:
                for k in range(i + 1, j):
                    a, b = best.get((i, k, Lf)), best.get((k, j, Rt))
                    if a and b:
                        v = (a[0] + b[0] + c, f'{P}({a[1]},{b[1]})')
                        if (i, j, P) not in best or v < best[(i, j, P)]:
                            best[(i, j, P)] = v
    r = best[(0, n, o['root'])]
    return f'{r[0]}|{r[1]}'


@reg('Numbered Shares')
def shares(cs):
    o = J0(cs)
    p = o['p']
    pts = []
    for a, b, y in o['shares']:
        xs = [x for x in range(1, 101) if (x * x + 17 * x + 9) % p == a and (x ** 3 + 3 * x) % p == b]
        pts.append((xs[0], y))
    rnd = random.Random(1)
    while True:
        S = rnd.sample(pts, 12)
        co = gsolve([[pow(x, j, p) for j in range(12)] + [y] for x, y in S], p, 12)
        if co is None:
            continue
        co = [c[0] for c in co]
        good = sum(sum(c * pow(x, j, p) for j, c in enumerate(co)) % p == y for x, y in pts)
        if good >= len(pts) - 9:
            return ','.join(map(str, co))


@reg('Two Half-Rounds')
def halfrounds(cs):
    o = J0(cs)
    for hi in (True, False):
        sp = (lambda v: (v >> 4, v & 15)) if hi else (lambda v: (v & 15, v >> 4))
        jn = (lambda L, R: (L << 4) | R) if hi else (lambda L, R: (R << 4) | L)
        F, G = {}, {}
        ok = True
        for i, oo in o['probes']:
            L, R = sp(i)
            L2, R2 = sp(oo)
            for D, k, v in ((G, L2, R ^ R2), (F, R, L ^ L2)):
                if D.setdefault(k, v) != v:
                    ok = False
        if not ok or len(F) < 16 or len(G) < 16:
            continue
        m = []
        for t in o['target']:
            L2, R2 = sp(t)
            R = R2 ^ G[L2]
            m.append(jn(L2 ^ F[R], R))
        s = bytes(m).decode('latin1')
        if sha(s) == o['answer_sha256']:
            return s


@reg('Prism Matrix')
def prism(cs):
    ob = J(cs)
    C, Q = ob['calibration.json'], ob['capture.json']
    p = C['modulus']
    n = 6
    perm = label_perm(C['channel_labels'], n)

    def canon(e):
        y = [0] * n
        for j, v in enumerate(e):
            y[perm[j]] = v
        return y
    S = C['samples']
    rnd = random.Random(0)
    best = None
    for _ in range(3000):
        M = gsolve([s['stimulus'] + [1] + canon(s['exported']) for s in rnd.sample(S, 7)], p, 7)
        if M is None:
            continue
        W = [[M[i][k] for i in range(7)] for k in range(n)]

        def f(x):
            return [(sum(W[k][i] * x[i] for i in range(6)) + W[k][6]) % p for k in range(n)]
        inl = [s['id'] for s in S if f(s['stimulus']) == canon(s['exported'])]
        if best is None or len(inl) > len(best[0]):
            best = (inl, W)
        if len(inl) == len(S) - C['sample_faults']:
            break
    inl, W = best
    bad = sorted(s['id'] for s in S if s['id'] not in inl)
    A = [row[:6] for row in W]
    b = [row[6] for row in W]
    Ainv = [r for r in gsolve([A[k] + [int(k == j) for j in range(n)] for k in range(n)], p, 6)]
    prev = Q['initial_feedback']
    pt = []
    for blk in Q['blocks']:
        y = canon(blk)
        z = [sum(Ainv[k][i] * (y[i] - b[i]) for i in range(n)) % p for k in range(n)]
        pt += [(z[k] - prev[k]) % p for k in range(n)]
        prev = y
    return ''.join(Q['alphabet'][v] for v in pt) + '|' + ','.join(bad)


@reg('Orphan Recurrence')
def recurrence(cs):
    o = J0(cs)
    p = o['p']
    K = 9
    fits = []
    for aff in (0, 1):
        for s in o['probes']:
            rows = [[s[n - i] for i in range(1, K + 1)] + ([1] if aff else []) + [s[n]] for n in range(K, len(s))]
            c = gsolve(rows, p, K + aff)
            if c:
                c = [v[0] for v in c]
                cnt = sum(all((sum(c[i - 1] * t[n - i] for i in range(1, K + 1)) + (c[K] if aff else 0)) % p == t[n]
                              for n in range(K, len(t))) for t in o['probes'])
                fits.append((cnt, aff, c))
                break
    cnt, aff, c = max(fits)
    x = list(o['terminal'])
    d = c[K] if aff else 0
    inv = pow(c[K - 1], -1, p)
    while len(x) < 120:
        x.insert(0, (x[K - 1] - d - sum(c[i - 1] * x[K - 1 - i] for i in range(1, K))) * inv % p)
    for cand in (x[:9], o['terminal'][:9]):
        s = ','.join(map(str, cand))
        if sha(s) == o['answer_sha256']:
            return s


@reg('Matching Vault')
def vault(cs):
    ob = J(cs)
    Lr = ob['left-register.json']['records']
    Rr = ob['right-register.json']
    cal = Rr['calibration']
    n = 5
    T = []
    for j in range(n):
        best = None
        for i in range(n):
            for s in (1, -1):
                off, c = Counter(r[j] - s * l[i] for l, r in cal).most_common(1)[0]
                if best is None or c > best[0]:
                    best = (c, i, s, off)
        T.append(best)
    pairs = []
    for L in Lr:
        m = [R['id'] for R in Rr['records']
             if sum(R['signature'][j] == s * L['signature'][i] + off for j, (c, i, s, off) in enumerate(T)) >= n - 1]
        pairs.append((L['id'], m))
    return ','.join(f'{a}:{b[0]}' for a, b in sorted(pairs))


@reg('Oblique Datum')
def oblique(cs):
    o = J0(cs)
    frames = {}
    for cid, f, lx, ly, gx, gy in o['calibration']:
        frames.setdefault(f, []).append((cid, lx, ly, gx, gy))

    def solve3(pts):
        M = [[Fr(lx), Fr(ly), Fr(1), Fr(gx), Fr(gy)] for _, lx, ly, gx, gy in pts]
        for i in range(3):
            pr = next((r for r in range(i, 3) if M[r][i] != 0), None)
            if pr is None:
                return None
            M[i], M[pr] = M[pr], M[i]
            M[i] = [v / M[i][i] for v in M[i]]
            for r in range(3):
                if r != i:
                    f = M[r][i]
                    M[r] = [a - f * b for a, b in zip(M[r], M[i])]
        co = [[M[i][3] for i in range(3)], [M[i][4] for i in range(3)]]
        if any(v.denominator != 1 for row in co for v in row):
            return None
        return [[int(v) for v in row] for row in co]
    maps = {}
    badcal = []
    for f, pts in frames.items():
        best = None
        for tri in itertools.combinations(pts, 3):
            co = solve3(tri)
            if not co:
                continue
            inl = [p for p in pts if co[0][0] * p[1] + co[0][1] * p[2] + co[0][2] == p[3]
                   and co[1][0] * p[1] + co[1][1] * p[2] + co[1][2] == p[4]]
            if best is None or len(inl) > len(best[1]):
                best = (co, inl)
            if len(inl) == 13:
                break
        co, inl = best
        maps[f] = co
        ids = {p[0] for p in inl}
        badcal += [p[0] for p in pts if p[0] not in ids]
    R = [(rid, co[0][0] * lx + co[0][1] * ly + co[0][2], co[1][0] * lx + co[1][1] * ly + co[1][2], d)
         for rid, f, lx, ly, d in o['ranges'] for co in [maps[f]]]
    (X, Y), tr = trilaterate2(R)[0]
    return f'{X},{Y}|' + ','.join(sorted(badcal)) + '|' + ','.join(sorted(r[0] for r in R if r[0] not in tr))


@reg('Projection Calc')
def projection(cs):
    o = J0(cs)
    W, H = o['width'], o['height']
    m = cp_model.CpModel()
    x = [m.NewIntVar(0, o['max_cell'], '') for _ in range(W * H)]
    for r in range(H):
        m.Add(sum(x[r * W:(r + 1) * W]) == o['row_totals'][r])
    for c in range(W):
        m.Add(sum(x[c::W]) == o['column_totals'][c])
    g = []
    for ms in o['measurements']:
        b = m.NewBoolVar('')
        g.append(b)
        m.Add(sum(k * x[i] for i, k in enumerate(ms['mask']) if k) == ms['reading']).OnlyEnforceIf(b)
    m.Add(sum(g) == len(g) - o.get('damaged', o.get('faults', 7)))
    s, _ = cpsat(m)
    bad = [ms['id'] for ms, b in zip(o['measurements'], g) if not s.Value(b)]
    return ''.join(str(s.Value(t)) for t in x) + '|' + ','.join(sorted(bad))


@reg('Sequence Alignment')
def alignment(cs):
    o = J0(cs)
    A, B = o['first'], o['second']
    S, Dl, In = o['substitution'], o['deletion'], o['insertion']
    n, m = len(A), len(B)
    best = [[None] * (m + 1) for _ in range(n + 1)]
    best[n][m] = (0, '')
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            c = []
            if i < n:
                c.append((Dl[A[i]] + best[i + 1][j][0], 'D' + best[i + 1][j][1]))
            if j < m:
                c.append((In[B[j]] + best[i][j + 1][0], 'I' + best[i][j + 1][1]))
            if i < n and j < m:
                c.append((S[A[i]][B[j]] + best[i + 1][j + 1][0], 'M' + best[i + 1][j + 1][1]))
            best[i][j] = min(c)
    return f'{best[0][0][0]}|{best[0][0][1]}'


@reg('Unglossed Register')
def lexicon(cs):
    ob = J(cs)
    L = ob['compound-lexicon.json']
    Lo, Hi, SY = L['minimum_lexeme_length'], L['maximum_lexeme_length'], L['symbols']
    m = cp_model.CpModel()
    y = {}

    def Y(s, t):
        if (s, t) not in y:
            y[(s, t)] = m.NewBoolVar('')
        return y[(s, t)]
    for ex in L['examples']:
        g, e = ex['gloss'], ex['encoded']
        opts = []

        def rec(i, pos, parts):
            if i == len(g):
                if pos == len(e):
                    opts.append(parts)
                return
            for k in range(Lo, Hi + 1):
                if pos + k <= len(e):
                    rec(i + 1, pos + k, parts + [(g[i], e[pos:pos + k])])
        rec(0, 0, [])
        bs = []
        for parts in opts:
            b = m.NewBoolVar('')
            bs.append(b)
            for s, t in parts:
                m.AddImplication(b, Y(s, t))
        m.AddExactlyOne(bs)
    for s in SY:
        v = [b for (ss, t), b in y.items() if ss == s]
        if v:
            m.AddExactlyOne(v)
    items = list(y.items())
    for (s1, t1), b1 in items:
        for (s2, t2), b2 in items:
            if s1 < s2 and (t1.startswith(t2) or t2.startswith(t1)):
                m.AddBoolOr([b1.Not(), b2.Not()])
    sv, _ = cpsat(m)
    D = {s: t for (s, t), b in y.items() if sv.Value(b)}
    inv = {t: s for s, t in D.items()}
    e = ob['long-inscription.json']['encoded']
    out = ''
    i = 0
    while i < len(e):
        for k in range(Lo, Hi + 1):
            if e[i:i + k] in inv:
                out += inv[e[i:i + k]]
                i += k
                break
    return out + '|' + ','.join(D[s] for s in SY)


def wavload(b):
    w = wave.open(io.BytesIO(b))
    fr, ch = w.getframerate(), w.getnchannels()
    return fr, np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, ch).astype(float)


def tonepower(seg, f, fr):
    t = np.arange(len(seg))
    return np.abs(np.exp(-2j * np.pi * np.outer(np.atleast_1d(f), t) / fr) @ seg)


@reg('Phantom Choir: Detuned Pilot')
def choir(cs):
    ob = {o['name']: o for o in cs['observations']}
    card = ob['receiver-card.json']['json']
    fr, a = wavload(base64.b64decode(ob['pilot.wav']['base64']))
    d = a[:, 0] - a[:, 1]
    idx = np.where(np.abs(d) > 0)[0]
    gaps = np.where(np.diff(idx) > 1)[0]
    b1 = idx[gaps[0]] - idx[0] + 1
    F = Fr(int(b1), card['nominal_pilot_samples'][0])
    durs = [int(n * F) for n in card['nominal_pilot_samples']]
    fr, a = wavload(base64.b64decode(ob['receiver.wav']['base64']))
    x = a[:, 0] - a[:, 1]
    lows = [f / float(F) for f in card['low_nominal_hz']]
    highs = [f / float(F) for f in card['high_nominal_hz']]
    AL = card['alphabet']
    NS = 6 + card['payload_symbols'] + 7

    def decode(start, first, nsym):
        pos = start
        out = []
        sc = 0
        for k in range(nsym):
            L = durs[(first + k) % 2]
            seg = x[pos:pos + L]
            if len(seg) < L:
                return None, 0
            pl, ph = tonepower(seg, lows, fr), tonepower(seg, highs, fr)
            out.append(AL[int(np.argmax(pl)) * 8 + int(np.argmax(ph))])
            sc += pl.max() + ph.max()
            pos += L
        return ''.join(out), sc
    best = []
    for first in (0, 1):
        for st in range(card['start_interval'][0], card['start_interval'][1] + 1, 4):
            s, sc = decode(st, first, 6)
            if s:
                best.append((s == card['sync'], sc, st, first))
    best.sort(reverse=True)
    cands = []
    for _, _, st0, first in best[:3]:
        for st in range(st0 - 4, st0 + 5):
            s, sc = decode(st, first, NS)
            if s and s[:6] == card['sync']:
                cands.append((sc, st, first, s))
    cands.sort(reverse=True)
    for sc, st, first, s in cands:
        msg = s[6:6 + card['payload_symbols']]
        c = 0
        for ch in s[6 + card['payload_symbols']:NS]:
            c = c * 32 + AL.index(ch)
        if zlib.crc32(msg.encode()) == c:
            return msg


@reg('Sable Grammar: Fractured Dialects')
def sable(cs):
    o = J0(cs)
    TS = {'ak': 'past', 'um': 'present', 'es': 'future'}

    def parse(u):
        w = u.split()
        return w, [i for i, x in enumerate(w) if not (x.startswith('qu') or x.startswith('za'))]
    noun, verb = defaultdict(Counter), defaultdict(Counter)
    for e in o['examples']:
        w, vp = parse(e['utterance'])
        g = e['gloss']
        if len(vp) != 1:
            continue
        v = w[vp[0]]
        if TS.get(v[-2:]) != g[5]:
            continue
        others = [x for i, x in enumerate(w) if i != vp[0]]
        S = [x for x in others if x.startswith('qu')]
        O = [x for x in others if x.startswith('za')]
        if len(S) != 1 or len(O) != 1:
            continue
        if g[0] != '?':
            noun[S[0][2:]][(g[0], g[1])] += 1
        if g[3] != '?':
            noun[O[0][2:]][(g[3], g[4])] += 1
        if g[2] != '?':
            verb[v[:-2]][g[2]] += 1
    N = {k: v.most_common(1)[0][0] for k, v in noun.items()}
    V = {k: v.most_common(1)[0][0] for k, v in verb.items()}
    out = []
    for q in o['queries']:
        w, vp = parse(q)
        v = w[vp[0]]
        others = [x for i, x in enumerate(w) if i != vp[0]]
        s = N[[x for x in others if x.startswith('qu')][0][2:]]
        ob = N[[x for x in others if x.startswith('za')][0][2:]]
        out.append('-'.join([s[0], s[1], V[v[:-2]], ob[0], ob[1], TS[v[-2:]]]).lower())
    return '|'.join(out)


@reg('Twofold Inventory')
def inventory(cs):
    o = J0(cs)
    cls = {}
    for it in o['items']:
        cls.setdefault(it['class'], []).append(it)

    def combos(cl):
        res = [((0, 0), [])]
        for c in cl:
            new = []
            for comb in itertools.combinations(cls[c], o['class_counts'][c]):
                new.append(((sum(i['mass'] for i in comb), sum(i['flux'] for i in comb)), [i['id'] for i in comb]))
            res = [((a[0] + b[0][0], a[1] + b[0][1]), x + b[1]) for (a, x) in res for b in new]
        return res
    B = {}
    for k, ids in combos([3, 4]):
        B.setdefault(k, []).append(ids)
    for (m, f), ids in combos([0, 1, 2]):
        for j in B.get((o['total_mass'] - m, o['total_flux'] - f), []):
            return ','.join(sorted(ids + j))


@reg('Rotated Bit Bus')
def bitbus(cs):
    o = J0(cs)
    P = o['probes']
    pi, mk = [], []
    for j in range(32):
        best = max((max(s := sum(((oo >> j) ^ (ii >> i)) & 1 for ii, oo in P), 64 - s), i, int(s > 32)) for i in range(32))
        pi.append(best[1])
        mk.append(best[2])
    msg = b''
    for t in o['target']:
        v = 0
        for j in range(32):
            v |= (((t >> j) & 1) ^ mk[j]) << pi[j]
        msg += v.to_bytes(4, 'little')
    return msg.decode()


@reg('Causal Order')
def causal(cs):
    o = J0(cs)
    E = o['events']
    n = len(E)
    m = cp_model.CpModel()
    x = {e: m.NewIntVar(0, n - 1, e) for e in E}
    m.AddAllDifferent(list(x.values()))
    for a, b in o['precedence']:
        m.Add(x[a] < x[b])
    for g in o['groups']:
        mem = g['members']
        rk = {e: i + 1 for i, e in enumerate(sorted(mem))}
        m.Add(sum(x[e] for e in mem) == g['slot_sum'])
        m.Add(sum(rk[e] * x[e] for e in mem) == g['weighted'])

    class CB(cp_model.CpSolverSolutionCallback):
        def __init__(s):
            super().__init__()
            s.sols = []

        def on_solution_callback(s):
            st = ','.join(sorted(E, key=lambda e: s.Value(x[e])))
            if zlib.crc32(st.encode()) == o['order_crc32']:
                s.sols.append(st)
    sv = cp_model.CpSolver()
    sv.parameters.enumerate_all_solutions = True
    cb = CB()
    sv.Solve(m, cb)
    return cb.sols[0]


@reg('Reordered Alphabet')
def b32alpha(cs):
    card, recs = cs['observations'][0]['json'], cs['observations'][1]['json']
    mp = {}
    for ex in card['examples']:
        std = base64.b32encode(bytes.fromhex(ex['raw'])).decode().rstrip('=')
        for a, b in zip(ex['encoded'], std):
            mp[a] = b
    good = {r['order']: r['content'] for r in recs if zlib.crc32(r['content'].encode()) == r['crc32']}
    t = ''.join(mp[ch] for ch in ''.join(good[k] for k in sorted(good)))
    t += '=' * (-len(t) % 8)
    return base64.b32decode(t)[256:304].decode()


@reg('Reservoir Relay')
def mcf(cs):
    o = J0(cs)
    G = nx.DiGraph()
    n = o['nodes']
    for eid, a, b, cap, cost in o['edges']:
        G.add_edge(a, b, capacity=cap, weight=cost, id=eid)
    amt = [v for k, v in o.items() if k not in ('edges', 'nodes')][0]
    G.nodes[0]['demand'] = -amt
    G.nodes[n - 1]['demand'] = amt
    F = nx.min_cost_flow(G)
    fl = sorted((G[a][b]['id'], F[a][b]) for a in F for b in F[a] if F[a][b] > 0)
    return f'{nx.cost_of_flow(G, F)}|' + ','.join(f'{i}:{v}' for i, v in fl)


@reg('Signed Road Register')
def signedroad(cs):
    o = J0(cs)
    S = sorted({x for a, b, _ in o['constraints'] for x in (a, b)})
    m = cp_model.CpModel()
    x = {s: m.NewIntVar(-100000, 100000, s) for s in S}
    g = []
    for a, b, d in o['constraints']:
        t = m.NewBoolVar('')
        g.append(t)
        m.Add(x[b] - x[a] == d).OnlyEnforceIf(t)
    m.Add(sum(g) == len(g) - 6)
    m.Add(x[S[0]] == 0)
    sv, _ = cpsat(m)
    pos = {s: sv.Value(x[s]) for s in S}
    for sign in (1, -1):
        a = ','.join(sorted(S, key=lambda s: sign * pos[s]))
        if sha(a) == o['answer_sha256']:
            return a


@reg('Phase Mesh')
def phasemesh(cs):
    o = J0(cs)
    p = o['modulus']
    N = o['nodes']
    ix = {v: i for i, v in enumerate(N)}
    n = len(N)
    D = {}
    for r in o['readings']:
        a, b = ix[r['a']], ix[r['b']]
        D[(a, b)] = r['delta']
        D[(b, a)] = (-r['delta']) % p
    ph = [0] * n
    for it in range(5):
        new = []
        for u in range(n):
            cnt = Counter()
            for w in range(n):
                if it == 0:
                    if w == 0 and u != 0:
                        cnt[D[(0, u)]] += 1
                    elif w != u and w != 0 and u != 0:
                        cnt[(D[(0, w)] + D[(w, u)]) % p] += 1
                elif w != u:
                    cnt[(ph[w] + D[(w, u)]) % p] += 1
            new.append(cnt.most_common(1)[0][0] if u else 0)
        if it > 0:
            new = [(v - new[0]) % p for v in new]
        ph = new
    P = [(v + o['anchor'][1]) % p for v in ph]
    bad = sorted(r['id'] for r in o['readings'] if (P[ix[r['b']]] - P[ix[r['a']]]) % p != r['delta'])
    return ','.join(map(str, P)) + '|' + ','.join(bad)


@reg('Spectrum Card')
def speccard(cs):
    ob = {o['name']: o for o in cs['observations']}
    card = ob['terminal-card.json']['json']
    fr, a = wavload(base64.b64decode(ob['training.wav']['base64']))
    tr = a.mean(1)
    TS = card['training_symbols']
    L = len(tr) // 32
    fac = L / card['nominal_training_samples']
    cands = np.array(card['nominal_frequency_candidates'], float)
    meas = cands / fac
    code = {}
    for k, s in enumerate(TS):
        p = tonepower(tr[k * L:(k + 1) * L], meas, fr)
        code[s] = tuple(int(cands[i]) for i in sorted(np.argsort(p)[-2:]))
    inv = {v: k for k, v in code.items()}
    AL = card['alphabet']
    fr, a = wavload(base64.b64decode(ob['recording.wav']['base64']))
    x = a.mean(1)
    ns = len(card['sync'])
    NS = ns + card['payload_symbols'] + 7

    def dec(st, dl, first, nsym):
        pos = st
        out = ''
        sc = 0
        for k in range(nsym):
            ln = L + (dl if (k + first) % 2 else 0)
            seg = x[pos:pos + ln]
            if len(seg) < ln:
                return None, 0
            p = tonepower(seg, meas, fr)
            out += inv.get(tuple(sorted(int(cands[i]) for i in np.argsort(p)[-2:])), '?')
            sc += np.sort(p)[-2:].sum()
            pos += ln
        return out, sc
    best = []
    for dl in card['actual_duration_delta_candidates']:
        for first in (0, 1):
            for st in range(card['start_interval'][0], card['start_interval'][1] + 1, 2):
                s, sc = dec(st, dl, first, ns)
                if s == card['sync']:
                    best.append((sc, st, dl, first))
    best.sort(reverse=True)
    for sc, st0, dl, first in best[:10]:
        for st in range(st0 - 2, st0 + 3):
            s, _ = dec(st, dl, first, NS)
            if not s or '?' in s:
                continue
            msg = s[ns:ns + card['payload_symbols']]
            cv = 0
            for ch in s[ns + card['payload_symbols']:NS]:
                cv = cv * 32 + AL.index(ch)
            if zlib.crc32(msg.encode()) == cv:
                return msg + '|' + ','.join(f'{code[a][0]}/{code[a][1]}' for a in AL)


@reg('Cold Constellation: Twin Plates')
def constellation(cs):
    ob = J(cs)
    cat, pl = ob['catalog.json']['stars'], ob['plate.json']
    tol = pl['matching_tolerance']
    lo, hi = pl['scale_bounds']
    cz = {s: complex(x, y) for s, x, y in cat}
    ids = list(cz)
    CZ = np.array([cz[s] for s in ids])
    F = [complex(*f) for f in pl['fiducials']]
    Dt = np.array([complex(*d) for d in pl['detected_stars']])
    cand = pl['possible_fiducial_ids']
    res = []
    for refl in (0, 1):
        g = (lambda z: np.conj(z)) if refl else (lambda z: z)
        for s1, s2 in itertools.permutations(cand, 2):
            z1, z2 = g(cz[s1]), g(cz[s2])
            a = (F[1] - F[0]) / (z2 - z1)
            b = F[0] - a * z1
            if not (lo <= abs(a) <= hi):
                continue
            fid = [s1, s2]
            for f in F[2:]:
                mm = [s for s in cand if abs(a * g(cz[s]) + b - f) <= tol and s not in fid]
                if len(mm) != 1:
                    break
                fid.append(mm[0])
            else:
                Z = np.array([g(cz[s]) for s in fid])
                a2, b2 = np.linalg.lstsq(np.vstack([Z, np.ones(len(fid))]).T, np.array(F), rcond=None)[0]
                P = a2 * g(CZ) + b2
                matched = []
                for d in Dt:
                    dist = np.abs(P - d)
                    k = int(np.argmin(dist))
                    if dist[k] <= tol:
                        matched.append(ids[k])
                matched = [s for s in matched if s not in fid]
                res.append((len(matched), sorted(fid), sorted(set(matched))))
    res.sort(key=lambda r: -r[0])
    return ','.join(res[0][2]) + '|' + ','.join(res[0][1])


@reg('Fragmented Seating')
def seating(cs):
    o = J0(cs)
    N = o['names']
    m = cp_model.CpModel()
    x = {n: m.NewIntVar(0, 9, n) for n in N}
    m.AddAllDifferent(list(x.values()))
    for k in o['constraints']:
        a, b, v = x[k['a']], x[k['b']], k['value']
        d = m.NewIntVar(0, 9, '')
        m.AddAbsEquality(d, a - b)
        if k['kind'] == 'distance':
            m.Add(d == v)
        elif k['kind'] == 'gap':
            m.Add(d >= v)
        elif k['kind'] == 'parity':
            q = m.NewIntVar(0, 5, '')
            m.Add(d == 2 * q + v)
        elif k['kind'] == 'before':
            m.Add(a < b)
    sv, _ = cpsat(m)
    return ','.join(sorted(N, key=lambda n: sv.Value(x[n])))


@reg('Mutual Preference')
def stablematch(cs):
    o = J0(cs)
    LP, RP, C = o['left_preferences'], o['right_preferences'], o['costs']
    n = len(LP)
    rr = [{v: i for i, v in enumerate(p)} for p in RP]
    best = None
    for perm in itertools.permutations(range(n)):
        inv = [0] * n
        for i, j in enumerate(perm):
            inv[j] = i
        ok = True
        for i in range(n):
            for j in LP[i]:
                if j == perm[i]:
                    break
                if rr[j][i] < rr[j][inv[j]]:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            v = (sum(C[i][perm[i]] for i in range(n)), perm)
            if best is None or v < best:
                best = v
    return f'{best[0]}|' + ','.join(map(str, best[1]))


@reg('Archive of Echoes: Broken Directory')
def echoes(cs):
    card = [o['json'] for o in cs['observations'] if 'json' in o][0]
    cands = []
    for b in B64(cs).values():
        for rev in 'AB':
            if rev == 'A':
                par, ordn, ln, crc = struct.unpack('<BBHI', b[:8])
            else:
                crc, ordn, par, ln = struct.unpack('>IBBH', b[:8])
            pl = b[8:]
            if len(pl) != ln or ln % 2:
                continue
            K = (par ^ (ordn * 29)) & 255
            pl = bytes(v ^ K for v in pl)
            ok = True
            exp = bytearray()
            for i in range(0, ln, 2):
                c_, v = (pl[i], pl[i + 1]) if rev == 'A' else (pl[i + 1], pl[i])
                if c_ == 0:
                    ok = False
                    break
                exp += bytes([v]) * c_
            if not ok:
                continue
            pt = bytearray()
            pv = 0
            for d in exp:
                pv ^= d
                pt.append(pv)
            if zlib.crc32(pt) == crc:
                cands.append((par, ordn, crc, bytes(pt)))
    sols = []

    def dfs(k, ptag, chain):
        if k == card['blocks']:
            data = b''.join(c[3] for c in chain)
            if chain[-1][2] == card['terminal_crc32'] and hashlib.sha256(data).hexdigest() == card['archive_sha256']:
                sols.append(data)
            return
        for c in cands:
            if c[0] == ptag and c[1] == k % 8 and c not in chain:
                dfs(k + 1, c[2] & 255, chain + [c])
    dfs(0, 0, [])
    return sols[0].decode()


@reg('Sparse Quadratic Instrument')
def sparsequad(cs):
    o = J0(cs)
    p = o['p']
    pairs = list(itertools.combinations(range(7), 2))
    X = np.array([[1] + x + [x[i] * x[j] % p for i, j in pairs] for x, _ in o['probes']], dtype=np.int64) % p
    Y = np.array([y for _, y in o['probes']], dtype=np.int64)
    nf, M = X.shape[1], len(Y)

    def solve(A, b):
        A = np.concatenate([A, b[:, None]], 1) % p
        n = A.shape[1] - 1
        for c in range(n):
            nz = np.nonzero(A[c:, c])[0]
            if len(nz) == 0:
                return None
            r = c + nz[0]
            A[[c, r]] = A[[r, c]]
            A[c] = A[c] * pow(int(A[c, c]), -1, p) % p
            f = A[:, c].copy()
            f[c] = 0
            A = (A - np.outer(f, A[c])) % p
        return A[:n, n]
    rnd = random.Random(0)
    while True:
        idx = rnd.sample(range(M), nf)
        co = solve(X[idx], Y[idx])
        if co is None:
            continue
        if int(((X @ co) % p == Y).sum()) >= M - 18:
            s = ','.join(map(str, co))
            if sha(s) == o['answer_sha256']:
                return s


@reg('Perspective Survey')
def perspective(cs):
    o = J0(cs)
    pts = [(x, y, Fr(u), Fr(v)) for x, y, u, v in o['control']]

    def rows(pt):
        x, y, u, v = pt
        return [[Fr(x), Fr(y), Fr(1), 0, 0, 0, -u * x, -u * y, 101 * u],
                [0, 0, 0, Fr(x), Fr(y), Fr(1), -v * x, -v * y, 101 * v]]

    def solve(R):
        M = [r[:] for r in R]
        for i in range(8):
            pr = next((r for r in range(i, len(M)) if M[r][i] != 0), None)
            if pr is None:
                return None
            M[i], M[pr] = M[pr], M[i]
            piv = M[i][i]
            M[i] = [v / piv for v in M[i]]
            for r in range(len(M)):
                if r != i and M[r][i] != 0:
                    f = M[r][i]
                    M[r] = [a - f * b for a, b in zip(M[r], M[i])]
        return [M[i][8] for i in range(8)]

    def Hm(co, x, y):
        a, b, c, d, e, f, g, h = co
        den = g * x + h * y + 101
        return ((a * x + b * y + c) / den, (d * x + e * y + f) / den) if den else (None, None)
    rnd = random.Random(0)
    best = None
    for _ in range(3000):
        co = solve(sum((rows(p) for p in rnd.sample(pts, 4)), []))
        if co is None:
            continue
        inl = sum(Hm(co, x, y) == (u, v) for x, y, u, v in pts)
        if best is None or inl > best[0]:
            best = (inl, co)
        if inl >= len(pts) - 5:
            break
    ph = (Fr(o['photograph'][0]), Fr(o['photograph'][1]))
    sol = [(x, y) for x in range(1, 12) for y in range(1, 12) if Hm(best[1], x, y) == ph]
    return f'{sol[0][0]},{sol[0][1]}'


@reg('Fracture Plane')
def triangulation(cs):
    o = J0(cs)
    n, W = o['vertices'], o['diagonal_cost']
    best = {}
    for L in range(2, n):
        for i in range(n - L):
            j = i + L
            bv = None
            for k in range(i + 1, j):
                v = best.get((i, k), (0,))[0] + best.get((k, j), (0,))[0] + (W[i][k] if k - i > 1 else 0) + (W[k][j] if j - k > 1 else 0)
                if bv is None or v < bv[0]:
                    bv = (v, k)
            best[(i, j)] = bv
    diags = []

    def rec(i, j):
        if j - i < 2:
            return
        k = best[(i, j)][1]
        if k - i > 1:
            diags.append((i, k))
        if j - k > 1:
            diags.append((k, j))
        rec(i, k)
        rec(k, j)
    rec(0, n - 1)
    return f'{best[(0, n - 1)][0]}|' + ','.join(f'{a}-{b}' for a, b in sorted(diags))


@reg('Resonance Kernel')
def resonance(cs):
    ob = J(cs)
    K, R = ob['impulse-calibration.json'], ob['shuffled-ring.json']
    m = cp_model.CpModel()
    lo, hi = K['coefficient_range']
    co = [m.NewIntVar(lo, hi, '') for _ in range(K['kernel_length'])]
    b = m.NewIntVar(*K['bias_range'], '')
    m.Add(co[0] == 1)
    g = []
    for s, y in K['trials']:
        t = m.NewBoolVar('')
        g.append(t)
        m.Add(sum(ci * si for ci, si in zip(co, s)) + b == y).OnlyEnforceIf(t)
    m.Add(sum(g) == len(g) - K['faults'])
    sv, _ = cpsat(m)
    C = [sv.Value(v) for v in co]
    B = sv.Value(b)
    Y = R['samples']
    n = len(Y)
    for r in range(n):
        y = Y[r:] + Y[:r]
        x = list(R['history_oldest_first'])
        msg = []
        for t in range(n):
            v = y[t] - B - sum(C[i] * x[-i] for i in range(1, len(C)))
            x.append(v)
            msg.append(v)
        if all(32 <= v < 127 for v in msg):
            s = bytes(msg).decode()
            if zlib.crc32(s.encode()) == R['message_crc32']:
                return s + '|' + ','.join(map(str, C + [B]))


@reg('Balanced Severance')
def severance(cs):
    o = J0(cs)
    n = o['vertices']
    best = None
    for rest in itertools.combinations(range(1, n), o['left_size'] - 1):
        L = set((0,) + rest)
        if any(sum(v in L for v in q['vertices']) != q['left_count'] for q in o['quotas']):
            continue
        v = (sum(w for a, b, w in o['edges'] if (a in L) != (b in L)), sorted(L))
        if best is None or v < best:
            best = v
    return f'{best[0]}|' + ','.join(map(str, best[1]))


@reg('Ghost Instrument: Coupled Sensors')
def ghost(cs):
    ob = J(cs)
    C, A, B = ob['calibration.json'], ob['instrument-a.json'], ob['instrument-b.json']
    Q = C['quantum']
    perm = label_perm(C['feature_pairs'], 8, 'canonical', 'sensor_b')
    gb = []
    for g in C['gain_options']:
        for b in range(C['bias_bounds'][0], C['bias_bounds'][1] + 1):
            gb.append((sum(((g * r['level'] + b) // Q) * Q == r['reading'] for r in C['gain_calibration']), g, b))
    _, G, BI = max(gb)
    X = [[1] + r['features'] for r in A['rows']]
    Y = [r['reading'] for r in A['rows']]

    def solve(idx):
        M = [[Fr(v) for v in X[i]] + [Fr(Y[i])] for i in idx]
        for i in range(9):
            pr = next((r for r in range(i, len(M)) if M[r][i] != 0), None)
            if pr is None:
                return None
            M[i], M[pr] = M[pr], M[i]
            pv = M[i][i]
            M[i] = [v / pv for v in M[i]]
            for r in range(len(M)):
                if r != i and M[r][i] != 0:
                    f = M[r][i]
                    M[r] = [a - f * b for a, b in zip(M[r], M[i])]
        co = [M[i][9] for i in range(9)]
        if any(c.denominator != 1 or abs(c) > 27 for c in co):
            return None
        return [int(c) for c in co]
    rnd = random.Random(0)
    models = {}
    for _ in range(4000):
        co = solve(rnd.sample(range(len(Y)), 9))
        if co is None:
            continue
        t = tuple(co)
        if t not in models:
            models[t] = [A['rows'][i]['id'] for i in range(len(Y)) if sum(a * b for a, b in zip(co, X[i])) == Y[i]]

    def bmodel(co, feat):
        canon = [0] * 8
        for j, i in enumerate(perm):
            canon[i] = feat[j]
        v = co[0] + sum(a * b for a, b in zip(co[1:], canon))
        return ((G * v + BI) // Q) * Q
    res = []
    for t, ids in models.items():
        if len(ids) < 9:
            continue
        bok = [r['id'] for r in B['rows'] if bmodel(t, r['features']) == r['reading']]
        res.append((len(bok), len(ids), t, ids, bok))
    res.sort(reverse=True)
    _, _, t, ids, bok = res[0]
    rej = sorted([r['id'] for r in A['rows'] if r['id'] not in ids] + [r['id'] for r in B['rows'] if r['id'] not in bok])
    return ','.join(map(str, t)) + '|' + ','.join(map(str, perm)) + f'|{G},{BI}|' + ','.join(map(str, rej))


@reg('Line of Sight')
def lineofsight(cs):
    o = J0(cs)
    R = o['rays']

    def on(P, r):
        _, s, d = r
        ts = set()
        for k in range(3):
            if d[k] == 0:
                if P[k] != s[k]:
                    return False
            else:
                ts.add(Fr(P[k] - s[k], d[k]))
        return len(ts) == 1 and next(iter(ts)) > 0
    cands = {}
    for a, b in itertools.combinations(R, 2):
        _, s1, d1 = a
        _, s2, d2 = b
        sol = None
        for i, j in ((0, 1), (0, 2), (1, 2)):
            det = d1[i] * (-d2[j]) - d1[j] * (-d2[i])
            if det:
                rx, ry = s2[i] - s1[i], s2[j] - s1[j]
                sol = Fr(rx * (-d2[j]) - ry * (-d2[i]), det)
                break
        if sol is None:
            continue
        P = tuple(s1[k] + sol * d1[k] for k in range(3))
        if any(v.denominator != 1 for v in P):
            continue
        P = tuple(int(v) for v in P)
        if P in cands or not on(P, a) or not on(P, b):
            continue
        cands[P] = [r[0] for r in R if on(P, r)]
    P, ids = max(cands.items(), key=lambda kv: len(kv[1]))
    return f'{P[0]},{P[1]},{P[2]}|' + ','.join(sorted(r[0] for r in R if r[0] not in ids))


@reg('Circular Bloom: Repeated Islands')
def bloom(cs):
    ob = J(cs)
    SR, BR = ob['short-reads.json'], ob['paired-reads.json']['bridges']
    N, K, D = SR['length'], SR['k'], SR['nominal_depth']
    tr = str.maketrans('ACGT', 'TGCA')

    def rc(s):
        return s.translate(tr)[::-1]

    def can(s):
        return min(s, rc(s))
    mult = {k: round(v / D) for k, v in Counter(can(r) for r in SR['reads']).items() if round(v / D) > 0}
    anc = SR['anchor']
    used = Counter()
    seq = list(anc)
    used[can(anc)] += 1
    cons = [(b['left'], b['right'], b['start_distance']) for b in BR]
    sols = []

    def full_ok(s):
        ss = s + s[:K + 60]
        for l, r, d in cons:
            if not any((ss[i:i + K] == l and ss[i + d:i + d + K] == r) or
                       (ss[i:i + K] == rc(r) and ss[i + d:i + d + K] == rc(l)) for i in range(N)):
                return False
        return True

    def dfs():
        if len(sols) > 50:
            return
        L = len(seq)
        if L == N + K - 1:
            s = ''.join(seq)
            if s[N:] == s[:K - 1] and full_ok(s[:N]):
                sols.append(s[:N])
            return
        suf = ''.join(seq[-(K - 1):])
        for ch in ([seq[L - N]] if L >= N else 'ACGT'):
            c = can(suf + ch)
            if used[c] < mult.get(c, 0):
                used[c] += 1
                seq.append(ch)
                dfs()
                seq.pop()
                used[c] -= 1
    dfs()
    return sols[0]


@reg('Feedback Alphabet')
def fbalpha(cs):
    o = J0(cs)
    p = 251
    P = o['probes']
    vote = Counter()
    for (m1, c1), (m2, c2) in itertools.combinations(P, 2):
        for i in range(1, min(len(c1), len(c2))):
            dc = (c1[i - 1] - c2[i - 1]) % p
            if dc:
                vote[((c1[i] - m1[i]) - (c2[i] - m2[i])) * pow(dc, -1, p) % p] += 1
    a = vote.most_common(1)[0][0]
    Ec = [Counter() for _ in range(64)]
    for m, c in P:
        for i in range(len(c)):
            Ec[i][(c[i] - m[i] - (a * c[i - 1] if i else 0)) % p] += 1
    e = [x.most_common(1)[0][0] for x in Ec]
    per = next(q for q in range(5, 11) if all(e[i] == e[i - q] for i in range(q + 1, 64)))
    t = o['target']
    m = []
    for i, ci in enumerate(t):
        kk = e[i] if i < 64 else e[i - per * ((i - per) // per + 1)]
        m.append((ci - kk - (a * t[i - 1] if i else 0)) % p)
    return bytes(m).decode('latin1')


@reg('Locked Circuit: Clockwork Labyrinth')
def labyrinth(cs):
    import heapq
    o = J0(cs)
    G = o['rows']
    TL = o['time_limit']
    S = next((r, c) for r in range(len(G)) for c in range(len(G[0])) if G[r][c] == 'S')
    mv = {'D': (1, 0), 'L': (0, -1), 'R': (0, 1), 'U': (-1, 0)}
    pq = [(0, '', (S, 0, 0, 0))]
    seen = set()
    while pq:
        t, s, st = heapq.heappop(pq)
        if (st, t % 5) in seen:
            continue
        seen.add((st, t % 5))
        (r, c), pk, op, bt = st
        if G[r][c] == 'X':
            return f'{t}|{s}'
        for m in 'DLRUW':
            if m == 'W':
                if t + 1 <= TL:
                    heapq.heappush(pq, (t + 1, s + m, st))
                continue
            nr, nc = r + mv[m][0], c + mv[m][1]
            ch = G[nr][nc]
            if ch == '#':
                continue
            nt = t + (3 if ch == '~' else 1)
            if nt > TL:
                continue
            npk, nop, nbt = pk, op, bt
            if ch in 'abc':
                npk |= 1 << 'abc'.index(ch)
            if ch in 'ABC':
                i = 'ABC'.index(ch)
                if not (nop >> i & 1):
                    if npk >> i & 1:
                        nop |= 1 << i
                    else:
                        continue
            if ch in '1234':
                nbt ^= 1 << (int(ch) - 1)
            if ch == '!' and nbt != 15:
                continue
            if ch == '%' and (nbt & 5) != 5:
                continue
            if ch == '?' and nt % 5 not in (0, 1):
                continue
            if ch == 'X' and not (npk == 7 and nop == 7 and nbt == 15):
                continue
            heapq.heappush(pq, (nt, s + m, ((nr, nc), npk, nop, nbt)))


@reg('Ivory Mosaic: Missing Runs')
def nonogram(cs):
    o = J0(cs)
    n = o['size']

    def patterns(runs, total):
        unk = [i for i, r in enumerate(runs) if r is None]
        rem = total - sum(r for r in runs if r is not None)
        out = set()
        Ls = []
        if not unk:
            if rem == 0:
                Ls.append(list(runs))
        else:
            for comb in itertools.product(range(1, rem + 1), repeat=len(unk)):
                if sum(comb) == rem:
                    L = list(runs)
                    for i, v in zip(unk, comb):
                        L[i] = v
                    Ls.append(L)
        for L in Ls:
            m = len(L)
            slack = n - sum(L) - (m - 1)
            if slack < 0:
                continue
            for gaps in itertools.combinations(range(slack + m), m):
                g = [gaps[0]] + [gaps[i] - gaps[i - 1] - 1 for i in range(1, m)]
                row = []
                for gi, li in zip(g, L):
                    row += [0] * gi + [1] * li + [0]
                row = row[:n] + [0] * (n - len(row))
                if sum(row) == sum(L):
                    out.add(tuple(row))
        return list(out)
    m = cp_model.CpModel()
    x = [[m.NewBoolVar('') for _ in range(n)] for _ in range(n)]
    for i, rw in enumerate(o['rows']):
        m.AddAllowedAssignments(x[i], patterns(rw['runs'], rw['total']))
    for j, cl in enumerate(o['columns']):
        m.AddAllowedAssignments([x[i][j] for i in range(n)], patterns(cl['runs'], cl['total']))
    h = n // 2
    for k, (r0, c0) in enumerate([(0, 0), (0, h), (h, 0), (h, h)]):
        m.Add(sum(x[r][c] for r in range(r0, r0 + h) for c in range(c0, c0 + h)) == o['quadrants'][k])
    m.Add(sum(x[i][i] for i in range(n)) == o['diagonals'][0])
    m.Add(sum(x[i][n - 1 - i] for i in range(n)) == o['diagonals'][1])
    sv, _ = cpsat(m)
    return ''.join(str(sv.Value(x[i][j])) for i in range(n) for j in range(n))


@reg('Erased Stripes')
def stripes(cs):
    card = [o['json'] for o in cs['observations'] if 'json' in o][0]
    BB, DL = card['block_bytes'], card['data_lanes']
    lanes = {}
    for b in B64(cs).values():
        hdr = len(b) - BB - 4
        if zlib.crc32(b[:-4]) != int.from_bytes(b[-4:], 'big'):
            continue
        lanes.setdefault(int.from_bytes(b[:2], 'big'), {})[int.from_bytes(b[2:hdr], 'big')] = b[hdr:hdr + BB]
    out = b''
    for st in sorted(lanes):
        L = lanes[st]
        for mi in [i for i in range(DL + 1) if i not in L]:
            x = bytearray(BB)
            for i in range(DL + 1):
                if i != mi and i in L:
                    x = bytearray(a ^ b for a, b in zip(x, L[i]))
            L[mi] = bytes(x)
        out += b''.join(L[i] for i in range(DL))
    return out.rstrip(b'\0')[256:304].decode()


@reg('Projective Alphabet')
def projective(cs):
    o = J0(cs)
    p = 257
    INF = 257

    def f(co, x):
        a, b, c, d = co
        if x == INF:
            return a * pow(c, -1, p) % p if c % p else INF
        den = (c * x + d) % p
        return INF if den == 0 else (a * x + b) * pow(den, -1, p) % p

    def null(rows):
        M, piv = gauss(rows, p, 4)
        free = [c for c in range(4) if c not in piv]
        if len(free) != 1:
            return None
        v = [0] * 4
        v[free[0]] = 1
        for i, pc in enumerate(piv):
            v[pc] = (-M[i][free[0]]) % p
        return v
    best = None
    for S in itertools.combinations(o['probes'], 3):
        if any(x == INF or y == INF for x, y in S):
            continue
        co = null([[x % p, 1, (-x * y) % p, (-y) % p] for x, y in S])
        if co is None or (co[0] * co[3] - co[1] * co[2]) % p == 0:
            continue
        inl = sum(f(co, x) == y for x, y in o['probes'])
        if best is None or inl > best[0]:
            best = (inl, co)
        if inl >= len(o['probes']) - 9:
            break
    a, b, c, d = best[1]
    return bytes(f((d, (-b) % p, (-c) % p, a), y) for y in o['target']).decode()


@reg('Cipher Cages')
def cages(cs):
    o = J0(cs)
    n = o['size']
    m = cp_model.CpModel()
    x = [m.NewIntVar(1, n, '') for _ in range(n * n)]
    for r in range(n):
        m.AddAllDifferent(x[r * n:(r + 1) * n])
        m.AddAllDifferent(x[r::n])
    for cg in o['cages']:
        m.Add(sum(x[i] for i in cg['cells']) == cg['sum'])
    for i, v in o['givens']:
        m.Add(x[i] == v)
    sv, _ = cpsat(m)
    return ''.join(str(sv.Value(v)) for v in x)


@reg('Lane Permutation')
def lanes(cs):
    ob = {q['name']: q for q in cs['observations']}
    card = ob['card.json']['json']
    Wd = card['width']
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card['calibration']]
    mp = []
    for j in range(Wd):
        best = None
        for i in range(Wd):
            k, c = Counter(e[j] ^ w[i] for w, e in cal).most_common(1)[0]
            if best is None or c > best[0]:
                best = (c, i, k)
        mp.append(best[1:])
    ln = [base64.b64decode(ob[f'lanes/{j}.bin']['base64']) for j in range(Wd)]
    out = bytearray()
    for t in range(len(ln[0])):
        w = [0] * Wd
        for j, (i, k) in enumerate(mp):
            w[i] = ln[j][t] ^ k
        out += bytes(w)
    return bytes(out[:card['size']])[256:304].decode()


@reg('Feedback Cell')
def fbcell(cs):
    o = J0(cs)
    p = o['p']
    P = o['probes']
    vote = Counter()
    for (s1, u1, t1), (s2, u2, t2) in itertools.combinations(P, 2):
        det = (s1 * u2 - s2 * u1) % p
        if det:
            iv = pow(det, -1, p)
            vote[((t1 * u2 - t2 * u1) * iv % p, (s1 * t2 - s2 * t1) * iv % p)] += 1
    (a, b), _ = vote.most_common(1)[0]
    S = o['terminal']
    ia = pow(a, -1, p)
    for u in reversed(o['inputs']):
        S = (S - b * u) * ia % p
    return str(S)


@reg('Serpentine Film')
def serpentine(cs):
    o = J0(cs)
    for variant in (0, 1):
        img = {}
        for y, px, mk in o['rows']:
            row = [v ^ (mk ^ 17) for v in px] if variant else list(px)
            img[y] = row[::-1] if y % 2 else row
        flat = [v for y in sorted(img) for v in img[y]]
        s = ''.join(o['alphabet'][flat[i] % 32] for i in o['indices'])
        if sha(s) == o['answer_sha256']:
            return s


@reg('Interaction Ghost')
def interaction(cs):
    o = J0(cs)
    Bd, F, rows = o['bound'], o['features'], o['rows']
    for i, j in itertools.combinations(range(F), 2):
        m = cp_model.CpModel()
        w = [m.NewIntVar(-Bd, Bd, '') for _ in range(F + 2)]
        m.Add(w[-1] != 0)
        g = []
        for r in rows:
            x = r['features']
            t = m.NewBoolVar('')
            g.append(t)
            m.Add(w[0] + sum(w[k + 1] * x[k] for k in range(F)) + w[-1] * (x[i] * x[j]) == r['output']).OnlyEnforceIf(t)
        m.Add(sum(g) >= len(rows) - o['corrupt_rows'])
        sv, st = cpsat(m, 30)
        if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            bad = sorted(r['id'] for r, t in zip(rows, g) if not sv.Value(t))
            return f'{i},{j}|' + ','.join(str(sv.Value(v)) for v in w) + '|' + ','.join(bad)


@reg('Congruence Matrix')
def congruence(cs):
    o = J0(cs)
    resid = []
    for T in o['tables']:
        p = T['p']
        for S in itertools.combinations(T['rows'], 5):
            x = gsolve([list(r) for r in S], p, 5)
            if x is None:
                continue
            x = [v[0] for v in x]
            if sum(sum(a * b for a, b in zip(r[:5], x)) % p == r[5] % p for r in T['rows']) >= len(T['rows']) - 3:
                resid.append((p, x))
                break
    return ','.join(str(crt([(b[k], p) for p, b in resid])) for k in range(5))


@reg('Meridian Ash: Broken Datum')
def meridian(cs):
    ob = J(cs)
    CP, SV = ob['control-points.json'], ob['surveys.json']
    Ps = [(perm, sx, sy) for perm in ((0, 1), (1, 0)) for sx in (1, -1) for sy in (1, -1)]

    def app(P, s, t, l):
        (i, j), sx, sy = P
        return (s * sx * l[i] + t[0], s * sy * l[j] + t[1])
    frames = {}
    bad = []
    for f in sorted({t['frame'] for t in CP['ties']}):
        T = [t for t in CP['ties'] if t['frame'] == f]
        best = None
        for P in Ps:
            for s in CP['scales']:
                cnt = Counter()
                for t in T:
                    g0 = app(P, s, (0, 0), t['local'])
                    cnt[(t['global'][0] - g0[0], t['global'][1] - g0[1])] += 1
                tt, n = cnt.most_common(1)[0]
                if best is None or n > best[0]:
                    best = (n, P, s, tt)
        _, P, s, tt = best
        frames[f] = (P, s, tt)
        bad += [t['id'] for t in T if tuple(app(P, s, tt, t['local'])) != tuple(t['global'])]
    R = [(st['id'], *app(*frames[st['frame']], st['local']), st['square_range']) for st in SV['stations']]
    top = trilaterate2(R, lambda X, Y: -2048 <= X <= 2048 and -2048 <= Y <= 2048)
    (X, Y), ids = top[0]
    return f'{X},{Y}|' + ','.join(sorted(bad)) + '|' + ','.join(sorted(r[0] for r in R if r[0] not in ids))


@reg('Blackout Timetable')
def blackout(cs):
    ob = J(cs)
    GE, o = ob['gate-experiments.json'], ob['network.json']
    lo, hi = GE['period_range']
    sched = {}
    for g in GE['gates']:
        c = [(p, a, s) for p in range(lo, hi + 1) for a in range(p) for s in range(1, p)
             if sum(int((t - a) % p < s) != v for t, v in g['observations']) == g['faults']]
        sched[g['gate']] = c[0]
    route = timetable(o, lambda e: sched[e[8]])
    return ';'.join(f'{g}:{p},{a},{s}' for g, (p, a, s) in sorted(sched.items())) + '|' + route


@reg('Threefold Budget')
def knapsack(cs):
    o = J0(cs)
    I = o['items']
    n = len(I)

    def solve(fix, target=None):
        m = cp_model.CpModel()
        x = [m.NewBoolVar('') for _ in I]
        for d in range(3):
            m.Add(sum(I[i]['costs'][d] * x[i] for i in range(n)) <= o['budgets'][d])
        for i, v in fix.items():
            m.Add(x[i] == v)
        val = sum(I[i]['value'] * x[i] for i in range(n))
        if target is None:
            m.Maximize(val)
        else:
            m.Add(val == target)
        s, r = cpsat(m)
        if r not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        return s.ObjectiveValue() if target is None else True
    V = int(solve({}))
    fix = {}
    sel = []
    last = -1
    while not solve({**fix, **{j: 0 for j in range(last + 1, n)}}, V):
        for i in range(last + 1, n):
            f2 = {**fix, i: 1, **{j: 0 for j in range(last + 1, i)}}
            if solve(f2, V):
                fix = f2
                sel.append(i)
                last = i
                break
    return f'{V}|' + ','.join(I[i]['id'] for i in sel)


@reg('Unwritten Parities')
def parities(cs):
    o = J0(cs)
    W = o['width']
    N = W * W
    known = {int(k): v for k, v in o['known'].items()}
    unk = [i for i in range(N) if i not in known]
    ix = {u: k for k, u in enumerate(unk)}
    rows = []
    for pr in o['parities']:
        v = pr['parity']
        mask = 0
        for c in pr['cells']:
            if c in known:
                v ^= known[c]
            else:
                mask ^= 1 << ix[c]
        rows.append((mask, v))
    sol = gf2_solve(rows, len(unk))
    val = dict(known)
    for k, u in enumerate(unk):
        val[u] = sol[k]
    return ''.join(str(val[i]) for i in range(N))


@reg('State Bus')
def statebus(cs):
    o = J0(cs)
    T = {(s, i): (out, nx) for s, i, out, nx in o['probes']}
    st = 0
    s = ''
    for y in o['target']:
        i = [i for (ss, i), (out, nx) in T.items() if ss == st and out == y][0]
        s += str(i)
        st = T[(st, i)][1]
    return s


@reg('Stripe Morgue')
def morgue(cs):
    ob = {q['name']: q for q in cs['observations']}
    card = ob['rack-card.json']['json']
    p, D, TB, VC = card['field'], card['degree'], card['classification_tag_bytes'], card['value_columns']
    groups = {}
    for name, q in ob.items():
        if 'base64' not in q:
            continue
        b = base64.b64decode(q['base64'])
        vals = [int.from_bytes(b[TB + 1 + 2 * k:TB + 3 + 2 * k], 'big') for k in range(VC)]
        groups.setdefault(b[:TB], []).append((name.split('/')[-1].rsplit('.', 1)[0], b[TB], vals))

    def interp(pts):
        co = [0] * len(pts)
        for i, (xi, yi) in enumerate(pts):
            num = [1]
            den = 1
            for j, (xj, _) in enumerate(pts):
                if j != i:
                    num = [(a - xj * b) % p for a, b in zip([0] + num, num + [0])]
                    den = den * (xi - xj) % p
            f = yi * pow(den, -1, p) % p
            co = [(a + f * b) % p for a, b in zip(co, num)]
        return co

    def ev(co, x):
        return sum(c * pow(x, k, p) for k, c in enumerate(co)) % p
    chunks = {}
    bad = []
    for tag, sh in groups.items():
        for S in itertools.combinations(range(len(sh)), D + 1):
            cos = [interp([(sh[i][1], sh[i][2][col]) for i in S]) for col in range(VC)]
            agree = [k for k in range(len(sh)) if all(ev(cos[col], sh[k][1]) == sh[k][2][col] for col in range(VC))]
            if len(agree) >= len(sh) - card['corrupt_per_group']:
                bad += [sh[k][0] for k in range(len(sh)) if k not in agree]
                break
        data = bytes(cos[col][r] for r in range(D + 1) for col in range(VC))
        chunks[data[0]] = data[2:2 + data[1]].decode()
    return ''.join(chunks[k] for k in sorted(chunks)) + '|' + ','.join(sorted(bad))


@reg('Trajectory Forge')
def trajectory(cs):
    o = J0(cs)
    fr = o['frames']
    sets = {f['tick']: set(map(tuple, f['points'])) for f in fr}
    x0, y0 = o['anchored_position']
    t1, t2 = fr[1]['tick'], fr[2]['tick']

    def g(t):
        return t * (t - 1) // 2
    for p1 in fr[1]['points']:
        for p2 in fr[2]['points']:
            par = []
            for ax, base in ((0, x0), (1, y0)):
                d1, d2 = p1[ax] - base, p2[ax] - base
                det = t1 * g(t2) - t2 * g(t1)
                v, a = Fr(d1 * g(t2) - d2 * g(t1), det), Fr(t1 * d2 - t2 * d1, det)
                if v.denominator != 1 or a.denominator != 1:
                    par = None
                    break
                par += [int(v), int(a)]
            if not par:
                continue
            vx, ax_, vy, ay = par
            if all((x0 + vx * t + ax_ * g(t), y0 + vy * t + ay * g(t)) in sets[t] for t in sets):
                return f'{x0},{y0},{vx},{vy},{ax_},{ay}|' + ';'.join(
                    f'{x0 + vx * t + ax_ * g(t)},{y0 + vy * t + ay * g(t)}' for t in sorted(sets))


@reg('Residue Mirror')
def resmirror(cs):
    o = J0(cs)
    res = []
    for p, s_, pr, a, b, qt, ct in o['rows']:
        r = [v for v in range(p) if (v * v - s_ * v + pr) % p == 0 and (a * v * v + b * v) % p == qt and (v ** 3 + 3 * v + 5) % p == ct]
        res.append((r[0], p))
    return str(crt(res))


@reg('Relative Datum')
def reldatum(cs):
    ob = J(cs)
    RC, BR = ob['relative-control.json'], ob['beacon-ranges.json']
    Ps = [(perm, sg) for perm in itertools.permutations(range(3)) for sg in itertools.product((1, -1), repeat=3)]

    def ap(T, l):
        (perm, sg), s, t = T
        return tuple(s * sg[k] * l[perm[k]] + t[k] for k in range(3))
    T = {RC['global_frame']: (((0, 1, 2), (1, 1, 1)), 1, (0, 0, 0))}
    ties = RC['ties']

    def fit(pairs):
        best = None
        for P in Ps:
            for s in RC['scales']:
                cnt = Counter()
                for l, g in pairs:
                    z = ap((P, s, (0, 0, 0)), l)
                    cnt[tuple(g[k] - z[k] for k in range(3))] += 1
                t, n = cnt.most_common(1)[0]
                if best is None or n > best[0]:
                    best = (n, (P, s, t))
        return best[1]
    changed = True
    while changed:
        changed = False
        for f in RC['frames']:
            if f in T:
                continue
            opts = []
            for tt in ties:
                if tt['a'] in T and tt['b'] == f:
                    opts.append((tt['b_local'], ap(T[tt['a']], tt['a_local'])))
                elif tt['b'] in T and tt['a'] == f:
                    opts.append((tt['a_local'], ap(T[tt['b']], tt['b_local'])))
            if opts:
                T[f] = fit(opts)
                changed = True
    bad = sorted(tt['id'] for tt in ties if ap(T[tt['a']], tt['a_local']) != ap(T[tt['b']], tt['b_local']))
    R = [(st['id'], ap(T[st['frame']], st['local']), st['squared_range']) for st in BR['stations']]
    lo, hi = BR['bounds']
    cands = {}
    for S in itertools.combinations(R, 4):
        a = S[0]
        A = [[Fr(2 * (q[1][k] - a[1][k])) for k in range(3)] + [Fr(a[2] - q[2] + sum(q[1][k] ** 2 - a[1][k] ** 2 for k in range(3)))] for q in S[1:]]
        for i in range(3):
            pr = next((r for r in range(i, 3) if A[r][i] != 0), None)
            if pr is None:
                break
            A[i], A[pr] = A[pr], A[i]
            A[i] = [v / A[i][i] for v in A[i]]
            for r in range(3):
                if r != i:
                    f = A[r][i]
                    A[r] = [u - f * w for u, w in zip(A[r], A[i])]
        else:
            x = [A[i][3] for i in range(3)]
            if any(v.denominator != 1 for v in x):
                continue
            x = tuple(int(v) for v in x)
            if x in cands or not all(lo <= v <= hi for v in x):
                continue
            cands[x] = [r[0] for r in R if sum((x[k] - r[1][k]) ** 2 for k in range(3)) == r[2]]
    X, ids = [kv for kv in cands.items() if len(kv[1]) == BR['genuine_ranges']][0]
    return f'{X[0]},{X[1]},{X[2]}|' + ','.join(bad) + '|' + ','.join(sorted(r[0] for r in R if r[0] not in ids))


@reg('Polyform Foundry')
def polyform(cs):
    o = J0(cs)
    W, H = o['width'], o['height']
    holes = set(map(tuple, o['holes']))
    cover = {(x, y): [] for y in range(H) for x in range(W) if (x, y) not in holes}

    def orients(sh):
        res = set()
        for r in range(4):
            for f in (0, 1):
                pts = []
                for x, y in sh:
                    if f:
                        x = -x
                    for _ in range(r):
                        x, y = -y, x
                    pts.append((x, y))
                mx, my = min(p[0] for p in pts), min(p[1] for p in pts)
                res.add(tuple(sorted((x - mx, y - my) for x, y in pts)))
        return res
    m = cp_model.CpModel()
    pl = {}
    for pid, sh in o['pieces'].items():
        anc = tuple(o['anchors'][pid])
        vs = []
        for ori in orients(sh):
            for dx in range(W):
                for dy in range(H):
                    pts = [(x + dx, y + dy) for x, y in ori]
                    if all(p in cover for p in pts) and anc in pts:
                        v = m.NewBoolVar('')
                        vs.append((v, pts))
                        for p in pts:
                            cover[p].append(v)
        m.AddExactlyOne([v for v, _ in vs])
        pl[pid] = vs
    for v in cover.values():
        m.AddExactlyOne(v)
    sv, _ = cpsat(m)
    out = []
    for pid in sorted(pl):
        pts = sorted([p for v, p in pl[pid] if sv.Value(v)][0], key=lambda p: (p[1], p[0]))
        out.append(f'{pid}:' + ','.join(f'{x}.{y}' for x, y in pts))
    return '|'.join(out)


@reg('Fractional Press')
def arithdecode(cs):
    o = J0(cs)
    x = Fr(int(o['tag_hex'], 16), 2 ** o['denominator_power'])
    W = o['weights']
    T = sum(W)
    cum = [0]
    for v in W:
        cum.append(cum[-1] + v)
    lo, w = Fr(0), Fr(1)
    s = ''
    for _ in range(o['length']):
        r = (x - lo) / w * T
        k = max(i for i in range(len(W)) if cum[i] <= r)
        s += o['alphabet'][k]
        lo += w * Fr(cum[k], T)
        w *= Fr(W[k], T)
    return s


@reg('Root Register')
def roots(cs):
    o = J0(cs)
    p = o['p']
    v = np.arange(p, dtype=np.int64)
    acc = np.zeros(p, dtype=np.int64)
    for a in reversed(o['coefficients']):
        acc = (acc * v + a) % p
    return ','.join(map(str, np.nonzero(acc == 0)[0].tolist()))


@reg('Exponent Ledger')
def expledger(cs):
    o = J0(cs)
    p = o['p']
    tbl = {}
    v = 1
    for k in range(65536):
        tbl[v] = k
        v = v * 3 % p
    es = [tbl[y] for b, y in o['calibration']]
    return bytes(pow(y, pow(es[j % 8], -1, 65536), p) for j, y in enumerate(o['target'])).decode()


@reg('Drift Register')
def driftreg(cs):
    o = J0(cs)
    par = {}
    for d in sorted({x['device'] for x in o['calibration']}):
        C = [(x['reference'], x['raw']) for x in o['calibration'] if x['device'] == d]
        best = None
        for g in o['gain_options']:
            for P in range(o['step_period_bounds'][0], o['step_period_bounds'][1] + 1):
                b, n = Counter(r - g * t - t // P for t, r in C).most_common(1)[0]
                if best is None or n > best[0]:
                    best = (n, g, b, P)
        par[d] = best[1:]

    def inv(d, raw):
        g, b, P = par[d]
        lo, hi = -10 ** 7, 10 ** 7
        while lo < hi:
            m = (lo + hi) // 2
            if g * m + b + m // P < raw:
                lo = m + 1
            else:
                hi = m
        return lo
    ev = sorted(o['events'], key=lambda e: inv(e['device'], e['raw']))
    return ','.join(e['id'] for e in ev) + '|' + ';'.join(f'{d}:{g},{b},{P}' for d, (g, b, P) in sorted(par.items()))


@reg('Split Codeword')
def splitcode(cs):
    o = J0(cs)
    p = o['p']
    P = o['observations']

    def ev(co, x):
        return sum(c * pow(x, j, p) for j, c in enumerate(co)) % p
    rnd = random.Random(1)
    while True:
        co = gsolve([[pow(x, j, p) for j in range(9)] + [(y - pow(x, 9, p)) % p] for x, y in rnd.sample(P, 9)], p, 9)
        if co is None:
            continue
        co = [c[0] for c in co] + [1]
        if sum(ev(co, x) == y for x, y in P) >= len(P) - 5:
            return ','.join(str(x) for x in range(p) if ev(co, x) == 0)


@reg('Hidden Dendrite')
def dendrite(cs):
    o = J0(cs)
    cnt = {}
    for a, b, h in o['replicates']:
        cnt.setdefault(tuple(sorted((a, b))), Counter())[h] += 1
    D = {k: v.most_common(1)[0][0] for k, v in cnt.items()}
    clusters = [frozenset([l]) for l in o['leaves']]
    merges = []

    def dist(A, B):
        return max(D[tuple(sorted((a, b)))] for a in A for b in B)
    while len(clusters) > 1:
        h, i, j = min((dist(A, B), i, j) for i, A in enumerate(clusters) for j, B in enumerate(clusters) if i < j)
        A, B = clusters[i], clusters[j]
        clusters = [C for k, C in enumerate(clusters) if k not in (i, j)] + [A | B]
        merges.append((h, sorted(A | B)))
    return ';'.join(f'{h}:' + ','.join(m) for h, m in sorted(merges))


@reg('Anonymous Scans')
def scans(cs):
    o = J0(cs)
    G = o['global']
    out = []
    for sc in sorted(o['scans'], key=lambda s: s['id']):
        best = []
        for perm in itertools.permutations(range(3)):
            for sg in itertools.product((1, -1), repeat=3):
                cnt = Counter()
                for l in sc['points']:
                    rl = [sg[k] * l[perm[k]] for k in range(3)]
                    for g in G:
                        cnt[tuple(g[k] - rl[k] for k in range(3))] += 1
                t, n = cnt.most_common(1)[0]
                best.append((n, perm, sg, t))
        n, perm, sg, t = max(best)
        out.append(f"{sc['id']}:" + ','.join(map(str, list(perm) + list(sg) + list(t))))
    return ';'.join(out)


@reg('Scarred Inscription')
def scarred(cs):
    o = J0(cs)
    A, N = o['alphabet'], o['original_length']

    def ed(a, b):
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]
    out = {}
    for r in o['records']:
        found = set()
        longs = [c for c in r['copies'] if len(c) == N + 1]
        if longs:
            c = longs[0]
            bases = [c[:i] + c[i + 1:] for i in range(len(c))]
        else:
            c = r['copies'][0]
            bases = [c[:i] + ch + c[i:] for i in range(len(c) + 1) for ch in A]
        for d in set(bases):
            for j in range(N):
                for ch in A:
                    s = d[:j] + ch + d[j + 1:]
                    if zlib.crc32(s.encode()) == r['crc32']:
                        found.add(s)
        out[r['index']] = [s for s in found if all(ed(s, cc) <= 2 for cc in r['copies'])][0]
    return ''.join(out[k] for k in sorted(out))


@reg('Trellis Echo')
def trellis(cs):
    ob = J(cs)
    K, E = ob['known-experiments.json'], ob['capture.json']['encoded']

    def par(v):
        return bin(v).count('1') & 1
    res = []
    for ch in range(3):
        best = None
        for mask in range(1, 32):
            for pol in (0, 1):
                mis = 0
                for tr in K['training']:
                    h = 0
                    for t, b in enumerate(tr['input']):
                        x = (h << 1) | int(b)
                        mis += (par(x & mask) ^ pol) != int(tr['output'][3 * t + ch])
                        h = x & 15
                if best is None or mis < best[0]:
                    best = (mis, mask, pol)
        res.append(best)
    M, Pl = [r[1] for r in res], [r[2] for r in res]
    cost = {0: (0, '')}
    for t in range(len(E) // 3):
        obs = E[3 * t:3 * t + 3]
        new = {}
        for h, (c, path) in cost.items():
            for b in (0, 1):
                x = (h << 1) | b
                out = ''.join(str(par(x & M[k]) ^ Pl[k]) for k in range(3))
                v = (c + sum(a != bb for a, bb in zip(out, obs)), path + str(b))
                if x & 15 not in new or v < new[x & 15]:
                    new[x & 15] = v
        cost = new
    bits = cost[0][1][:-4]
    by = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    return by[:-4].decode() + '|' + ','.join(map(str, M)) + '|' + ''.join(map(str, Pl))


@reg('Circular Multiplication')
def circconv(cs):
    o = J0(cs)
    p = o['p']
    n = 17
    x, y = o['probes'][0]
    k = [r[0] for r in gsolve([[x[(i - j) % n] for j in range(n)] + [y[i]] for i in range(n)], p, n)]
    msg = b''
    for yy in o['target']:
        msg += bytes(r[0] for r in gsolve([[k[(i - j) % n] for j in range(n)] + [yy[i]] for i in range(n)], p, n))
    return msg.rstrip(b'\0').decode()


@reg('Drifted Public Clocks')
def pubclocks(cs):
    o = J0(cs)
    ch = {}
    for k, t, l in o['tie_points']:
        ch.setdefault(k, []).append((t, l))
    par = {}
    for k, pts in ch.items():
        best = None
        for S in itertools.combinations(pts, 3):
            M = [[Fr(t * t), Fr(t), Fr(1), Fr(l)] for t, l in S]
            ok = True
            for i in range(3):
                pr = next((r for r in range(i, 3) if M[r][i] != 0), None)
                if pr is None:
                    ok = False
                    break
                M[i], M[pr] = M[pr], M[i]
                M[i] = [v / M[i][i] for v in M[i]]
                for r in range(3):
                    if r != i:
                        f = M[r][i]
                        M[r] = [a - f * b for a, b in zip(M[r], M[i])]
            if not ok:
                continue
            a, b, c = [M[i][3] for i in range(3)]
            if any(v.denominator != 1 for v in (a, b, c)) or a <= 0:
                continue
            n = sum(a * t * t + b * t + c == l for t, l in pts)
            if best is None or n > best[0]:
                best = (n, int(a), int(b), int(c))
        par[k] = best[1:]
    res = []
    for k, l in o['targets']:
        a, b, c = par[k]
        r = math.isqrt(b * b - 4 * a * (c - l))
        res.append([t for t in ((-b + r) // (2 * a), (-b - r) // (2 * a)) if 0 <= t < 100000 and a * t * t + b * t + c == l][0])
    return ','.join(map(str, res))


@reg('Composite Register')
def compreg(cs):
    o = J0(cs)
    p = 257
    P = o['probes']
    n = 6
    rnd = random.Random(0)
    while True:
        M = gsolve([x + [1] + y for x, y in rnd.sample(P, 7)], p, 7)
        if M is None:
            continue
        Wt = [[M[i][r] for i in range(7)] for r in range(n)]

        def f(x):
            return [(sum(Wt[r][i] * x[i] for i in range(6)) + Wt[r][6]) % p for r in range(n)]
        if sum(f(x) == y for x, y in P) >= len(P) - 5:
            break
    A, b = [row[:6] for row in Wt], [row[6] for row in Wt]
    Ai = gsolve([A[r] + [int(r == j) for j in range(n)] for r in range(n)], p, 6)
    msg = b''
    for y in o['target']:
        msg += bytes(sum(Ai[r][i] * (y[i] - b[i]) for i in range(n)) % p for r in range(n))
    return msg.rstrip(b'\0').decode()


@reg('Triangular Function')
def triangular(cs):
    o = J0(cs)
    W, P = o['width'], o['probes']

    def bit(v, i):
        return (v >> i) & 1
    model = []
    for i in range(W):
        found = []
        for pr in (list(itertools.combinations(range(i), 2)) if i >= 2 else [None]):
            rows = []
            for x, y in P:
                t = bit(y, i) ^ bit(x, i)
                if pr:
                    t ^= bit(x, pr[0]) & bit(x, pr[1])
                rows.append((1 | sum(bit(x, j) << (j + 1) for j in range(i)), t))
            s = gf2_solve(rows, i + 1)
            if s and s != 'under':
                found.append((pr, s))
        model.append(found[0])

    def inv(y):
        x = 0
        for i, (pr, s) in enumerate(model):
            v = bit(y, i) ^ s[0] ^ (sum(s[j + 1] & bit(x, j) for j in range(i)) & 1)
            if pr:
                v ^= bit(x, pr[0]) & bit(x, pr[1])
            x |= v << i
        return x
    return b''.join(inv(t).to_bytes(3, 'little') for t in o['target']).rstrip(b'\0').decode()


@reg('Serial Operators')
def serialops(cs):
    o = J0(cs)
    p = o['p']
    pts = {}
    for L, x, y in o['probes']:
        pts.setdefault(L, []).append((x, y))
    F = {}
    for L, ps in pts.items():
        v = Counter()
        for (x1, y1), (x2, y2) in itertools.combinations(ps, 2):
            a = (y1 - y2) * pow(x1 - x2, -1, p) % p
            v[(a, (y1 - a * x1) % p)] += 1
        F[L] = v.most_common(1)[0][0]
    S = o['terminal']
    for L in reversed(o['program']):
        a, b = F[L]
        S = (S - b) * pow(a, -1, p) % p
    return str(S)


@reg('Anisotropic Survey')
def anisotropic(cs):
    o = J0(cs)
    B, U = o['base'], o['unlabelled']
    best = None
    for sw in (0, 1):
        for sx in range(2, 7):
            for sy in range(2, 7):
                for gx in (1, -1):
                    for gy in (1, -1):
                        cnt = Counter()
                        for l, x, y in B:
                            if sw:
                                x, y = y, x
                            for u, v in U:
                                cnt[(u - gx * sx * x, v - gy * sy * y)] += 1
                        t, n = cnt.most_common(1)[0]
                        if best is None or n > best[0]:
                            best = (n, sw, sx, sy, gx, gy, t)
    n, sw, sx, sy, gx, gy, (tx, ty) = best
    Us = set(map(tuple, U))
    lab = []
    for l, x, y in B:
        if sw:
            x, y = y, x
        if (gx * sx * x + tx, gy * sy * y + ty) in Us:
            lab.append(l)
    return ','.join(sorted(lab))


@reg('Coupled Placement')
def placement(cs):
    o = J0(cs)
    n = len(o['sites'])
    D, P, I = o['distance'], o['placement'], o['interaction']
    m = cp_model.CpModel()
    x = [[m.NewBoolVar('') if P[i][s] is not None else None for s in range(n)] for i in range(n)]
    for i in range(n):
        m.AddExactlyOne([v for v in x[i] if v is not None])
    for s in range(n):
        m.AddAtMostOne([x[i][s] for i in range(n) if x[i][s] is not None])
    terms = [P[i][s] * x[i][s] for i in range(n) for s in range(n) if x[i][s] is not None]
    for i in range(n):
        for j in range(i):
            if I[i][j] == 0:
                continue
            for s in range(n):
                for t in range(n):
                    if s == t or x[i][s] is None or x[j][t] is None or D[s][t] == 0:
                        continue
                    y = m.NewBoolVar('')
                    m.AddBoolOr([x[i][s].Not(), x[j][t].Not(), y])
                    terms.append(I[i][j] * D[s][t] * y)
    m.Minimize(sum(terms))
    sv, _ = cpsat(m)
    asg = [next(s for s in range(n) if x[i][s] is not None and sv.Value(x[i][s])) for i in range(n)]
    cost = sum(P[i][asg[i]] for i in range(n)) + sum(I[i][j] * D[asg[i]][asg[j]] for i in range(n) for j in range(i))
    return ','.join(map(str, asg)) + f'|{cost}'


@reg('Subset Transcript')
def subset(cs):
    o = J0(cs)
    W = o['weights']
    n = len(W)
    h = n // 2

    def enum(idx):
        res = [(0, 0, 0)]
        for i in idx:
            res += [(s + W[i], q + (i + 1) ** 3, m | 1 << i) for s, q, m in res]
        return res
    R = {}
    for s, q, m in enum(range(h, n)):
        R.setdefault((s, q), []).append(m)
    for s, q, m in enum(range(h)):
        for m2 in R.get((o['sum'] - s, o['check'] - q), []):
            st = ','.join(str(i) for i in range(n) if (m | m2) >> i & 1)
            if sha(st) == o['answer_sha256']:
                return st


@reg('Latent Channel')
def viterbi(cs):
    o = J0(cs)
    S, T, Em, Ob = o['states'], o['transition_cost'], o['emission_cost'], o['observations']
    m = len(S)
    best = [(Em[s][Ob[-1]], S[s]) if s == o['terminal'] else None for s in range(m)]
    for t in range(len(Ob) - 2, -1, -1):
        nb = []
        for s in range(m):
            v = min((T[s][u] + best[u][0], best[u][1]) for u in range(m) if best[u])
            nb.append((v[0] + Em[s][Ob[t]], S[s] + v[1]))
        best = nb
    r = min((T[o['start']][s] + best[s][0], best[s][1]) for s in range(m))
    return f'{r[0]}|{r[1]}'


@reg('Overlapping Export')
def overlapping(cs):
    o = J0(cs)
    src = {}
    for st, r, fr in o['records']:
        f = fr[-r:] + fr[:-r] if r else fr
        for k, v in enumerate(f):
            src[(st + k) % 101] = v
    return ','.join(str(src[i]) for i in o['indices'])


@reg('Single-Pass Itinerary')
def itinerary(cs):
    o = J0(cs)
    C = o['costs']
    n = len(C)
    pre = {}
    for a, b in o['precedence']:
        pre[b] = pre.get(b, 0) | 1 << a
    FULL = (1 << n) - 1

    @lru_cache(None)
    def f(mask, v):
        if mask == FULL:
            return (0, ()) if v == n - 1 else None
        best = None
        for u in range(n):
            if mask >> u & 1 or C[v][u] is None:
                continue
            if u == n - 1 and mask | 1 << u != FULL:
                continue
            if pre.get(u, 0) & ~mask:
                continue
            r = f(mask | 1 << u, u)
            if r is not None:
                val = (C[v][u] + r[0], (u,) + r[1])
                if best is None or val < best:
                    best = val
        return best
    r = f(1, 0)
    return f'{r[0]}|' + ','.join(map(str, (0,) + r[1]))


@reg('Red Dispatch: Shared Rig')
def dispatch(cs):
    o = J0(cs)
    Jb, Cr = o['jobs'], o['crews']
    nJ, nC = len(Jb), len(Cr)
    opts = []
    for ci, cr in enumerate(Cr):
        L = []
        for a in range(nJ):
            for b in range(nJ):
                if a == b or o['fees'][ci][a] is None or o['fees'][ci][b] is None:
                    continue
                it = o['initial_travel'][ci][a]
                s1 = max(Jb[a]['earliest'], cr['ready'] + it)
                f1 = s1 + Jb[a]['duration']
                if f1 > Jb[a]['latest_finish']:
                    continue
                s2 = max(Jb[b]['earliest'], f1 + o['transfer_time'][a][b])
                f2 = s2 + Jb[b]['duration']
                if f2 > Jb[b]['latest_finish']:
                    continue
                cost = o['fees'][ci][a] + o['fees'][ci][b] + o['transfer_fee'][a][b] + it * o['travel_charge']
                rig = set()
                if Jb[a]['equipment']:
                    rig |= set(range(s1, f1))
                if Jb[b]['equipment']:
                    rig |= set(range(s2, f2))
                L.append((a, b, cost, rig))
        opts.append(L)
    Tmax = max(t for L in opts for *_, r in L for t in r) + 1

    def build(fix):
        m = cp_model.CpModel()
        y = [[m.NewBoolVar('') for _ in L] for L in opts]
        for ci in range(nC):
            m.AddExactlyOne(y[ci])
        for j in range(nJ):
            m.AddExactlyOne([y[ci][k] for ci in range(nC) for k, (a, b, _, _) in enumerate(opts[ci]) if j in (a, b)])
        for t in range(Tmax):
            v = [y[ci][k] for ci in range(nC) for k, (_, _, _, r) in enumerate(opts[ci]) if t in r]
            if len(v) > 1:
                m.AddAtMostOne(v)
        for ci, k in fix.items():
            m.Add(y[ci][k] == 1)
        m.Minimize(sum(opts[ci][k][2] * y[ci][k] for ci in range(nC) for k in range(len(opts[ci]))))
        s, r = cpsat(m)
        return s.ObjectiveValue() if r == cp_model.OPTIMAL else None
    opt = build({})
    fix = {}
    for ci in range(nC):
        for k in sorted(range(len(opts[ci])), key=lambda k: (opts[ci][k][0], opts[ci][k][1])):
            if build({**fix, ci: k}) == opt:
                fix[ci] = k
                break
    return '|'.join(f"{Cr[ci]['id']}:{Jb[opts[ci][fix[ci]][0]]['id']}>{Jb[opts[ci][fix[ci]][1]]['id']}"
                    for ci in range(nC)) + f'|{int(opt)}'


@reg('Copper Ledger: Split Settlement')
def ledger(cs):
    ob = J(cs)
    BL, CL, ME = ob['balances.json'], ob['clearing.json'], ob['merchant.json']
    rates = CL['rates']

    def conv(r, a):
        return (2 * rates[r][0] * a + rates[r][1]) // (2 * rates[r][1])
    off = {t: Counter(x['raw'] - x['trusted'] for x in CL['clock_calibration'] if x['terminal'] == t).most_common(1)[0][0]
           for t in {x['terminal'] for x in CL['clock_calibration']}}

    def dedup(lst):
        return list({x['id']: x for x in lst}.values())
    pays, cred, refs = dedup(ME['events']), dedup(CL['credits']), dedup(ME['refunds'])
    G, H = defaultdict(list), defaultdict(list)
    for p in pays:
        G[(p['terminal'], p['auth'], p['rate'], conv(p['rate'], p['minor']))].append(p)
    for c in cred:
        H[(c['terminal'], c['auth'], c['rate'], c['settled_minor'])].append(dict(c, t=c['raw_time'] - off[c['terminal']]))
    match = {}
    for k, ps in G.items():
        for p, c in zip(sorted(ps, key=lambda p: (p['time'], p['id'])), sorted(H.get(k, []), key=lambda c: (c['t'], c['id']))):
            match[p['id']] = c
    bal = dict(BL['opening'])
    P = {p['id']: p for p in pays}
    for p in pays:
        c = match[p['id']]
        bal[p['source']] -= p['minor']
        bal[c['destination']] += c['settled_minor']
    for r in refs:
        p = P[r['payment']]
        c = match[p['id']]
        bal[p['source']] += r['minor']
        bal[c['destination']] -= conv(p['rate'], r['minor'])
    diff = {a: BL['reported_close'][a] - bal[a] for a in bal if BL['reported_close'][a] != bal[a]}
    return ','.join(f'{a}:{v}' for a, v in sorted(diff.items()))


@reg('Column Cipher')
def colcipher(cs):
    o = J0(cs)
    B = 7
    blocks = [(p[k:k + B], q[k:k + B]) for p, q in o['probes'] for k in range(0, len(p), B)]

    def consistent(pairs):
        m, r = {}, {}
        for a, b in pairs:
            if m.setdefault(a, b) != b or r.setdefault(b, a) != a:
                return False
        return True
    comp = [[consistent([(pb[i], cb[j]) for pb, cb in blocks]) for j in range(B)] for i in range(B)]
    perm = next(pm for pm in itertools.permutations(range(B)) if all(comp[pm[j]][j] for j in range(B))
                and consistent([(pb[pm[j]], cb[j]) for pb, cb in blocks for j in range(B)]))
    sub = {}
    for pb, cb in blocks:
        for j in range(B):
            sub[cb[j]] = pb[perm[j]]
    t = o['target']
    out = ''
    for k in range(0, len(t), B):
        pb = ['?'] * B
        for j, ch in enumerate(t[k:k + B]):
            pb[perm[j]] = sub.get(ch, '?')
        out += ''.join(pb)
    return out[:o['length']]


@reg('Last Logbook: Anonymous Media')
def logbook(cs):
    ob = J(cs)
    H = ob['headers.json']
    off = {m: Counter(x['raw'] - x['trusted'] for x in H['clock_calibration'] if x['medium'] == m).most_common(1)[0][0]
           for m in ('amber', 'obsidian')}
    FA = [(f['raw_time'] - off['amber'], f['fragment']) for f in ob['amber.json']['fragments']]
    FO = [(f['raw_time'] - off['obsidian'], f['fragment']) for f in ob['obsidian.json']['fragments']]
    bypar = {}
    for h in H['headers']:
        for a in [f for t, f in FA if abs(t - h['time']) <= 2]:
            for b in [f for t, f in FO if abs(t - h['time']) <= 2]:
                pl = a + b
                if hashlib.sha256(f"{h['id']}|{h['sequence']}|{h['time']}|{pl}|{h['parent']}".encode()).hexdigest() == h['digest']:
                    bypar.setdefault((h['parent'], h['sequence']), []).append((h, pl))
    chains = []

    def dfs(par, seq, acc):
        if seq == H['records']:
            if par == H['terminal']:
                chains.append(acc)
            return
        for h, pl in bypar.get((par, seq), []):
            dfs(h['digest'], seq + 1, acc + [(h, pl)])
    dfs(H['genesis'], 0, [])
    ch = chains[0]
    return ','.join(h['id'] for h, _ in ch) + '|' + hashlib.sha256(''.join(pl for _, pl in ch).encode()).hexdigest()


def dispatch_key(h):
    dp = {(0, 0): (0, ())}
    for lay in h['layers']:
        nd = {}
        for (n, c), (r, p) in dp.items():
            for a, b, co, re in lay:
                if a == n and c + co <= h['budget']:
                    k, v = (b, c + co), (r + re, p + (b,))
                    if k not in nd or v[0] > nd[k][0] or (v[0] == nd[k][0] and v[1] < nd[k][1]):
                        nd[k] = v
        dp = nd
    _, p = min(dp.values(), key=lambda v: (-v[0], v[1]))
    return ''.join(h['glyphs'][i][d] for i, d in enumerate(p))


def main(path):
    L = open(path).read().split('\n')
    head = json.loads(L[0])
    rec = {int(l.split('|', 1)[0]): l.split('|', 1)[1] for l in L[1:] if l}
    prev = dispatch_key(head)
    print('dispatch:', prev, flush=True)
    for n in sorted(rec):
        c = base64.b85decode(rec[n])
        ks = hashlib.shake_256(b'WP' + n.to_bytes(4, 'big') + prev.encode()).digest(len(c))
        data = zlib.decompress(bytes(a ^ b for a, b in zip(c, ks)))
        if n == max(rec):
            print(data.decode())
            return
        cases = json.loads(data)['cases']
        ans = [REG[cs['record']](cs) for cs in cases]
        print(f'record {n:2d}:', ' / '.join(cs['record'] for cs in cases), flush=True)
        prev = '\n'.join(ans)


if __name__ == '__main__':
    main(sys.argv[1])
