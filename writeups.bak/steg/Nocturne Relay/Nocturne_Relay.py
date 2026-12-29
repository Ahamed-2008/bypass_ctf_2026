import base64
import collections
import hashlib
import itertools
import json
import operator
import random
import struct
import sys
import time
import zlib
from fractions import Fraction as Fr

import numpy as np
from ortools.sat.python import cp_model
from scipy.optimize import Bounds, LinearConstraint as LC, milp
from scipy.spatial import cKDTree
from sympy import isprime, sqrt_mod

sys.setrecursionlimit(20000)
random.seed(1)
SOLVERS = {}


def solves(title):
    def register(fn):
        SOLVERS[title] = fn
        return fn
    return register


def riff_chunks(blob):
    out, p = {}, 12
    while p + 8 <= len(blob):
        size = struct.unpack('<I', blob[p + 4:p + 8])[0]
        out[blob[p:p + 4].decode()] = blob[p + 8:p + 8 + size]
        p += 8 + size + (size & 1)
    return out


def demodulate(pcm):
    x = np.frombuffer(pcm, '<i2').reshape(-1, 2).astype(float)
    streams = [(x[:, 0] + x[:, 1]) / 2, (x[:, 0] - x[:, 1]) / 2]
    tones = np.array([697, 770, 852, 941, 1209, 1336, 1477, 1633]) / 1.025
    keys = '123A456B789C*0#D'
    active = np.convolve(streams[1] != 0, np.ones(41), 'same') > 5
    edges = np.flatnonzero(np.diff(np.r_[0, active.astype(int), 0]))
    regions = [(a + 20, z - 20) for a, z in zip(edges[::2], edges[1::2])
               if z - a > 400]
    basis = {}
    for n in (492, 615):
        t = 2 * np.pi * np.arange(n) / 8000
        for lo in range(4):
            for hi in range(4, 8):
                m = np.stack([f(tones[i] * t) for i in (lo, hi)
                              for f in (np.cos, np.sin)], 1)
                basis[n, lo * 4 + hi - 4] = np.linalg.qr(m)[0].T

    def fit(s):
        return min((s @ s - np.sum((basis[len(s), k] @ s) ** 2), keys[k])
                   for k in range(16))

    out = []
    for a, z in regions:
        k = round((z - a) / 123)
        cost, back = [0] + [1e99] * k, [None] * (k + 1)
        for i in range(k):
            if cost[i] == 1e99:
                continue
            for n in (4, 5):
                if i + n > k:
                    continue
                t = a + 123 * i
                (ea, ca), (eb, cb) = (fit(s[t:t + 123 * n]) for s in streams)
                if cost[i] + ea + eb < cost[i + n]:
                    cost[i + n] = cost[i] + ea + eb
                    back[i + n] = (i, ca, cb)
        syms = []
        while k:
            k, ca, cb = back[k]
            syms.append((ca, cb))
        out.append([''.join(s) for s in zip(*syms[::-1])])
    return out


def recover_dispatch(pcm):
    pilot, *packets = demodulate(pcm)
    print('pilot A', pilot[0], 'distinct', len(set(pilot[0])))
    print('pilot B', pilot[1], 'distinct', len(set(pilot[1])))
    table = {c: i for i, c in enumerate(pilot[1])}
    parts, fixed = collections.defaultdict(set), 0
    for _, stream in packets:
        v = [table[c] for c in stream]
        assert v[:6] == [0xD, 0xA, 0xB, 0xC, 0xA, 1]
        n = v[6] * 256 + v[7] * 16 + v[8]
        bits = [q >> s & 1 for q in v[9:] for s in (3, 2, 1, 0)][:14 * n]
        nib = []
        for w in np.array(bits).reshape(7, 2 * n).T.tolist():
            s = ((w[0] ^ w[2] ^ w[4] ^ w[6]) | (w[1] ^ w[2] ^ w[5] ^ w[6]) << 1
                 | (w[3] ^ w[4] ^ w[5] ^ w[6]) << 2)
            if s:
                w[s - 1] ^= 1
                fixed += 1
            nib.append(w[2] << 3 | w[4] << 2 | w[5] << 1 | w[6])
        pkt = bytes(nib[i] << 4 | nib[i + 1] for i in range(0, 2 * n, 2))
        assert pkt[:2] == b'NR'
        assert zlib.crc32(pkt[:-4]) == int.from_bytes(pkt[-4:], 'big')
        stream_crc = int.from_bytes(pkt[4:8], 'big')
        parts[pkt[2]].add(pkt[9:9 + pkt[8]])
    print('packets', len(packets), 'versions per index',
          {i: len(parts[i]) for i in sorted(parts)}, 'bits corrected', fixed)
    hits = [zlib.decompress(b''.join(c))
            for c in itertools.product(*[sorted(parts[i]) for i in sorted(parts)])
            if zlib.crc32(b''.join(c)) == stream_crc]
    assert len(hits) == 1
    return hits[0]


def solve_mod(rows,p,n):
    """rows: n coeffs + rhs; returns unique solution or None"""
    rows=[[v%p for v in r] for r in rows];r=0
    for c in range(n):
        k=next((i for i in range(r,len(rows)) if rows[i][c]),None)
        if k is None: return None
        rows[r],rows[k]=rows[k],rows[r];iv=pow(rows[r][c],-1,p);rows[r]=[v*iv%p for v in rows[r]]
        for i in range(len(rows)):
            if i!=r and rows[i][c]: f=rows[i][c];rows[i]=[(u-f*v)%p for u,v in zip(rows[i],rows[r])]
        r+=1
    if any(q[n] for q in rows[n:]): return None
    return [rows[i][n] for i in range(n)]


@solves('Unwritten Parities')
def unwritten_parities(ob):
    j = ob[0]['json']
    N = 169
    rows = []
    for k, v in j['known'].items():
        rows.append(1 << int(k) | v << N)
    for q in j['parities']:
        m = 0
        for c in q['cells']:
            m ^= 1 << c
        rows.append(m | q['parity'] << N)
    piv = {}
    for m in rows:
        for b_ in range(N):
            if m >> b_ & 1:
                if b_ in piv:
                    m ^= piv[b_]
                else:
                    piv[b_] = m
                    break
        else:
            assert not m
    sol = [0] * N
    for b_ in sorted(piv, reverse=True):
        m = piv[b_]
        v = m >> N & 1
        for c in range(b_ + 1, N):
            v ^= m >> c & 1 & sol[c]
        sol[b_] = v
    A = ''.join(map(str, sol))
    return A


@solves('Carry Cipher')
def carry_cipher(ob):
    j = ob[0]['json']
    p = 257

    def lin(rows, p, n):
        rows = [r[:] for r in rows]
        r = 0
        for c in range(n):
            k = next((i for i in range(r, len(rows)) if rows[i][c] % p))
            rows[r], rows[k] = (rows[k], rows[r])
            iv = pow(rows[r][c], -1, p)
            rows[r] = [v * iv % p for v in rows[r]]
            for i in range(len(rows)):
                if i != r:
                    f = rows[i][c]
                    rows[i] = [(u - f * v) % p for u, v in zip(rows[i], rows[r])]
            r += 1
        assert all((q[n] % p == 0 for q in rows[n:]))
        return [rows[i][n] for i in range(n)]
    rows = []
    for X, Y in j['probes']:
        k, c = (1, 0)
        for x, y in zip(X, Y):
            rows.append([x, 1, k, (y - c) % p])
            k = 3 * k % p
            c = (3 * c + 5 * x + y) % p
    a, b_, S = lin(rows, p, 3)
    m = []
    for y in j['target']:
        x = (y - b_ - S) * pow(a, -1, p) % p
        m.append(x)
        S = (3 * S + 5 * x + y) % p
    B = ''.join(map(chr, m))
    return B


@solves('Cold Constellation: Twin Plates')
def cold_constellation_twin_plates(ob):
    sys.setrecursionlimit(10000)
    cat = ob[0]['json']['stars']
    j = ob[1]['json']
    ids = [c[0] for c in cat]
    C = {c[0]: complex(c[1], c[2]) for c in cat}
    det = np.array(j['detected_stars'], float)
    f = [complex(*q) for q in j['fiducials']]
    cand = j['possible_fiducial_ids']
    allz = np.array([C[i] for i in ids])
    cz = np.array([C[i] for i in cand])
    T = cKDTree(det)
    lo, hi = j['scale_bounds']
    best = []
    P = lambda z: np.c_[z.real, z.imag]
    for refl in (0, 1):
        zz = np.conj(cz) if refl else cz
        az = np.conj(allz) if refl else allz
        for a in range(60):
            for b_ in range(60):
                if a == b_:
                    continue
                m = (f[1] - f[0]) / (zz[b_] - zz[a])
                if not lo * 0.98 <= abs(m) <= hi * 1.02:
                    continue
                t = f[0] - m * zz[a]
                w = m * zz + t
                idx = [int(np.argmin(abs(w - q))) for q in f]
                if max((abs(w[i] - q) for i, q in zip(idx, f))) > 25 or len(set(idx)) < 5:
                    continue
                for tol in (25, 10, 4, 4, 4):
                    d, k = T.query(P(m * az + t))
                    s = np.flatnonzero(d <= tol)
                    X = np.r_[zz[idx], az[s]]
                    Y = np.r_[np.array(f), det[k[s]] @ [1, 1j]]
                    M = np.c_[X, np.ones(len(X))]
                    m, t = np.linalg.lstsq(M, Y, rcond=None)[0]
                d, k = T.query(P(m * az + t))
                s = np.flatnonzero(d <= 4)
                best.append((len(s), refl, abs(m), tuple(sorted((cand[i] for i in idx))), tuple((ids[i] for i in s)), len(set(k[s])), d[s].max(initial=0)))
    best = sorted(set(best), reverse=True)
    for q in best[:4]:
        pass
    b0 = best[0]
    A = ','.join(sorted(b0[4])) + '|' + ','.join(b0[3])
    return A


@solves('Circular Bloom: Repeated Islands')
def circular_bloom_repeated_islands(ob):
    j = ob[1]['json']
    br = ob[0]['json']['bridges']
    L = j['length']
    k = j['k']
    rc = lambda s: s[::-1].translate(str.maketrans('ACGT', 'TGCA'))
    can = lambda s: min(s, rc(s))
    c = collections.Counter(map(can, j['reads']))
    mult = {s: round(n / j['nominal_depth']) for s, n in c.items()}
    mult = {s: v for s, v in mult.items() if v}

    def solve(anchor):
        out = []
        rem = dict(mult)
        rem[can(anchor)] -= 1
        seq = [anchor]

        def nxt(s):
            return [s[1:] + x for x in 'ACGT' if rem.get(can(s[1:] + x), 0) > 0]
        its = [iter(nxt(anchor))]
        n = 0
        while its:
            if len(seq) == L and seq[-1][1:] == anchor[:-1]:
                out.append(''.join((q[0] for q in seq)))
            s = next(its[-1], None)
            n += 1
            if n > 50000000.0:
                break
            if s is None:
                its.pop()
                q = seq.pop()
                rem[can(q)] += 1
                continue
            if rem[can(s)] <= 0:
                continue
            rem[can(s)] -= 1
            seq.append(s)
            its.append(iter(nxt(s)))
        return out

    def good(s):
        d = s + s
        w = [d[i:i + k] for i in range(L)]
        S = collections.defaultdict(list)
        for i, q in enumerate(w):
            S[q].append(i)
        for b_ in br:
            D = b_['start_distance']
            l, r = (b_['left'], b_['right'])
            if not any((w[(i + D) % L] == r for i in S[l])) and (not any((w[(i + D) % L] == rc(l) for i in S[rc(r)]))):
                return False
        return True
    o = set(solve(j['anchor']))
    g = [s for s in o if good(s)]
    if g:
        return g[0]


@solves('Broken Telegraph: Lost Codebook')
def broken_telegraph_lost_codebook(ob):
    j = ob[0]['json']
    bits = [int(c) for c in j['transmitted_bits']]
    N = len(bits)
    L = j['lanes']
    order = [i for l in range(L) for i in range(l, N, L)]
    miss = sorted((c for c, v in j['partial_lengths'].items() if v is None))

    def bursts(w):
        return [(s, l) for l in j['burst_lengths'] for s in range(w[0], w[1] - l + 1)]
    strs = []
    for b1 in bursts(j['burst_windows'][0]):
        for b2 in bursts(j['burst_windows'][1]):
            t = bits[:]
            for s, l in (b1, b2):
                for i in range(s, s + l):
                    t[i] ^= 1
            r = [0] * N
            for i, o in enumerate(order):
                r[o] = t[i]
            strs.append((b1, b2, ''.join(map(str, r))))
    sols = set()
    for pm in set(itertools.permutations(j['erased_length_multiset'])):
        ln = dict(j['partial_lengths'])
        ln.update(zip(miss, pm))
        code = 0
        pl = 0
        tab = {}
        for l, c in sorted(((l, c) for c, l in ln.items())):
            if pl:
                code = code << l - pl
            pl = l
            tab[format(code, f'0{l}b')] = c
            code += 1
        for b1, b2, s in strs:
            o = []
            p = 0
            while p < N:
                for l in range(1, 9):
                    if s[p:p + l] in tab and p + l <= N:
                        o.append(tab[s[p:p + l]])
                        p += l
                        break
                else:
                    break
            if p == N and len(o) == j['plaintext_length'] and (zlib.crc32(''.join(o).encode()) == j['crc32']):
                sols.add(''.join(o) + '|' + f'{b1[0]}:{b1[1]},{b2[0]}:{b2[1]}|' + ','.join((f'{c}:{ln[c]}' for c in miss)))
    return sols.pop()


@solves('Nonlinear Parity')
def nonlinear_parity(ob):
    j = ob[0]['json']
    ex = j['examples']
    mons = [0] + [1 << i for i in range(8)] + [1 << a | 1 << b_ for a in range(8) for b_ in range(a)]
    row = lambda x: sum(((x & m == m) << i for i, m in enumerate(mons)))
    R = [row(x) for x, _ in ex]
    fs = []
    random.seed(1)
    for o in range(8):
        Y = [y >> o & 1 for _, y in ex]
        best = (0,)
        for _ in range(4000):
            idx = random.sample(range(len(ex)), len(ex))
            piv = {}
            for i in idx:
                v = R[i] | Y[i] << 37
                for b_ in range(37):
                    if v >> b_ & 1:
                        if b_ in piv:
                            v ^= piv[b_]
                        else:
                            piv[b_] = v
                            break
                if len(piv) == 37:
                    break
            c = 0
            for b_ in range(36, -1, -1):
                v = piv[b_]
                if bin(v & c & (1 << 37) - 1).count('1') + (v >> 37) & 1:
                    c |= 1 << b_
            s = sum((bin(r & c).count('1') & 1 == y for r, y in zip(R, Y)))
            if s > best[0]:
                best = (s, c)
        fs.append(best[1])
    P = [sum(((bin(row(x) & c).count('1') & 1) << o for o, c in enumerate(fs))) for x in range(256)]
    m = bytes((P.index(c) for c in j['ciphertext']))
    return m.decode() + '|' + bytes(P).hex()


@solves('Two Half-Rounds')
def two_half_rounds(ob):
    j = ob[0]['json']

    def go(hiL):
        F = {}
        G = {}
        ok = True
        sp = (lambda v: (v >> 4, v & 15)) if hiL else lambda v: (v & 15, v >> 4)
        for x, y in j['probes']:
            L, R = sp(x)
            l, r = sp(y)
            ok &= F.setdefault(R, L ^ l) == L ^ l
            ok &= G.setdefault(l, R ^ r) == R ^ r
        if not ok:
            return
        o = []
        for y in j['target']:
            l, r = sp(y)
            R = r ^ G[l]
            L = l ^ F[R]
            o.append(L << 4 | R if hiL else R << 4 | L)
        return bytes(o).decode('latin1')
    A = [go(1), go(0)]
    A = next((a for a in A if a))
    return A


@solves('Sheared Codebook')
def sheared_codebook(ob):
    c = ob[0]['json']
    t = ob[1]['json']

    def enc(n):
        d = [n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1]
        w = [0] * 7
        w[2], w[4], w[5], w[6] = d
        w[0] = w[2] ^ w[4] ^ w[6]
        w[1] = w[2] ^ w[5] ^ w[6]
        w[3] = w[4] ^ w[5] ^ w[6]
        return w
    pm = []
    pol = []
    for i in range(7):
        b_ = sorted(((sum((enc(n)[k] ^ p == o[i] for n, o in t['training'])), k, p) for k in range(7) for p in (0, 1)), reverse=True)
        pm.append(b_[0][1])
        pol.append(b_[0][2])
    W_ = c['word_count']
    tag = {q['tag']: q['actual_plane'] for q in t['plane_tags']}

    def dec4(planes):
        nib = []
        for w in range(W_):
            v = [0] * 7
            for i in range(7):
                v[pm[i]] = planes[i][w] ^ pol[i]
            s = v[0] ^ v[2] ^ v[4] ^ v[6] | (v[1] ^ v[2] ^ v[5] ^ v[6]) << 1 | (v[3] ^ v[4] ^ v[5] ^ v[6]) << 2
            if s:
                v[s - 1] ^= 1
            nib.append(v[2] << 3 | v[4] << 2 | v[5] << 1 | v[6])
        return bytes((nib[i] << 4 | nib[i + 1] for i in range(0, W_, 2)))
    pl = [None] * 7
    b_ = list(map(int, c['bits']))
    for i, tg in enumerate(c['planes']):
        pl[tag[tg]] = b_[i * W_:(i + 1) * W_]
    m = dec4(pl)
    return m[:-4].decode() + '|' + ','.join(map(str, pm)) + '|' + ''.join(map(str, pol))


@solves('Residue Chronicle')
def residue_chronicle(ob):
    c = ob[0]['json']
    t = ob[1]['json']['channels']
    res = []
    for r, ch in zip(c['records'], t):
        assert r['channel'] == ch['channel']
        p = ch['modulus']
        V = ch['test_vectors']
        best = (0,)
        for (x, y), (u, v) in itertools.combinations(V, 2):
            if (x - u) % p == 0:
                continue
            g = (y - v) * pow(x - u, -1, p) % p
            b_ = (y - g * x) % p
            s = sum(((g * q + b_ - w) % p == 0 for q, w in V))
            best = max(best, (s, g, b_))
        assert best[0] == len(V) - 2
        res.append((p, (r['captured'] - best[2]) * pow(best[1], -1, p) % p, r['channel']))
    random.seed(0)
    while 1:
        S = random.sample(res, 17)
        M = 1
        x = 0
        for p, r, _ in S:
            x += M * ((r - x) * pow(M, -1, p) % p)
            M *= p
        if x < 2 ** c['bit_limit']:
            break
    bad = [n for p, r, n in res if x % p != r]
    return f'{x}|' + ','.join(sorted(bad))


@solves('Polyform Foundry')
def polyform_foundry(ob):
    j = ob[0]['json']
    W_, H = (j['width'], j['height'])
    hol = {tuple(h) for h in j['holes']}
    free = {(x_, y) for x_ in range(W_) for y in range(H)} - hol
    opt = []
    for n, cs in j['pieces'].items():
        seen = set()
        an = tuple(j['anchors'][n])
        for k in range(8):
            q = [(a, b_) if not k & 4 else (b_, a) for a, b_ in cs]
            q = [(a * (1 - 2 * (k & 1)), b_ * (1 - (k & 2))) for a, b_ in q]
            for a, b_ in q:
                s = frozenset(((an[0] + u - a, an[1] + v - b_) for u, v in q))
                if s <= free:
                    seen.add(s)
        opt += [(n, s) for s in seen]
    sols = []

    def rec_(opt, left, names, cur):
        if not left and (not names):
            sols.append(cur)
            return
        cons = {('c', q): 0 for q in left}
        cons.update({('n', n): 0 for n in names})
        for n, s in opt:
            cons['n', n] += 1
            for q in s:
                cons['c', q] += 1
        k = min(cons, key=cons.get)
        if not cons[k]:
            return
        for n, s in opt:
            if k[0] == 'n' and k[1] == n or (k[0] == 'c' and k[1] in s):
                rec_([(a, b_) for a, b_ in opt if a != n and (not b_ & s)], left - s, names - {n}, cur + [(n, s)])
    rec_(opt, frozenset(free), frozenset(j['pieces']), [])
    B = '|'.join((n + ':' + ','.join((f'{a}.{b_}' for a, b_ in sorted(s, key=lambda q: (q[1], q[0])))) for n, s in sorted(sols[0])))
    return B


@solves('Unglossed Register')
def unglossed_register(ob):
    j = ob[0]['json']
    Y = j['symbols']
    D = {s: None for s in Y}

    def splits(e):
        return [(e[:a], e[a:a + b_], e[a + b_:]) for a in (2, 3, 4) for b_ in (2, 3, 4) if 2 <= len(e) - a - b_ <= 4]
    while 1:
        old = {s: len(v) if v else 0 for s, v in D.items()}
        for e in j['examples']:
            ok = [sp for sp in splits(e['encoded']) if all((D[g] is None or w in D[g] for g, w in zip(e['gloss'], sp)))]
            for i, g in enumerate(e['gloss']):
                S = {sp[i] for sp in ok}
                D[g] = S if D[g] is None else D[g] & S
        fx = {next(iter(v)) for v in D.values() if len(v) == 1}
        for s in D:
            if len(D[s]) > 1:
                D[s] = {w for w in D[s] if not any((w.startswith(f) or f.startswith(w) for f in fx))}
        if {s: len(v) for s, v in D.items()} == old:
            break
    inv = {next(iter(v)): s for s, v in D.items()}
    l = ob[1]['json']
    e = l['encoded']
    o = ''
    p = 0
    while p < len(e):
        k = next((k for k in (2, 3, 4) if e[p:p + k] in inv))
        o += inv[e[p:p + k]]
        p += k
    A = o + '|' + ','.join((next(iter(D[s])) for s in Y))
    return A


@solves('Trellis Echo')
def trellis_echo(ob):
    c = ob[0]['json']
    t = ob[1]['json']['training']

    def xs(b_):
        h = 0
        o = []
        for q in b_:
            x = h << 1 | q
            o.append(x)
            h = x & 15
        return o
    par = lambda v: bin(v).count('1') & 1
    ms = []
    for ch in range(3):
        pairs = [(x, int(q['output'][3 * i + ch])) for q in t for i, x in enumerate(xs(map(int, q['input'])))]
        b_ = sorted(((sum((par(x & m) ^ p == y for x, y in pairs)), m, p) for m in range(1, 32) for p in (0, 1)), reverse=True)
        ms.append(b_[0][1:])
    r = list(map(int, c['encoded']))
    n = len(r) // 3
    INF = 10 ** 9
    M = [0] + [INF] * 15
    bk = []
    out = [[par(x & m) ^ p for m, p in ms] for x in range(32)]
    for i in range(n):
        N = [INF] * 16
        B = [0] * 16
        for x in range(32):
            v = M[x >> 1] + sum((a != b_ for a, b_ in zip(out[x], r[3 * i:3 * i + 3])))
            if v < N[x & 15]:
                N[x & 15] = v
                B[x & 15] = x >> 1
        M = N
        bk.append(B)
    s = 0
    b_ = []
    for B in bk[::-1]:
        b_.append(s & 1)
        s = B[s]
    b_ = b_[::-1][:-4]
    m = int(''.join(map(str, b_)), 2).to_bytes(len(b_) // 8, 'big')
    return m[:-4].decode() + '|' + ','.join((str(q[0]) for q in ms)) + '|' + ''.join((str(q[1]) for q in ms))


@solves('Reordered Alphabet')
def reordered_alphabet(ob):
    c = ob[0]['json']
    r = ob[1]['json']
    al = c['canonical_alphabet']
    T = {}
    for e in c['examples']:
        s = base64.b32encode(bytes.fromhex(e['raw'])).decode().rstrip('=')
        for a, b_ in zip(e['encoded'], s):
            assert T.setdefault(a, b_) == b_
    g = {q['order']: q['content'] for q in r if zlib.crc32(q['content'].encode()) == q['crc32']}
    s = ''.join((T[ch] for k in sorted(g) for ch in g[k]))
    d = base64.b32decode(s + '=' * (-len(s) % 8))
    A = d[256:304].decode()
    return A


@solves('Serpentine Film')
def serpentine_film(ob):
    j = ob[0]['json']
    f = []
    for y, p, m in sorted(j['rows']):
        q = [v ^ m ^ 17 for v in p]
        f += q[::-1] if y & 1 else q
    B = ''.join((j['alphabet'][f[i]] for i in j['indices']))
    return B


@solves('Triangular Function')
def triangular_function(ob):
    j = ob[0]['json']
    W_ = j['width']
    Pn = j['probes']
    X = [p[0] for p in Pn]
    n = len(X)
    col = lambda f: sum(((f(x) & 1) << i for i, x in enumerate(X)))
    B = [col(lambda x, i=i: x >> i) for i in range(W_)]
    one = (1 << n) - 1
    fn = []
    for i in range(W_):
        y = sum(((q >> i & 1) << k for k, (_, q) in enumerate(Pn))) ^ B[i]
        red = []

        def rd(v, cm):
            for p, (w, c) in red:
                if v >> p & 1:
                    v ^= w
                    cm ^= c
            return (v, cm)
        for k, v in [(24, one)] + [(q, B[q]) for q in range(i)]:
            v, cm = rd(v, 1 << k)
            if v:
                red.append((v.bit_length() - 1, (v, cm)))
        ry = rd(y, 0)
        hits = []
        for a, b_ in itertools.combinations(range(i), 2) if i >= 2 else [(None, None)]:
            rp = rd(B[a] & B[b_], 0) if a is not None else (0, 0)
            if rp[0] == ry[0]:
                hits.append((ry[1] ^ rp[1], a, b_))
        assert len(hits) >= 1, i
        if len(hits) > 1:
            pass
        fn.append(hits[0])

    def inv(y):
        x = 0
        for i, (c, a, b_) in enumerate(fn):
            v = y >> i & 1 ^ c >> 24 ^ bin(x & c & 16777215).count('1') & 1
            if a is not None:
                v ^= x >> a & 1 & (x >> b_ & 1)
            x |= v << i
        return x
    A = b''.join((inv(t).to_bytes(3, 'little') for t in j['target']))
    A = A[:32].decode()
    return A


@solves('Column Cipher')
def column_cipher(ob):
    j = ob[0]['json']
    pm = []
    M = {}
    for o in range(7):
        c = []
        for k in range(7):
            m = {}
            if all((m.setdefault(p[b_ + k], q[b_ + o]) == q[b_ + o] for p, q in j['probes'] for b_ in range(0, len(p), 7))):
                c.append(k)
                mm = m
        assert len(c) == 1
        pm.append(c[0])
        M.update(mm)
    iv = {v: k for k, v in M.items()}
    t = j['target']
    o = ['?'] * len(t)
    for b_ in range(0, len(t), 7):
        for q in range(7):
            o[b_ + pm[q]] = iv[t[b_ + q]]
    B_ = ''.join(o)
    return B_[:32]


@solves('Serial Operators')
def serial_operators(ob):
    j = ob[0]['json']
    p = j['p']
    G = collections.defaultdict(list)
    for o, x, y in j['probes']:
        G[o].append((x, y))
    f = {}
    for o, v in G.items():
        c = collections.Counter()
        for i in range(len(v)):
            for k in range(i):
                if (v[i][0] - v[k][0]) % p:
                    a = (v[i][1] - v[k][1]) * pow(v[i][0] - v[k][0], -1, p) % p
                    c[a, (v[i][1] - a * v[i][0]) % p] += 1
        f[o] = c.most_common(1)[0][0]
    t = j['terminal']
    for o in j['program'][::-1]:
        a, b_ = f[o]
        t = (t - b_) * pow(a, -1, p) % p
    A = str(t)
    return A


@solves('Sequence Alignment')
def sequence_alignment(ob):
    j = ob[0]['json']
    a, b_ = (j['first'], j['second'])
    S, De, I = (j['substitution'], j['deletion'], j['insertion'])
    n, m = (len(a), len(b_))
    D = [[1000000000.0] * (m + 1) for _ in range(n + 1)]
    D[n][m] = 0
    for i in range(n, -1, -1):
        for k in range(m, -1, -1):
            if i < n:
                D[i][k] = min(D[i][k], De[a[i]] + D[i + 1][k])
            if k < m:
                D[i][k] = min(D[i][k], I[b_[k]] + D[i][k + 1])
            if i < n and k < m:
                D[i][k] = min(D[i][k], S[a[i]][b_[k]] + D[i + 1][k + 1])
    i = k = 0
    o = ''
    while (i, k) != (n, m):
        if i < n and D[i][k] == De[a[i]] + D[i + 1][k]:
            o += 'D'
            i += 1
        elif k < m and D[i][k] == I[b_[k]] + D[i][k + 1]:
            o += 'I'
            k += 1
        else:
            o += 'M'
            i += 1
            k += 1
    return f'{D[0][0]}|{o}'


@solves('Fractional Press')
def fractional_press(ob):
    j = ob[0]['json']
    w = j['weights']
    T = sum(w)
    t = Fr(int(j['tag_hex'], 16), 2 ** j['denominator_power'])
    o = ''
    for _ in range(j['length']):
        v = t * T
        c = 0
        for a, q in zip(j['alphabet'], w):
            if v < c + q:
                o += a
                t = (v - c) / q
                break
            c += q
    return o


@solves('Affine Transport')
def affine_transport(ob):
    obs = ob
    d = base64.b64decode(obs[0]['base64'])
    c = obs[1]['json']
    cal = c['calibration']
    s, a, b_ = max(((sum(((a * x + b_ - y) % 256 == 0 for x, y in cal)), a, b_) for a in range(1, 256, 2) for b_ in range(256)))
    iv = pow(a, -1, 256)
    p = c['initial_feedback']
    r = []
    for y in d:
        r.append((y - b_) * iv % 256 ^ p)
        p = y
    r = bytes(r)
    return r[256:304].decode()


@solves('Mixed Radix')
def mixed_radix(ob):
    j = ob[0]['json']
    bs = j['bases']
    n = len(bs)
    D = []
    for x, d in j['probes']:
        q = []
        for b_ in bs:
            q.append(x % b_)
            x //= b_
        D.append((q, d))
    pm = [[k for k in range(n) if all((q[k] == d[o] for q, d in D))] for o in range(n)]
    v = [0] * n
    for o in range(n):
        v[pm[o][0]] = j['target'][o]
    x = 0
    for b_, d in list(zip(bs, v))[::-1]:
        x = x * b_ + d
    A = str(x)
    return A


@solves('Sable Grammar: Fractured Dialects')
def sable_grammar_fractured_dialects(ob):
    j = ob[0]['json']
    C = collections.Counter
    N = collections.defaultdict(C)
    V = collections.defaultdict(C)
    for e in j['examples']:
        g = e['gloss']
        for w in e['utterance'].split():
            if w[:2] == 'qu':
                N[w[2:]][tuple(g[0:2])] += 1
            elif w[:2] == 'za':
                N[w[2:]][tuple(g[3:5])] += 1
            else:
                V[w][g[2], g[5]] += 1
    for w in N:
        pass
    n = {w: max((k for k in c if k[0] != '?'), key=c.get) for w, c in N.items()}
    v = {w: max((k for k in c if k[0] != '?'), key=c.get) for w, c in V.items()}
    o = []
    for q in j['queries']:
        for w in q.split():
            if w[:2] == 'qu':
                s = n[w[2:]]
            elif w[:2] == 'za':
                b_ = n[w[2:]]
            else:
                vv = v[w]
        o.append('-'.join([*s, vv[0], *b_, vv[1]]))
    return '|'.join(o)


@solves('Projection Calc')
def projection_calc(ob):
    j = ob[0]['json']
    w, h = (j['width'], j['height'])
    n = w * h
    ms = j['measurements']
    m = len(ms)
    M = np.array([q['mask'] for q in ms])
    y = np.array([q['reading'] for q in ms])
    E = np.zeros((w + h, n))
    tot = j['row_totals'] + j['column_totals']
    for i in range(n):
        E[i // w, i] = 1
        E[h + i % w, i] = 1
    B = 150
    cons = [LC(np.c_[E, np.zeros((w + h, m))], tot, tot), LC(np.c_[M, -B * np.eye(m)], -np.inf, y), LC(np.c_[M, B * np.eye(m)], y, np.inf)]
    r = milp(np.r_[np.zeros(n), np.ones(m)], constraints=cons, integrality=np.ones(n + m), bounds=Bounds(0, np.r_[np.full(n, j['max_cell']), np.ones(m)]), options={'time_limit': 300})
    g = np.rint(r.x[:n]).astype(int)
    bad = [q['id'] for q, e in zip(ms, M @ g != y) if e]
    A = ''.join(map(str, g)) + '|' + ','.join(sorted(bad))
    return A


@solves('Weighted Syntax')
def weighted_syntax(ob):
    j = ob[0]['json']
    t = j['terminals']
    n = len(t)
    D = {}
    for i in range(n):
        D[i, i + 1] = {s: (c[t[i]], f'{s}({t[i]})') for s, c in j['leaf_costs'].items()}
    for L in range(2, n + 1):
        for i in range(n - L + 1):
            d = {}
            for k in range(i + 1, i + L):
                a, b_ = (D[i, k], D[k, i + L])
                for p, l, r_, c in j['rules']:
                    if l in a and r_ in b_:
                        v = (c + a[l][0] + b_[r_][0], f'{p}({a[l][1]},{b_[r_][1]})')
                        if p not in d or v < d[p]:
                            d[p] = v
            D[i, i + L] = d
    c, s = D[0, n][j['root']]
    return f'{c}|{s}'


@solves('State Echo')
def state_echo(ob):
    c = ob[0]['json']
    r = ob[1]['json']
    T = c['traces']
    lam = {}
    for t in T:
        assert lam.setdefault((t['start'], t['inputs'][0]), t['outputs'][0]) == t['outputs'][0]
    S = c['states']
    X = c['input_symbols']
    vt = collections.defaultdict(collections.Counter)
    for t in T:
        for s in S:
            if len(t['inputs']) > 1 and lam[s, t['inputs'][1]] == t['outputs'][1]:
                vt[t['start'], t['inputs'][0]][s] += 1
    d = {k: v.most_common(1)[0][0] for k, v in vt.items()}
    bad = collections.Counter()
    for t in T:
        s = t['start']
        for i, (x, o) in enumerate(zip(t['inputs'], t['outputs'])):
            if lam[s, x] != o:
                bad[i] += 1
            s = d[s, x]
        if s != t['end']:
            bad['end'] += 1
    s = r['initial']
    o = ''
    for e in r['encoded']:
        x = [x for x in X if lam[s, x] == e]
        assert len(x) == 1
        o += x[0]
        s = d[s, x[0]]
    tab = '\n'.join((f'{s},{x},{lam[s, x]},{d[s, x]}' for s in S for x in X))
    A = o + '|' + hashlib.sha256(tab.encode()).hexdigest()
    return A


@solves('Lane Permutation')
def lane_permutation(ob):
    O = ob
    k = O[0]['json']
    L = [base64.b64decode(q['base64']) for q in O[1:]]
    W_ = k['width']
    cal = [(bytes.fromhex(a), bytes.fromhex(b_)) for a, b_ in k['calibration']]
    buf = bytearray(W_ * len(L[0]))
    for e in range(W_):
        n, p, m = max(((collections.Counter((a[p] ^ b_[e] for a, b_ in cal)).most_common(1)[0][::-1] + (p,))[0:1] + (p, collections.Counter((a[p] ^ b_[e] for a, b_ in cal)).most_common(1)[0][0]) for p in range(W_)))
        for i, v in enumerate(L[e]):
            buf[i * W_ + p] = v ^ m
    f = bytes(buf[:k['size']])
    return f[256:304].decode()


@solves('Stripe Morgue')
def stripe_morgue(ob):
    O = ob
    c = O[0]['json']
    P = c['field']
    K = c['degree'] + 1
    G = collections.defaultdict(list)
    for o in O[1:]:
        b_ = base64.b64decode(o['base64'])
        G[b_[:10]].append((b_[10], [int.from_bytes(b_[11 + 2 * i:13 + 2 * i], 'big') for i in range(20)], o['name'][7:-4]))
    bad = []
    ch = {}
    random.seed(1)
    for g, S in G.items():
        while 1:
            T = random.sample(S, K)
            co = [solve_mod([[pow(x, k, P) for k in range(K)] + [v[i]] for x, v, _ in T], P, K) for i in range(20)]
            ev = lambda x: [sum((q[k] * pow(x, k, P) for k in range(K))) % P for q in co]
            B_ = [n for x, v, n in S if ev(x) != v]
            if len(B_) == c['corrupt_per_group']:
                break
        bad += B_
        f = bytes((co[i][k] for k in range(K) for i in range(20)))
        ok = 0
        for w in (1, 2, 4):
            L = f[w]
            if zlib.crc32(f[:w + 1 + L]) == int.from_bytes(f[w + 1 + L:w + 5 + L], 'big'):
                ch[int.from_bytes(f[:w], 'big')] = f[w + 1:w + 1 + L].decode()
                ok = w
    A = ''.join((ch[k] for k in sorted(ch))) + '|' + ','.join(sorted(bad))
    return A


@solves('Projective Alphabet')
def projective_alphabet(ob):
    j = ob[0]['json']
    p = j['p']
    best = (0,)

    def ap(m, x):
        a, b_, c_, d = m
        n, e = (a, c_) if x == p else ((a * x + b_) % p, (c_ * x + d) % p)
        return p if e == 0 else n * pow(e, -1, p) % p
    while best[0] < len(j['probes']) - 9:
        T = random.sample(j['probes'], 3)
        if any((p in t for t in T)):
            continue
        s = solve_mod([[x, 1, -x * y, y] for x, y in T], p, 3)
        if s is None:
            continue
        m = (*s, 1)
        if (m[0] * m[3] - m[1] * m[2]) % p == 0:
            continue
        best = max(best, (sum((ap(m, x) == y for x, y in j['probes'])), m))
    iv = {ap(best[1], x): x for x in range(p + 1)}
    B = ''.join((chr(iv[t]) for t in j['target']))
    return B


@solves('Phase Mesh')
def phase_mesh(ob):
    j = ob[0]['json']
    p = j['modulus']
    N = j['nodes']
    d = {}
    for r in j['readings']:
        d[r['a'], r['b']] = r['delta']
        d[r['b'], r['a']] = -r['delta'] % p
    r0, ph = j['anchor']
    X = {r0: ph}
    for b_ in N:
        if b_ != r0:
            X[b_] = (ph + collections.Counter([d[r0, b_]] + [(d[r0, k] + d[k, b_]) % p for k in N if k not in (r0, b_)]).most_common(1)[0][0]) % p
    for _ in range(10):
        Y = {b_: collections.Counter(((X[k] + d[k, b_]) % p for k in N if k != b_)).most_common(1)[0][0] if b_ != r0 else ph for b_ in N}
        if Y == X:
            break
        X = Y
    bad = sorted((r['id'] for r in j['readings'] if (X[r['b']] - X[r['a']] - r['delta']) % p))
    A = ','.join((str(X[n]) for n in N)) + '|' + ','.join(bad)
    return A


@solves('Textile Codec')
def textile_codec(ob):
    O = ob
    c = O[0]['json']
    k = O[1]['json']
    t0 = {w['index']: collections.Counter(w['observations']).most_common(1)[0][0] for w in k['witnesses']}
    tab = [t0[i] for i in range(len(t0))]
    ch = collections.defaultdict(set)
    for o in O[2:]:
        b_ = base64.b64decode(o['base64'])
        crc = int.from_bytes(b_[:4], 'big')
        sz = int.from_bytes(b_[4:6], 'big')
        par = b_[6]
        r = b_[7:]
        if len(r) % 2:
            continue
        t = tab[:]
        L = []
        try:
            for i in range(0, len(r), 2):
                if r[i] == 0:
                    raise ValueError
                for _ in range(r[i]):
                    v = t.pop(r[i + 1])
                    t.insert(0, v)
                    L.append(v)
        except (IndexError, ValueError):
            continue
        if len(L) != sz:
            continue
        o_ = sorted(range(sz), key=lambda i: (L[i], i))
        for s in range(sz):
            q = []
            x = s
            for _ in range(sz):
                x = o_[x]
                q.append(L[x])
            q = bytes(q)
            if zlib.crc32(q) == crc:
                ch[int(q[:2])].add((q, crc, par))
    sol = []

    def go(i, prev, ac):
        if i == c['parts']:
            for h in (b''.join(ac), b''.join((a[3:] for a in ac))):
                if hashlib.sha256(h).hexdigest() == c['archive_sha256']:
                    sol.append(b''.join((a[3:] for a in ac)).decode())
            return
        for q, cr, par in ch[i]:
            if prev is None or par == prev:
                go(i + 1, cr & 255, ac + [q])
    go(0, None, [])
    return sol[0]


@solves('Resonance Kernel')
def resonance_kernel(ob):
    j = ob[0]['json']
    r = ob[1]['json']
    T = j['trials']
    P = 1000003
    random.seed(2)
    while 1:
        s = solve_mod([[*v[1:], 1, y - v[0]] for v, y in random.sample(T, 9)], P, 9)
        if not s:
            continue
        s = [1] + [q if q < P // 2 else q - P for q in s]
        if sum((sum((a * b_ for a, b_ in zip(s, v))) + s[9] == y for v, y in T)) == len(T) - j['faults']:
            break
    S = r['samples']
    for k in range(len(S)):
        h = list(r['history_oldest_first'])
        n = len(h)
        for y in S[k:] + S[:k]:
            x = y - s[9] - sum((s[i] * h[-i] for i in range(1, 9)))
            if not 0 <= x < 256:
                break
            h.append(x)
        else:
            m = bytes(h[n:])
            if zlib.crc32(m) == r['message_crc32']:
                A = m.decode() + '|' + ','.join(map(str, s))
    return A


@solves('Anonymous Scans')
def anonymous_scans(ob):
    j = ob[0]['json']
    G = j['global']
    o = []
    for sc in sorted(j['scans'], key=lambda q: q['id']):
        f = []
        for a in itertools.permutations(range(3)):
            for sg in itertools.product((1, -1), repeat=3):
                c = collections.Counter((tuple((g[i] - sg[i] * p[a[i]] for i in range(3))) for g in G for p in sc['points']))
                t, n = c.most_common(1)[0]
                f.append((n, a, sg, t))
        f.sort(reverse=True)
        _, a, sg, t = f[0]
        o.append(sc['id'] + ':' + ','.join(map(str, [*a, *sg, *t])))
    return ';'.join(o)


@solves('Calibration Film')
def calibration_film(ob):
    O = ob
    c = O[0]['json']
    d = base64.b64decode(O[1]['base64'])
    W_, H = (c['width'], c['height'])
    px = d[-3 * W_ * H:]
    T = {v: q['nibble'] for q in c['calibration'] for v in q['samples']}
    nb_ = []
    for y in range(H):
        r = [T[px[3 * (y * W_ + x)]] for x in range(W_)]
        s = c['row_left_shifts'][y]
        nb_ += r[-s:] + r[:-s]
    f = bytes((nb_[i] << 4 | nb_[i + 1] for i in range(0, len(nb_), 2)))[:c['size']]
    A = f[256:304].decode()
    return A


@solves('Quiet Carrier: Overlapping Frames')
def quiet_carrier_overlapping_frames(ob):
    O = {o['name']: o for o in ob}
    R = O['receiver.json']['json']
    x = np.frombuffer(base64.b64decode(O['capture.i16']['base64']), '<i2').astype(float)
    p = np.frombuffer(base64.b64decode(O['pilot.i16']['base64']), '<i2')
    rl = [len(list(g)) for _, g in itertools.groupby(p)]
    b_ = min(rl[:-1])
    ex = [i + 1 for i, v in enumerate(rl) if v == b_ + 1]
    per = ex[0]
    sync = np.array([1 - 2 * int(q) for q in R['sync']])
    nbits = 16 + R['payload_bytes'] * 14
    nc = nbits * 31
    ln = np.array([b_ + ((i + 1) % per == 0) for i in range(nc)])
    st = np.r_[0, np.cumsum(ln)]
    cs = np.r_[0, np.cumsum(x)]
    hits = []
    for k, code in enumerate(R['chip_candidates']):
        code = np.array(code)
        for s in range(R['start_interval'][0], min(R['start_interval'][1] + 1, len(x) - st[-1] + 1)):
            ch = cs[s + st[1:16 * 31 + 1]] - cs[s + st[:16 * 31]]
            v = ch.reshape(16, 31) @ code @ sync
            hits.append((abs(v), k, s, np.sign(v)))
    hits.sort(reverse=True)
    B = None
    for _, k, s, sg in hits[:12]:
        ch = (cs[s + st[1:]] - cs[s + st[:-1]]).reshape(nbits, 31) @ np.array(R['chip_candidates'][k]) * sg
        bits = (ch < 0).astype(int)[16:]
        cw = bits.reshape(7, -1).T
        n = []
        e = 0
        for v in cw:
            v = list(map(int, v))
            z = v[0] ^ v[2] ^ v[4] ^ v[6] | (v[1] ^ v[2] ^ v[5] ^ v[6]) << 1 | (v[3] ^ v[4] ^ v[5] ^ v[6]) << 2
            if z:
                v[z - 1] ^= 1
                e += 1
            n.append(v[2] << 3 | v[4] << 2 | v[5] << 1 | v[6])
        m = bytes((n[i] << 4 | n[i + 1] for i in range(0, len(n), 2)))
        ok = zlib.crc32(m[:-4]) == int.from_bytes(m[-4:], 'big')
        if ok:
            B = m[:-4].decode()
    return B


@solves('Rational Refraction')
def rational_refraction(ob):
    j = ob[0]['json']
    p = j['prime']
    a, b_ = (j['numerator_degree'], j['denominator_degree'])
    R = j['rows']
    random.seed(1)
    while 1:
        s = solve_mod([[pow(x, k, p) for k in range(a + 1)] + [-y * pow(x, k, p) for k in range(b_)] + [y * pow(x, b_, p)] for x, y in random.sample(R, a + b_ + 1)], p, a + b_ + 1)
        if not s:
            continue
        N, D = (s[:a + 1], s[a + 1:] + [1])
        ev = lambda q, x: sum((c * pow(x, k, p) for k, c in enumerate(q))) % p
        bad = [x for x, y in R if (ev(N, x) - y * ev(D, x)) % p]
        if len(bad) == j['faults']:
            break
    A = '|'.join((','.join(map(str, q)) for q in (N, D, sorted(bad))))
    return A


@solves('Circular Multiplication')
def circular_multiplication(ob):
    j = ob[0]['json']
    p = j['p']
    n = 17
    rows = [[x[(i - k) % n] for k in range(n)] + [y[i]] for x, y in j['probes'] for i in range(n)]
    h = solve_mod(rows, p, n)
    o = []
    for t in j['target']:
        o += solve_mod([[h[(i - k) % n] for k in range(n)] + [t[i]] for i in range(n)], p, n)
    B = ''.join(map(chr, o)).rstrip('\x00')
    return B


@solves('Differential Stream')
def differential_stream(ob):
    O = ob
    c = next((o['json'] for o in O if 'json' in o))
    F = {}
    for o in O:
        if 'base64' not in o:
            continue
        b_ = base64.b64decode(o['base64'])
        q, pc, L, cr = struct.unpack('>HIHI', b_[:12])
        d = b_[12:]
        if len(d) != L:
            continue
        k = (pc ^ q * 41) & 255
        p = 0
        r = []
        for v in d:
            p ^= v ^ k
            r.append(p)
        r = bytes(r)
        if zlib.crc32(r) == cr:
            F.setdefault((q, pc), {})[cr] = r
    pc = 0
    q = min((k[0] for k in F))
    f = b''
    while (q, pc) in F:
        (cr, r), = F[q, pc].items()
        f += r
        pc = cr
        q += 1
    A = f[256:304].decode()
    return A


@solves('Glass Orchard: False Plates')
def glass_orchard_false_plates(ob):
    O = {o['name']: o for o in ob}
    c = O['plate-card.json']['json']

    def bmp(n):
        b_ = base64.b64decode(O[n]['base64'])
        off = struct.unpack('<I', b_[10:14])[0]
        w, h = struct.unpack('<ii', b_[18:26])
        st = (w * 3 + 3) // 4 * 4
        a = np.frombuffer(b_[off:off + st * abs(h)], np.uint8).reshape(abs(h), st)[:, :w * 3].reshape(abs(h), w, 3).astype(int)
        return a[::-1] if h > 0 else a
    fr = {}
    for i in range(4):
        E, R = (bmp(f'plate-{i}-exposed.bmp'), bmp(f'plate-{i}-reference.bmp'))
        H, W_, _ = R.shape
        P = [[(x, y) for y, x in np.argwhere((R == col).all(2))] for col in c['fiducial_bgr']]
        n = 0
        for a in P[0]:
            for b_ in P[1]:
                for d in P[2]:
                    u = (b_[0] - a[0], b_[1] - a[1])
                    v = (d[0] - a[0], d[1] - a[1])
                    if u[0] * v[0] + u[1] * v[1] or u[0] ** 2 + u[1] ** 2 != v[0] ** 2 + v[1] ** 2 or u[0] * u[1]:
                        continue
                    pt = lambda x, y: (a[0] + x * u[0] + y * v[0], a[1] + x * u[1] + y * v[1])
                    if not all((0 <= X < W_ and 0 <= Y < H for X, Y in (pt(15, 15), pt(15, 0), pt(0, 15)))):
                        continue
                    n += 1
                    for o in range(3):
                        bits = [(E[pt(x, y)[1], pt(x, y)[0], (x + 2 * y + o) % 3] ^ R[pt(x, y)[1], pt(x, y)[0], (x + 2 * y + o) % 3]) & 1 for y in range(1, 16) for x in range(1, 16)]
                        b = bytes((int(''.join(map(str, bits[k:k + 8])), 2) for k in range(0, 208, 8)))
                        if zlib.crc32(b[:22]) == int.from_bytes(b[22:], 'big'):
                            fr.setdefault(b[0], set()).add(b[2:22])
    for t in itertools.product(*[fr[k] for k in sorted(fr)]):
        m = b''.join(t)
        if zlib.crc32(m) == c['combined_crc32']:
            return m.decode()


@solves('Ivory Mosaic: Missing Runs')
def ivory_mosaic_missing_runs(ob):
    j = ob[0]['json']
    n = j['size']
    M = cp_model.CpModel()
    x = [[M.NewBoolVar('') for _ in range(n)] for _ in range(n)]

    def line(v, cl):
        r = cl['runs']
        M.Add(sum(v) == cl['total'])
        k = len(r)
        miss = [i for i, q in enumerate(r) if q is None]
        S = [M.NewIntVar(0, n - 1, '') for _ in r]
        L = [M.NewIntVar(1, n, '') if q is None else q for q in r]
        cov = [[M.NewBoolVar('') for _ in range(n)] for _ in r]
        for i in range(k):
            st = [M.NewBoolVar('') for _ in range(n)]
            M.AddExactlyOne(st)
            M.Add(S[i] == sum((c * st[c] for c in range(n))))
            M.Add(sum(cov[i]) == L[i])
            for c in range(n):
                pr = cov[i][c - 1] if c else 0
                M.Add(cov[i][c] - pr <= st[c])
                M.AddImplication(st[c], cov[i][c])
                if c:
                    M.AddImplication(st[c], cov[i][c - 1].Not())
            M.Add(S[i] + L[i] <= n)
            if i:
                M.Add(S[i] >= S[i - 1] + L[i - 1] + 1)
        for c in range(n):
            M.Add(sum((cov[i][c] for i in range(k))) == v[c])
    for i in range(n):
        line(x[i], j['rows'][i])
        line([x[r][i] for r in range(n)], j['columns'][i])
    h = n // 2
    for q, (a, b_) in zip(j['quadrants'], ((0, 0), (0, h), (h, 0), (h, h))):
        M.Add(sum((x[a + u][b_ + v] for u in range(h) for v in range(h))) == q)
    M.Add(sum((x[i][i] for i in range(n))) == j['diagonals'][0])
    M.Add(sum((x[i][n - 1 - i] for i in range(n))) == j['diagonals'][1])
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = 400
    s.Solve(M)
    g = [[s.Value(q) for q in r] for r in x]
    for r in g:
        pass
    return ''.join((str(q) for r in g for q in r))


@solves('Integer Lifts')
def integer_lifts(ob):
    j = ob[0]['json']
    v = list(map(int, j['terminal']))
    for a, b_, c in j['operations'][::-1]:
        v[a] -= c * v[b_] ** 2
    return ','.join(map(str, v))


@solves('Overlapping Export')
def overlapping_export(ob):
    j = ob[0]['json']
    s = [None] * 101
    for a, r, f in j['records']:
        f = f[-r:] + f[:-r] if r else f
        for i, v in enumerate(f):
            q = (a + i) % 101
            assert s[q] in (None, v), (a, r)
            s[q] = v
    A = ','.join((str(s[i]) for i in j['indices']))
    return A


@solves('Reversible Loom')
def reversible_loom(ob):
    j = ob[0]['json']
    n = j['width']
    MK = (1 << n) - 1
    rl = lambda v, k: (v << k | v >> n - k) & MK if k % n else v

    def F(rule, B):
        l = rl(B, 1)
        r = rl(B, n - 1)
        o = 0
        for t in range(8):
            if rule >> t & 1:
                o |= (l if t & 4 else ~l) & (B if t & 2 else ~B) & (r if t & 1 else ~r)
        return o & MK
    sol = []
    for rule in range(256):
        rot = None
        for q in j['calibration']:
            a, b_ = q['initial']
            for _ in range(q['steps']):
                a, b_ = (b_, a ^ F(rule, b_))
            S = {k for k in range(n) if [rl(a, (n - k) % n), rl(b_, (n - k) % n)] == q['exported']}
            rot = S if rot is None else rot & S
            if not rot:
                break
        if rot:
            sol.append((rule, rot))
    rule, rot = sol[0]
    k = min(rot)
    a, b_ = [rl(v, k) for v in j['exported_terminal']]
    for _ in range(j['main_steps']):
        a, b_ = (b_ ^ F(rule, a), a)
    return f'{rule},{n - k},{a},{b_}'


@solves('Frozen Recurrence')
def frozen_recurrence(ob):
    j = ob[0]['json']
    p = j['modulus']
    n = j['order']
    T = j['traces']
    random.seed(3)

    def ev(c, s, m):
        s = list(s)
        for _ in range(m):
            s.append(sum((a * b_ for a, b_ in zip(c, s[::-1]))) % p)
        return s[n:]
    while 1:
        c = solve_mod([t[:n][::-1] + [t[n]] for t in random.sample(T, n)], p, n)
        if c and all((sum((a != b_ for a, b_ in zip(ev(c, t[:n], len(t) - n), t[n:]))) == 1 for t in T)):
            break
    A = ','.join(map(str, c)) + '|' + ','.join(map(str, ev(c, j['terminal_seed'], j['forecast_count'])))
    return A


@solves('State Bus')
def state_bus(ob):
    j = ob[0]['json']
    D = {(s, o): (i, t) for s, i, o, t in j['probes']}
    s = 0
    o = ''
    for y in j['target']:
        i, s = D[s, y]
        o += str(i)
    return o


@solves('Binary Lattice')
def binary_lattice(ob):
    j = ob[0]['json']
    n = j['width']
    T = j['traces']
    random.seed(1)
    fn = [None] * n

    def gsolve(rows, n):
        pv = {}
        for v in rows:
            for b_ in range(n):
                if v >> b_ & 1:
                    if b_ in pv:
                        v ^= pv[b_]
                    else:
                        pv[b_] = v
                        break
        if len(pv) < n:
            return None
        s = 0
        for b_ in range(n - 1, -1, -1):
            v = pv[b_]
            if bin(v & s & (1 << n) - 1).count('1') + (v >> n) & 1:
                s |= 1 << b_
        return s
    par = lambda v: bin(v).count('1') & 1
    while None in fn:
        S = random.sample(T, 21)
        for o in range(n):
            if fn[o] is None:
                c = gsolve([x | 1 << n | (y >> o & 1) << n + 1 for x, y in S], n + 1)
                if c is None:
                    break
                e = sum((par((x | 1 << n) & c) != y >> o & 1 for x, y in T))
                if e <= j['max_faults_per_output_bit']:
                    fn[o] = c
    o = []
    for y in j['capture']:
        o.append(format(gsolve([c & (1 << n) - 1 | (y >> i & 1 ^ c >> n) << n for i, c in enumerate(fn)], n), '05x'))
    A = ','.join(o)
    return A


@solves('Composite Register')
def composite_register(ob):
    j = ob[0]['json']
    p = j['p']
    M = []
    for r in range(6):
        while 1:
            s = solve_mod([x + [1, y[r]] for x, y in random.sample(j['probes'], 7)], p, 7)
            if s and sum((sum((a * b_ for a, b_ in zip(s, x + [1]))) % p == y[r] for x, y in j['probes'])) >= len(j['probes']) - 5:
                M.append(s)
                break
    m = []
    for t in j['target']:
        m += solve_mod([M[i][:6] + [t[i] - M[i][6]] for i in range(6)], p, 6)
    return ''.join(map(chr, m)).rstrip('\x00')


@solves('Feedback Alphabet')
def feedback_alphabet(ob):
    j = ob[0]['json']
    p = 251
    PR = j['probes']
    n = len(PR[0][0])
    best = (0,)
    for P in range(5, 11):
        for a in range(p):
            g = collections.defaultdict(collections.Counter)
            for m, c in PR:
                g[-1][(c[0] - m[0]) % p] += 1
                for i in range(1, len(m)):
                    g[i % P][(c[i] - m[i] - a * c[i - 1]) % p] += 1
            k = {i: v.most_common(1)[0] for i, v in g.items()}
            s = sum((v[1] for v in k.values()))
            best = max(best, (s, P, a, sorted(((i, v[0]) for i, v in k.items()))))
    _, P, a, k = best
    k = dict(k)
    t = j['target']
    A = ''.join((chr((t[i] - (k[-1] if i == 0 else k[i % P] + a * t[i - 1])) % p) for i in range(len(t))))
    return A


@solves('Ghost Instrument: Coupled Sensors')
def ghost_instrument_coupled_sensors(ob):
    c = ob[0]['json']
    IA = ob[1]['json']
    IB = ob[2]['json']
    pm = [max(range(8), key=lambda q: sum((f['canonical'][q] == f['sensor_b'][i] for f in c['feature_pairs']))) for i in range(8)]
    gc = [(g, b_) for g in c['gain_options'] for b_ in range(c['bias_bounds'][0], c['bias_bounds'][1] + 1) if sum(((g * q['level'] + b_) // c['quantum'] * c['quantum'] == q['reading'] for q in c['gain_calibration'])) >= len(c['gain_calibration']) - c['gain_faults']]
    X = np.array([[1] + r['features'] for r in IA['rows']], float)
    y = np.array([r['reading'] for r in IA['rows']], float)
    rng = np.random.default_rng(0)
    ms = set()
    for _ in range(60):
        S = np.argsort(rng.random((5000, len(X))), 1)[:, :9]
        M = X[S]
        ok = abs(np.linalg.det(M)) > 1
        w = np.linalg.solve(M[ok], y[S[ok]][..., None])[..., 0]
        r = np.rint(w)
        w = r[(abs(w - r).max(1) < 0.0001) & (abs(r).max(1) <= 27)]
        for v in w:
            ms.add(tuple(v.astype(int)))
    cand = [(m, int((X @ np.array(m) == y).sum())) for m in ms]
    Q = c['quantum']
    for m, _ in [q for q in cand if q[1] > 12]:
        bA = [r['id'] for r in IA['rows'] if m[0] + sum((a * b_ for a, b_ in zip(m[1:], r['features']))) != r['reading']]
        for g, b_ in gc:
            bB = [r['id'] for r in IB['rows'] if (g * (m[0] + sum((m[1 + pm[i]] * v for i, v in enumerate(r['features'])))) + b_) // Q * Q != r['reading']]
            if (len(bA), len(bB)) == (IA['bad_count'], IB['bad_count']):
                return ','.join(map(str, m)) + '|' + ','.join(map(str, pm)) + f'|{g},{b_}|' + ','.join(sorted(bA + bB))


@solves('Transposed Bitplanes')
def transposed_bitplanes(ob):
    O = {o['name']: o for o in ob}
    c = O['card.json']['json']
    S = c['samples']
    pl = []
    for i in range(8):
        d = base64.b64decode(O[f'planes/{i}.rle']['base64'])
        b_ = []
        for k in range(0, len(d), 5):
            v, n = struct.unpack('<BI', d[k:k + 5])
            b_ += [v] * n
        pl.append(b_)
    f = [0] * len(pl[0])
    for e in range(8):
        s, k, p = max(((sum((a >> k & 1 ^ p == b_ >> e & 1 for a, b_ in S)), k, p) for k in range(8) for p in (0, 1)))
        for i, v in enumerate(pl[e]):
            f[i] |= (v ^ p) << k
    f = bytes(f[:c['size']])
    A = f[256:304].decode()
    return A


@solves('Exponent Ledger')
def exponent_ledger(ob):
    j = ob[0]['json']
    p = j['p']
    lg = {}
    v = 1
    for i in range(65536):
        lg[v] = i
        v = v * 3 % p
    E = [lg[y] for g, y in j['calibration']]
    B = ''.join((chr(pow(t, pow(E[i % 8], -1, 65536), p)) for i, t in enumerate(j['target'])))
    return B


@solves('Archive of Echoes: Broken Directory')
def archive_of_echoes_broken_directory(ob):
    O = ob
    c = O[0]['json']
    Bk = collections.defaultdict(dict)
    for o in O[1:]:
        d = base64.b64decode(o['base64'])
        for rv in 'AB':
            if rv == 'A':
                par, od, L, cr = struct.unpack('<BBHI', d[:8])
            else:
                cr, od, par, L = struct.unpack('>IBBH', d[:8])
            p = d[8:]
            if L != len(p) or L % 2:
                continue
            w = (par ^ od * 29) & 255
            p = [v ^ w for v in p]
            r = []
            x = 0
            ok = 1
            for i in range(0, L, 2):
                n, v = (p[i], p[i + 1]) if rv == 'A' else (p[i + 1], p[i])
                if n == 0:
                    ok = 0
                    break
                for _ in range(n):
                    x ^= v
                    r.append(x)
            r = bytes(r)
            if ok and zlib.crc32(r) == cr:
                Bk[od % 8, cr & 255][cr, par, r] = 1
    A = None
    cnt = 0

    def go(i, low, tail):
        nonlocal A, cnt
        if A:
            return
        if i < 0:
            cnt += 1
            if low == 0 and hashlib.sha256(b''.join(tail)).hexdigest() == c['archive_sha256']:
                A = b''.join(tail).decode()
            return
        for cr, par, r in Bk.get((i % 8, low), {}):
            if i == c['blocks'] - 1 and cr != c['terminal_crc32']:
                continue
            go(i - 1, par, [r] + tail)
    go(c['blocks'] - 1, c['terminal_crc32'] & 255, [])
    return A


@solves('Phantom Choir: Detuned Pilot')
def phantom_choir_detuned_pilot(ob):
    O = {o['name']: o for o in ob}
    c = O['receiver-card.json']['json']
    wav = lambda n: np.frombuffer(base64.b64decode(O[n]['base64'])[44:], '<i2').reshape(-1, 2).astype(float)
    P = wav('pilot.wav')
    dp = np.convolve(abs(P[:, 0] - P[:, 1]) > 0, np.ones(21), 'same') > 0
    e = np.flatnonzero(np.diff(dp.astype(int)))
    n1, n2 = c['nominal_pilot_samples']
    d1, d2 = (e[1] - e[0] - 20, e[3] - e[2] - 20)
    X = wav('receiver.wav')
    D = (X[:, 0] - X[:, 1]) / 2
    best = []
    for st in np.linspace(min(d1 / n1, d2 / n2) - 0.004, max(d1 / n1, d2 / n2) + 0.004, 17):
        fr = np.array(c['low_nominal_hz'] + c['high_nominal_hz']) / st
        Z = np.concatenate([np.zeros((12, 1)), np.cumsum(D * np.exp(-2j * np.pi * np.outer(fr, np.arange(len(D))) / 8000), 1)], 1)
        for f in (0, 1):
            du = [(n1, n2)[(i + f) % 2] * st for i in range(6 + 48 + 7)]
            ed = np.r_[0, np.cumsum(du)]
            for s in range(0, 1001, 10):
                q = np.rint(ed + s).astype(int)
                if q[-1] > len(D):
                    continue
                V = abs(Z[:, q[1:]] - Z[:, q[:-1]])
                lo = V[:4].argmax(0)
                hi = V[4:].argmax(0)
                best.append((V[:4].max(0).sum() + V[4:].max(0).sum(), st, f, s, ''.join((c['alphabet'][a * 8 + b_] for a, b_ in zip(lo, hi)))))
    best.sort(reverse=True)
    for b_ in best[:5]:
        pass
    al = c['alphabet']
    for b_ in best[:200]:
        m = b_[4]
        v = 0
        for ch in m[54:]:
            v = v * 32 + al.index(ch)
        if m[:6] == c['sync'] and zlib.crc32(m[6:54].encode()) == v:
            return m[6:54]


@solves('Congruence Matrix')
def congruence_matrix(ob):
    random.seed(1)
    C = []
    for t in ob[0]['json']['tables']:
        p = t['p']
        R = t['rows']
        s_ = set()
        for S in itertools.combinations(R, 5):
            s = solve_mod(S, p, 5)
            if s and sum(((sum((a * b_ for a, b_ in zip(r, s))) - r[5]) % p == 0 for r in R)) == len(R) - 3:
                s_.add(tuple(s))
        C.append((p, s_))

    def crt(v):
        M = 1
        x = 0
        for p, r in v:
            x += M * ((r - x) * pow(M, -1, p) % p)
            M *= p
        return x
    h = ob[0]['json']['answer_sha256']
    A = None
    for ch in itertools.product(*[s for _, s in C]):
        a = ','.join((str(crt([(p, s[i]) for (p, _), s in zip(C, ch)])) for i in range(5)))
        if hashlib.sha256(a.encode()).hexdigest() == h:
            A = a
    return A


@solves('Field of Mirrors')
def field_of_mirrors(ob):
    b_ = ob[0]['json']
    m = ob[1]['json']
    R = b_['register_tests']
    ps = [p for p in range(b_['prime_interval'][0], b_['prime_interval'][1] + 1) if isprime(p) and sum(((a * b + c - r) % p == 0 for a, b, c, r in R)) >= len(R) - b_['register_faults']]
    p, = ps
    T = b_['tag_calibration']
    for (x, y), (u, v) in itertools.combinations(T, 2):
        g = (y - v) * pow(x - u, -1, p) % p
        b = (y - g * x) % p
        if sum(((g * q + b - w) % p == 0 for q, w in T)) >= len(T) - 3:
            break
    W = [((r['tag'] - b) * pow(g, -1, p) % p, sum(r['pair']) % p, r['pair'][0] * r['pair'][1] % p) for r in m['rows']]
    d = m['degree']
    ev = lambda c, x: sum((k * pow(x, i, p) for i, k in enumerate(c))) % p
    while 1:
        s = solve_mod([[pow(x, i, p) for i in range(d + 1)] + [u] for x, u, _ in random.sample(W, d + 1)], p, d + 1)
        ok = [w for w in W if s and ev(s, w[0]) == w[1]]
        if len(ok) == len(W) - m['corrupted_pairs']:
            break
    bad = sorted((w[0] for w in W if w not in ok))
    q = solve_mod([[pow(x, i, p) for i in range(2 * d + 1)] + [v] for x, _, v in ok], p, 2 * d + 1)
    D = [(sum((s[i] * s[k - i] for i in range(max(0, k - d), min(k, d) + 1))) - 4 * q[k]) % p for k in range(2 * d + 1)]
    r = [0] * (d + 1)
    r[d] = sqrt_mod(D[2 * d], p)
    iv = pow(2 * r[d], -1, p)
    for k in range(d - 1, -1, -1):
        r[k] = (D[d + k] - sum((r[i] * r[d + k - i] for i in range(k + 1, d)))) * iv % p
    h2 = pow(2, -1, p)
    P = sorted([[(a + e) * h2 % p for a, e in zip(s, r)], [(a - e) * h2 % p for a, e in zip(s, r)]])
    return f'{p},{g},{b}|' + '|'.join((','.join(map(str, z)) for z in (*P, bad)))


@solves('Split Codeword')
def split_codeword(ob):
    sys.setrecursionlimit(9999)
    j = ob[0]['json']
    p = j['p']
    R = j['observations']
    random.seed(1)
    while 1:
        s = solve_mod([[pow(x, i, p) for i in range(9)] + [y - pow(x, 9, p)] for x, y in random.sample(R, 9)], p, 9)
        if not s:
            continue
        s.append(1)
        ev = lambda x: sum((c * pow(x, i, p) for i, c in enumerate(s))) % p
        if sum((ev(x) == y for x, y in R)) == len(R) - 5:
            break
    A = ','.join((str(x) for x in range(p) if ev(x) == 0))
    return A


@solves('Mosaic of Salt: Damaged Tesserae')
def mosaic_of_salt_damaged_tesserae(ob):
    O = ob
    c = O[0]['json']
    n = c['size']
    E = {}
    for o in O[1:]:
        d = base64.b64decode(o['base64'])
        im = np.frombuffer(d[-24 * 24 * 3:], np.uint8).reshape(24, 24, 3).astype(int)
        for k in range(4):
            m = np.rot90(im, -k)
            E[o['name'][6:-4], k] = [m[0, 1:23], m[1:23, 23], m[23, 1:23][::-1], m[1:23, 0][::-1]]
    K = list(E)
    dark = {q: [bool((e <= 6).all()) for e in E[q]] for q in K}
    T = np.array([[e.reshape(-1) for e in E[q]] for q in K])
    Tr = np.array([[e[::-1].reshape(-1) for e in E[q]] for q in K])
    right = [set(np.flatnonzero(abs(Tr[:, 3] - T[i, 1]).sum(1) <= c['threshold'])) for i in range(len(K))]
    down = [set(np.flatnonzero(abs(Tr[:, 0] - T[i, 2]).sum(1) <= c['threshold'])) for i in range(len(K))]
    sol = []

    def go(pos, g, used):
        if pos == n * n:
            sol.append(g[:])
            return
        r, q = divmod(pos, n)
        S = set(range(len(K)))
        if q:
            S = S & right[g[-1]]
        if r:
            S = S & down[g[pos - n]]
        for i in S:
            if K[i][0] in used or (pos == 0 and K[i][0] != c['anchor']):
                continue
            if dark[K[i]] != [r == 0, q == n - 1, r == n - 1, q == 0]:
                continue
            go(pos + 1, g + [i], used | {K[i][0]})
    go(0, [], frozenset())
    return ','.join((f'{K[i][0]}:{K[i][1]}' for i in sol[0]))


@solves('Feedback Cell')
def feedback_cell(ob):
    j = ob[0]['json']
    p = j['p']
    R = j['probes']
    b_ = max(((lambda s: (sum(((s[0] * x + s[1] * u - y) % p == 0 for x, u, y in R)), s))(solve_mod(q, p, 2) or [0, 0]) for q in itertools.combinations(R, 2)))
    a, b = b_[1]
    s = j['terminal']
    for u in j['inputs'][::-1]:
        s = (s - b * u) * pow(a, -1, p) % p
    A = str(s)
    return A


@solves('Numbered Shares')
def numbered_shares(ob):
    j = ob[0]['json']
    p = j['p']
    X = {((x * x + 17 * x + 9) % p, (x ** 3 + 3 * x) % p): x for x in range(1, 101)}
    P = [(X.get((u, v)), y) for u, v, y in j['shares']]
    P = [q for q in P if q[0]]
    random.seed(1)
    B = None
    while B is None:
        c = solve_mod([[pow(x, i, p) for i in range(12)] + [y] for x, y in random.sample(P, 12)], p, 12)
        if c and sum((sum((k * pow(x, i, p) for i, k in enumerate(c))) % p == y for x, y in P)) >= len(P) - 9:
            B = ','.join(map(str, c))
    return B


@solves('Black Pendulum: Phantom Clock')
def black_pendulum_phantom_clock(ob):
    j = ob[0]['json']
    I = j['impulses']
    n = len(I)
    R = j['readings']
    sol = []
    for d in range(j['divisors'][0], j['divisors'][1] + 1):
        for fv in range(j['final_velocity_bounds'][0], j['final_velocity_bounds'][1] + 1):
            x, v = (j['final_position'], fv)
            P = [0] * n
            for t in range(n - 1, -1, -1):
                P[t] = x
                x -= v
                v += x // d - I[t]
            if not (j['initial_x_bounds'][0] <= x <= j['initial_x_bounds'][1] and j['initial_v_bounds'][0] <= v <= j['initial_v_bounds'][1]):
                continue
            for k in range(j['clock_shifts'][0], j['clock_shifts'][1] + 1):
                for g in j['gain_options']:
                    (b, c), = collections.Counter((r['sensor'] - g * P[r['tick'] + k] for r in R if 0 <= r['tick'] + k < n)).most_common(1)
                    if c >= len(R) - j['corrupt_count'] and j['bias_bounds'][0] <= b <= j['bias_bounds'][1]:
                        sol.append(f'{x},{v},{d},{fv},{k},{g},{b}|' + ','.join(map(str, sorted((r['tick'] for r in R if not 0 <= r['tick'] + k < n or r['sensor'] != g * P[r['tick'] + k] + b)))))
    return sol[0]


@solves('Postfix Scriptorium')
def postfix_scriptorium(ob):
    j = ob[0]['json']
    F = {'ADD': lambda a, b: a + b, 'SUB': lambda a, b: a - b, 'MUL': lambda a, b: a * b, 'XOR': operator.xor, 'ROL': lambda a, b: a << b % 8 | a >> 8 - b % 8, 'MIX': lambda a, b: 3 * a + 5 * b}

    def ev(e, m):
        s = []
        for t in e:
            if isinstance(t, str):
                b = s.pop()
                a = s.pop()
                s.append(F[m[t]](a, b) & 255)
            else:
                s.append(t)
        return s[0]
    b_ = sorted(((sum((ev(q['expression'], m) == q['result'] for q in j['calibration'])), sorted(m.items())) for m in (dict(zip(j['operators'], q)) for q in itertools.permutations(F))), reverse=True)
    m = dict(b_[0][1])
    t = bytes((ev(e, m) for e in j['program']))
    return t.decode() + '|' + ','.join((f'{a}:{b}' for a, b in b_[0][1]))


@solves('Prism Matrix')
def prism_matrix(ob):
    j = ob[0]['json']
    c = ob[1]['json']
    p = j['modulus']
    S = j['samples']
    random.seed(1)
    pm = [max(range(6), key=lambda q: sum((l['canonical'][q] == l['exported'][i] for l in j['channel_labels']))) for i in range(6)]
    C = []
    for s in S:
        y = [0] * 6
        for i in range(6):
            y[pm[i]] = s['exported'][i]
        C.append((s['stimulus'], y, s['id']))
    while 1:
        T = random.sample(C, 7)
        M = [solve_mod([x + [1, y[r]] for x, y, _ in T], p, 7) for r in range(6)]
        if None in M:
            continue
        bad = [n for x, y, n in C if any((sum((a * b for a, b in zip(M[r], x + [1]))) % p != y[r] for r in range(6)))]
        if len(bad) == j['sample_faults']:
            break
    pv = c['initial_feedback']
    o = ''
    for b in c['blocks']:
        y = [0] * 6
        for i in range(6):
            y[pm[i]] = b[i]
        x = solve_mod([M[r][:6] + [y[r] - M[r][6]] for r in range(6)], p, 6)
        o += ''.join((c['alphabet'][(a - q) % p] for a, q in zip(x, pv)))
        pv = y
    A = o + '|' + ','.join(sorted(bad))
    return A


@solves('Erased Stripes')
def erased_stripes(ob):
    O = ob
    c = O[0]['json']
    L = {}
    for q in O[1:]:
        d = base64.b64decode(q['base64'])
        assert zlib.crc32(d[:-4]) == int.from_bytes(d[-4:], 'big')
        L[int.from_bytes(d[:2], 'big'), d[2]] = d[3:-4]
    f = b''
    for s in range(c['stripes']):
        m = [l for l in range(7) if (s, l) not in L]
        if m:
            v = bytes(c['block_bytes'])
            for l in range(7):
                if l not in m:
                    v = bytes((a ^ b for a, b in zip(v, L[s, l])))
            L[s, m[0]] = v
        f += b''.join((L[s, l] for l in range(6)))
    f = f[:c['size']]
    return f[256:304].decode()


@solves('Scarred Inscription')
def scarred_inscription(ob):
    j = ob[0]['json']
    al = j['alphabet']
    n = j['original_length']
    o = {}

    def lev(a, b):
        d = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            e = [i]
            for k, y in enumerate(b, 1):
                e.append(min(d[k] + 1, e[-1] + 1, d[k - 1] + (x != y)))
            d = e
        return d[-1]
    for r in j['records']:
        S = set()
        for c in sorted(r['copies'], key=len, reverse=True)[:1]:
            B = {c[:i] + c[i + 1:] for i in range(len(c))} if len(c) > n else {c[:i] + a + c[i:] for i in range(n) for a in al}
            for b in B:
                for i in range(n):
                    for a in al:
                        s = b[:i] + a + b[i + 1:]
                        if zlib.crc32(s.encode()) == r['crc32'] and all((lev(s, q) <= 2 for q in r['copies'])):
                            S.add(s)
        assert len(S) == 1, (r['index'], S)
        o[r['index']] = S.pop()
    A = ''.join((o[k] for k in sorted(o)))
    return A


@solves('Interaction Ghost')
def interaction_ghost(ob):
    j = ob[0]['json']
    R = j['rows']
    X = np.array([r['features'] for r in R], float)
    y = np.array([r['output'] for r in R], float)
    rng = np.random.default_rng(1)
    sol = set()
    for a, b in itertools.combinations(range(6), 2):
        M = np.c_[np.ones(len(R)), X, X[:, a] * X[:, b]]
        for _ in range(4):
            T = np.argsort(rng.random((4000, len(R))), 1)[:, :8]
            Q = M[T]
            ok = abs(np.linalg.det(Q)) > 1
            w = np.linalg.solve(Q[ok], y[T[ok]][..., None])[..., 0]
            r = np.rint(w)
            w = r[(abs(w - r).max(1) < 0.0001) & (abs(r).max(1) <= j['bound'])]
            for v in w:
                bad = [q['id'] for q, e in zip(R, M @ v != y) if e]
                if len(bad) == j['corrupt_rows'] and v[7]:
                    sol.add(f'{a},{b}|' + ','.join((str(int(z)) for z in v)) + '|' + ','.join(sorted(bad)))
    return sol.pop()


@solves('Residue Mirror')
def residue_mirror(ob):
    j = ob[0]['json']
    C = []
    for p, s, q, a, b, t, u in j['rows']:
        C.append((p, [v for v in range(p) if (v * v - s * v + q) % p == 0 and (a * v * v + b * v - t) % p == 0 and ((v ** 3 + 3 * v + 5 - u) % p == 0)]))
    A = None
    for ch in itertools.product(*[c[1] for c in C]):
        M = 1
        x = 0
        for (p, _), r in zip(C, ch):
            x += M * ((r - x) * pow(M, -1, p) % p)
            M *= p
        if x < 2 ** 105 and hashlib.sha256(str(x).encode()).hexdigest() == j['answer_sha256']:
            A = str(x)
    return A


@solves('Spectrum Card')
def spectrum_card(ob):
    O = {o['name']: o for o in ob}
    c = O['terminal-card.json']['json']
    w = lambda n: np.frombuffer(base64.b64decode(O[n]['base64'])[44:], '<i2').astype(float)
    T = w('training.wav')
    R = w('recording.wav')
    L = len(T) // 32
    k = L / c['nominal_training_samples']
    F = np.array(c['nominal_frequency_candidates']) / k
    cb = {}
    for i, s in enumerate(c['training_symbols']):
        V = abs(np.exp(-2j * np.pi * np.outer(F, np.arange(L)) / 8000) @ T[i * L:(i + 1) * L])
        o = np.argsort(-V)[:3]
        cb[s] = tuple(sorted(o[:2]))
        if V[o[2]] > 0.4 * V[o[1]]:
            pass
    al = c['alphabet']
    Z = np.concatenate([np.zeros((len(F), 1)), np.cumsum(R * np.exp(-2j * np.pi * np.outer(F, np.arange(len(R))) / 8000), 1)], 1)
    n = 6 + c['payload_symbols'] + 7
    P = np.array([cb[s] for s in al])
    best = []
    for d in c['actual_duration_delta_candidates']:
        for sg in (1, -1):
            for f in (0, 1):
                ed = np.r_[0, np.cumsum([L + sg * d * ((i + f) % 2) for i in range(n)])]
                for s in range(0, 601, 5):
                    q = ed + s
                    if q[-1] > len(R) + 20:
                        continue
                    q = np.minimum(q, len(R))
                    V = abs(Z[:, q[1:]] - Z[:, q[:-1]])
                    G = V[P[:, 0]] + V[P[:, 1]]
                    best.append((G.max(0).sum(), sg * d, f, s, ''.join((al[i] for i in G.argmax(0)))))
    best.sort(reverse=True)
    for b in best:
        m = b[4]
        v = 0
        for ch in m[70:]:
            v = v * 32 + al.index(ch)
        if m[:6] == c['sync'] and zlib.crc32(m[6:70].encode()) == v:
            nf = c['nominal_frequency_candidates']
            return m[6:70] + '|' + ','.join((f'{nf[cb[s][0]]}/{nf[cb[s][1]]}' for s in al))


@solves('Rotated Bit Bus')
def rotated_bit_bus(ob):
    j = ob[0]['json']
    PR = j['probes']
    mp = []
    for o in range(32):
        b = sorted(((sum((x >> k & 1 ^ p == y >> o & 1 for x, y in PR)), k, p) for k in range(32) for p in (0, 1)), reverse=True)
        mp.append(b[0][1:])
        assert b[0][0] > b[1][0] + 3, b[:2]
    A = b''.join((sum(((y >> o & 1 ^ p) << k for o, (k, p) in enumerate(mp))).to_bytes(4, 'little') for y in j['target'])).decode()
    return A


@solves('Cipher Cages')
def cipher_cages(ob):
    j = ob[0]['json']
    n = j['size']
    M = cp_model.CpModel()
    x = [M.NewIntVar(1, n, '') for _ in range(n * n)]
    for i in range(n):
        M.AddAllDifferent(x[i * n:i * n + n])
        M.AddAllDifferent(x[i::n])
    for c in j['cages']:
        M.Add(sum((x[q] for q in c['cells'])) == c['sum'])
    for q, v in j['givens']:
        M.Add(x[q] == v)
    s = cp_model.CpSolver()
    s.Solve(M)
    g = [s.Value(q) for q in x]
    return ''.join(map(str, g))


@solves('Network Projection')
def network_projection(ob):
    j = ob[0]['json']
    N = j['nodes']
    n = len(N)
    rng = np.random.default_rng(1)
    pm = [max(range(n), key=lambda q: sum((a[q] == b[i] for a, b in j['label_calibration']))) for i in range(n)]
    X = np.array([t['probe'] for t in j['probe_tests']], float)
    Y = np.array([t['measured'] for t in j['probe_tests']], float)
    W = [None] * n
    while any((w is None for w in W)):
        S = rng.permutation(len(X))[:n]
        if abs(np.linalg.det(X[S])) < 1:
            continue
        w = np.linalg.solve(X[S], Y[S])
        r = np.rint(w)
        for c in range(n):
            if W[c] is None and abs(w[:, c] - r[:, c]).max() < 1e-05 and (set(r[:, c]) <= {0, 1}) and ((X @ r[:, c] != Y[:, c]).sum() <= j['max_corrupt_per_channel']):
                W[c] = r[:, c].astype(int)
    Adj = np.zeros((n, n), int)
    for c in range(n):
        Adj[pm[c]] = W[c]
    A = ','.join((f'{N[a]}>{N[b]}' for a in range(n) for b in range(a + 1, n) if Adj[a, b])) + '|' + ','.join(map(str, pm))
    return A


@solves('Relative Datum')
def relative_datum(ob):
    O = {o['name']: o['json'] for o in ob}
    c = O['relative-control.json']
    B = O['beacon-ranges.json']
    T = {c['global_frame']: [(i, 1, 0) for i in range(3)]}
    ap = lambda f, p: tuple((s * p[a] + o for a, s, o in T[f]))
    prs = collections.defaultdict(list)
    for t in c['ties']:
        prs[t['a'], t['b']].append((t['a_local'], t['b_local'], t['id']))
        prs[t['b'], t['a']].append((t['b_local'], t['a_local'], t['id']))
    while len(T) < len(c['frames']):
        for (a, b), v in prs.items():
            if a in T and b not in T:
                tr = []
                for i in range(3):
                    q = max(((collections.Counter((ap(a, x)[i] - s * sg * y[k] for x, y, _ in v)).most_common(1)[0][::-1], k, s * sg) for k in range(3) for s in c['scales'] for sg in (1, -1))) if 0 else max(((lambda m: (m[1], k, s * sg, m[0]))(collections.Counter((ap(a, x)[i] - s * sg * y[k] for x, y, _ in v)).most_common(1)[0]) for k in range(3) for s in c['scales'] for sg in (1, -1)))
                    tr.append(q[1:])
                T[b] = tr
    bt = sorted((t['id'] for t in c['ties'] if ap(t['a'], t['a_local']) != ap(t['b'], t['b_local'])))
    S = [(np.array(ap(s['frame'], s['local'])), s['squared_range'], s['id']) for s in B['stations']]
    C = collections.Counter()
    for q in itertools.combinations(S, 4):
        M = np.array([2 * (q[i][0] - q[0][0]) for i in (1, 2, 3)], float)
        if abs(np.linalg.det(M)) < 1:
            continue
        x = np.linalg.solve(M, [float(q[i][0] @ q[i][0] - q[0][0] @ q[0][0] - q[i][1] + q[0][1]) for i in (1, 2, 3)])
        r = np.rint(x)
        if abs(x - r).max() < 0.001:
            C[tuple(r.astype(int).tolist())] += 1
    z = []
    for p, _ in C.most_common(5):
        ok = [i for P, d, i in S if ((P - p) ** 2).sum() == d]
        if len(ok) == B['genuine_ranges']:
            z.append((p, sorted((i for _, _, i in S if i not in ok))))
    return ','.join(map(str, z[0][0])) + '|' + ','.join(bt) + '|' + ','.join(z[0][1])


@solves('Parity Cathedral: Twin Choirs')
def parity_cathedral_twin_choirs(ob):
    random.seed(1)
    j = ob[0]['json']
    p = j['modulus']
    d = j['degree_each']
    W = [(r['x'], sum(r['unordered_pair']) % p, r['unordered_pair'][0] * r['unordered_pair'][1] % p) for r in j['rows'] if r['unordered_pair']]
    ev = lambda c, x: sum((k * pow(x, i, p) for i, k in enumerate(c))) % p
    while 1:
        s = solve_mod([[pow(x, i, p) for i in range(d + 1)] + [u] for x, u, _ in random.sample(W, d + 1)], p, d + 1)
        ok = [w for w in W if s and ev(s, w[0]) == w[1]]
        if len(ok) == len(W) - j['bad_pairs']:
            break
    bad = sorted((w[0] for w in W if w not in ok))
    q = solve_mod([[pow(x, i, p) for i in range(2 * d + 1)] + [v] for x, _, v in ok], p, 2 * d + 1)
    D = [(sum((s[i] * s[k - i] for i in range(max(0, k - d), min(k, d) + 1))) - 4 * q[k]) % p for k in range(2 * d + 1)]
    r = [0] * (d + 1)
    r[d] = sqrt_mod(D[2 * d], p)
    iv = pow(2 * r[d], -1, p)
    for k in range(d - 1, -1, -1):
        r[k] = (D[d + k] - sum((r[i] * r[d + k - i] for i in range(k + 1, d)))) * iv % p
    h = pow(2, -1, p)
    P = sorted([[(a + e) * h % p for a, e in zip(s, r)], [(a - e) * h % p for a, e in zip(s, r)]])
    A = '|'.join((','.join(map(str, z)) for z in (*P, bad)))
    return A


@solves('Adjacent Powers')
def adjacent_powers(ob):
    j = ob[0]['json']
    iv = {c: b for _, b, c in j['probes']}
    return ','.join((str(iv[t]) for t in j['target']))


@solves('Latent Channel')
def latent_channel(ob):
    j = ob[0]['json']
    S = j['states']
    T = j['transition_cost']
    E = j['emission_cost']
    o = j['observations']
    n = len(o)
    m = len(S)
    INF = 10 ** 9
    B = [[INF] * m for _ in range(n)]
    B[n - 1] = [0 if s == j['terminal'] else INF for s in range(m)]
    for i in range(n - 2, -1, -1):
        B[i] = [min((T[s][t] + E[t][o[i + 1]] + B[i + 1][t] for t in range(m))) for s in range(m)]
    p = j['start']
    c = 0
    r = ''
    for i in range(n):
        v = [T[p][t] + E[t][o[i]] + B[i][t] for t in range(m)]
        if i == 0:
            tot = min(v)
        p = v.index(min(v))
        r += S[p]
    return f'{tot}|{r}'

def archive_records(narc):
    low = narc[0::2]
    raw = bytes((low[i] & 15) << 4 | low[i + 1] & 15
                for i in range(0, len(low) - 1, 2))
    out, p = [], 0
    while p + 4 <= len(raw):
        n = struct.unpack('<I', raw[p:p + 4])[0]
        out.append(raw[p + 4:p + 4 + n])
        p += 4 + n
    return out


def open_record(cipher, seq, key):
    stream = hashlib.shake_256(b'NR' + struct.pack('>I', seq) + key)
    pad = stream.digest(len(cipher))
    return zlib.decompress(bytes(a ^ b for a, b in zip(cipher, pad)))


def puzzles(plain):
    assert plain[:4] == b'NRC4'
    p = 4
    while p < len(plain):
        n = struct.unpack('<I', plain[p:p + 4])[0]
        yield json.loads(plain[p + 4:p + 4 + n])
        p += 4 + n


def main():
    t0 = time.time()
    chunks = riff_chunks(open(sys.argv[1], 'rb').read())
    print({k: len(v) for k, v in chunks.items()})
    key = recover_dispatch(chunks['data'])
    print('dispatch', key.decode())
    records = archive_records(chunks['nARC'])
    for seq, cipher in enumerate(records[:-1], 1):
        answers = []
        for q in puzzles(open_record(cipher, seq, key)):
            answers.append(SOLVERS[q['record']](q['observations']))
            print(f'{seq:2d}  {q["record"]}', flush=True)
        key = '\n'.join(answers).encode()
    print(open_record(records[-1], len(records), key).decode())
    print(f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
