#!/usr/bin/env python3
"""Firefly Radio Silence - solver

pip install numpy pillow ortools
python3 Firefly_Radio_Silence.py Firefly_Radio_Silence.wav
"""
import base64
import hashlib
import hmac
import io
import itertools
import json
import random
import struct
import sys
import zlib
from collections import Counter, defaultdict
from functools import lru_cache

import numpy as np
from ortools.sat.python import cp_model
from PIL import Image


def chunks(b):
    """Walk the RIFF chunks of a WAV file."""
    o, out = 12, {}
    while o + 8 <= len(b):
        n = struct.unpack('<I', b[o + 4:o + 8])[0]
        out[b[o:o + 4]] = b[o + 8:o + 8 + n]
        o += 8 + n + (n & 1)
    return out


# ---------------------------------------------------------------- layer 1
def template(mode, k, n):
    t = np.arange(n) / n
    c = np.floor(16 * t).astype(int)
    pi, S, C = np.pi, np.sin, np.cos
    if mode == 'FSK':
        return S(2 * pi * (k + 2) * t)
    if mode == 'QAM':
        return ((2 * (k // 4) - 3) * S(10 * pi * t) + (2 * (k % 4) - 3) * C(10 * pi * t)) / 6
    if mode == 'WALSH':
        return np.array([1 - 2 * (bin(k & x).count('1') & 1) for x in c.tolist()])
    if mode == 'PPM':
        return (c == k) * 1.0
    if mode == 'MULTI':
        return sum((1 if k >> j & 1 else -1) * S(2 * pi * (j + 3) * t) for j in range(4)) / 4
    if mode == 'PWM':
        return np.where(c <= k, 1.0, -1.0)
    if mode == 'PSK':
        return S(12 * pi * t + 2 * pi * k / 16)
    if mode == 'CHIRP':
        return S(2 * pi * (3 * t + (k + 1) * t * t / 2))
    raise ValueError(mode)


def outer_layer(b):
    """Demodulate the 16 bursts, build the token, decrypt the inner WAV."""
    D = chunks(b)
    J = json.loads(D[b'bCFG'].rstrip(b'\0 '))
    sig, arc = J['signal'], J['archive']
    x = np.frombuffer(D[b'data'], '<i2').reshape(-1, 2).astype(float)
    cal = np.array(sig['calibration'], float)
    M = np.linalg.lstsq(cal, x[:len(cal)], rcond=None)[0].round()
    s = (x @ np.linalg.inv(M))[:, 0]
    token = b''
    for B in sig['bursts']:
        n = B['symbol_frames']
        y = s[B['frames'][0]:B['frames'][1]].reshape(-1, n)
        T = 1600 * np.array([template(B['mode'], k, n) for k in range(16)])
        E = ((y[:, None] - T[None]) ** 2).mean(2)
        # label map is k = a*label + c mod 16, fixed by the 4 training symbols
        _, a, c = min((sum(E[i, (a * l + c) % 16] for i, l in enumerate(B['training'])), a, c)
                      for a in range(1, 16, 2) for c in range(16))
        inv = pow(a, -1, 16)
        L = [inv * (int(k) - c) % 16 for k in E.argmin(1)][4:]
        token += bytes(L[i] * 16 + L[i + 1] for i in range(0, len(L), 2))
    token = token.hex()
    key = hashlib.sha256(token.encode()).digest()
    nonce, ct = bytes.fromhex(arc['nonce']), D[J['archive_chunk'].encode()]
    ks = b''.join(hmac.digest(key, nonce + struct.pack('>I', i), 'sha256')
                  for i in range(len(ct) // 32 + 1))[:len(ct)]
    pt = (int.from_bytes(ct, 'big') ^ int.from_bytes(ks, 'big')).to_bytes(len(ct), 'big')
    inner = zlib.decompress(pt)
    assert hashlib.sha256(inner).hexdigest() == arc['sha256']
    return token, inner


# ---------------------------------------------------------------- layer 2
def dtmf(z, n, rate=8000, scale=0.975):
    f = np.array([697, 770, 852, 941, 1209, 1336, 1477, 1633]) * scale / rate
    keys, q = [], []
    for i in range(int(round(len(z) / n))):
        y = z[int(i * n + .12 * n):int((i + 1) * n - .12 * n)]
        t = np.arange(len(y))
        Z = abs(np.exp(-2j * np.pi * np.outer(f, t)) * np.hanning(len(t)) @ y)
        lo, hi = np.sort(Z[:4]), np.sort(Z[4:])
        keys.append(int(Z[:4].argmax() * 4 + Z[4:].argmax()))
        q.append(min(lo[-1] / lo[-2], hi[-1] / hi[-2]))
    return keys, np.median(q) + 3 * np.percentile(q, 10)


def hamming(c):
    s = 0
    for i in range(7):
        if c[i]:
            s ^= i + 1
    if s:
        c[s - 1] ^= 1
    return c[2] * 8 + c[4] * 4 + c[5] * 2 + c[6]


def inner_radio(inner):
    """Decode the L-R DTMF packets into the dispatch string."""
    D = chunks(inner)
    d = np.frombuffer(D[b'data'], '<i2').reshape(-1, 2).astype(float)
    quiet = np.convolve(abs(d[:, 0]), np.ones(60) / 60, 'same') < 1200
    e = np.flatnonzero(np.diff(np.r_[0, quiet.astype(int), 0]))
    gaps = [(int(a), int(b)) for a, b in zip(e[::2], e[1::2]) if b - a > 100]
    z = d[:, 0] - d[:, 1]
    rows = []
    for (_, a), (b, _) in zip(gaps, gaps[1:]):
        seg = z[a + 29:b - 29]
        best = max((dtmf(seg, len(seg) / K)[::-1] for K in range(len(seg) // 625, len(seg) // 470 + 1)),
                   key=lambda t: t[0])
        rows.append(best[1])
    pilot = {k: '%X' % i for i, k in enumerate(rows[0])}
    assert len(pilot) == 16
    packets = defaultdict(list)
    for r in rows[1:]:
        s = ''.join(pilot[k] for k in r)
        assert s[:6] == 'DABCA1'
        L = int(s[6:9], 16)
        n = 2 * L
        bits = [int(c) for h in s[9:] for c in f'{int(h, 16):04b}'][:7 * n]
        v = [hamming([bits[c * n + i] for c in range(7)]) for i in range(n)]
        p = bytes(v[2 * i] * 16 + v[2 * i + 1] for i in range(L))
        if zlib.crc32(p[:-4]) == int.from_bytes(p[-4:], 'big'):
            packets[p[2]].append(p)
    for q in itertools.product(*[packets[k] for k in sorted(packets)]):
        s = b''.join(p[9:9 + p[8]] for p in q)
        if all(zlib.crc32(s) == int.from_bytes(p[4:8], 'big') for p in q):  # stream CRC rejects decoys
            break
    else:
        raise SystemExit('no packet set matches the stream CRC')
    a = np.frombuffer(D[b'nARC'], '<u2') & 15
    s2 = (a[::2] * 16 + a[1::2]).astype(np.uint8).tobytes()
    recs, o = [], 0
    while o < len(s2):
        n = struct.unpack('<I', s2[o:o + 4])[0]
        recs.append(s2[o + 4:o + 4 + n])
        o += 4 + n
    return zlib.decompress(s), recs


# ---------------------------------------------------------------- layer 3
def open_record(i, c, prev):
    k = hashlib.shake_256(b'QB' + struct.pack('>I', i) + prev).digest(len(c))
    return zlib.decompress(bytes(a ^ b for a, b in zip(c, k)))


def puzzles(r):
    assert r[:4] == b'NRC4'
    o, out = 4, []
    while o < len(r):
        n = struct.unpack('<I', r[o:o + 4])[0]
        out.append(json.loads(r[o + 4:o + 4 + n]))
        o += 4 + n
    return out


# Record 1: Unglossed Register / Serpentine Film
def record1(R):
    J = R[0]['observations'][0]['json']
    ex = [(e['gloss'], e['encoded']) for e in J['examples']]

    def fit(D, g, e):

        def go(i, o, D2):
            if i == len(g):
                if o == len(e):
                    yield D2
                return
            c = g[i]
            if c in D2:
                if e.startswith(D2[c], o):
                    yield from go(i + 1, o + len(D2[c]), D2)
                return
            for l in (2, 3, 4):
                w = e[o:o + l]
                if len(w) < l:
                    break
                if any((w.startswith(v) or v.startswith(w) for v in D2.values())):
                    continue
                yield from go(i + 1, o + l, {**D2, c: w})
        yield from go(0, 0, D)
    sols = []

    def solve(D, rem):
        if len(sols) > 3:
            return
        best = None
        for t in rem:
            L = []
            for x in fit(D, *t):
                L.append(x)
                if best and len(L) >= len(best[1]):
                    break
            if best is None or len(L) < len(best[1]):
                best = (t, L)
            if len(L) <= 1:
                break
        if best is None:
            sols.append(D)
            return
        for x in best[1]:
            solve(x, [t for t in rem if t != best[0]])
    solve({}, ex)
    D = sols[0]
    K = R[1]['observations'][0]['json']
    im = {}
    for y, row, m in K['rows']:
        m = m ^ 17
        v = [p ^ m for p in row]
        im[y] = v[::-1] if y & 1 else v
    f = sum((im[y] for y in range(12)), [])
    a = K['alphabet']
    c = ''.join((a[f[i]] for i in K['indices']))
    L = R[0]['observations'][1]['json']
    e = L['encoded']
    o = 0
    m = ''
    inv = {v: k for k, v in D.items()}
    while o < len(e):
        for l in (2, 3, 4):
            if e[o:o + l] in inv:
                m += inv[e[o:o + l]]
                o += l
                break
        else:
            raise 0
    return [m + '|' + ','.join((D[c] for c in J['symbols'])), c]


# Record 2: Binary Lattice / Reordered Alphabet
def record2(R):
    J = R[0]['observations'][0]['json']
    T = J['traces']
    n = 20
    random.seed(1)

    def gf(rows):
        piv = {}
        for r in rows:
            for p, v in piv.items():
                if r >> p & 1:
                    r ^= v
            l = r & (1 << 21) - 1
            if not l:
                continue
            p = l.bit_length() - 1
            for q in piv:
                if piv[q] >> p & 1:
                    piv[q] ^= r
            piv[p] = r
        return sum(((v >> 21 & 1) << p for p, v in piv.items())) if len(piv) == 21 else None
    par = lambda v: bin(v).count('1') & 1
    M = []
    for b in range(20):
        rows = [x | 1 << 20 | (y >> b & 1) << 21 for x, y in T]
        while 1:
            s = gf(random.sample(rows, 24))
            if s is None:
                continue
            er = sum((par(r & (s | 1 << 21)) for r in rows))
            if er <= 9:
                break
        M.append((s, er))
    out = []
    for y in J['capture']:
        rows = [s & 1048575 | (y >> b & 1 ^ s >> 20 & 1) << 21 for b, (s, _) in enumerate(M)] + [1 << 20]
        out.append(gf(rows))
    A0 = ','.join(('%05x' % v for v in out))
    C = R[1]['observations'][0]['json']
    rec = R[1]['observations'][1]['json']
    mp = {}
    for e in C['examples']:
        c = base64.b32encode(bytes.fromhex(e['raw'])).decode().rstrip('=')
        for a, b in zip(e['encoded'], c):
            assert mp.setdefault(a, b) == b
    g = {r['order']: r['content'] for r in rec if zlib.crc32(r['content'].encode()) == r['crc32']}
    t = ''.join((mp[c] for k in sorted(g) for c in g[k]))
    z = base64.b32decode(t + '=' * (-len(t) % 8))
    return [A0, z[256:304].decode()]


# Record 3: Lane Permutation / Latent Channel
def record3(R):
    O = R[0]['observations']
    C = O[0]['json']
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in C['calibration']]
    lanes = [base64.b64decode(O[i + 1]['base64']) for i in range(8)]
    w = [bytearray(8) for _ in lanes[0]]
    used = []
    for s in range(8):
        p, m = max(((p, Counter((a[p] ^ b[s] for a, b in cal)).most_common(1)[0]) for p in range(8)), key=lambda t: t[1][1])
        used.append((p, m))
        for i, x in enumerate(lanes[s]):
            w[i][p] = x ^ m[0]
    z = b''.join(w)[:C['size']]
    A0 = z[256:304].decode()
    J = R[1]['observations'][0]['json']
    T = J['transition_cost']
    E = J['emission_cost']
    ob = J['observations']
    N = len(T)
    INF = 10 ** 9
    suf = [0 if j == J['terminal'] else INF for j in range(N)]
    S = [suf]
    for o in ob[:0:-1]:
        S.insert(0, [min((T[i][j] + E[j][o] + S[0][j] for j in range(N))) for i in range(N)])
    p = J['start']
    path = ''
    tot = 0
    for t, o in enumerate(ob):
        c = [T[p][j] + E[j][o] + S[t][j] for j in range(N)]
        j = c.index(min(c))
        if t == 0:
            opt = min(c)
        tot += T[p][j] + E[j][o]
        p = j
        path += J['states'][j]
    return [A0, f'{opt}|{path}']


# Record 4: Projection Calc / Broken Directory
def record4(R):
    J = R[0]['observations'][0]['json']
    W, H = (J['width'], J['height'])
    m = cp_model.CpModel()
    x = [m.NewIntVar(0, 3, '') for _ in range(W * H)]
    for r in range(H):
        m.Add(sum(x[r * W:r * W + W]) == J['row_totals'][r])
    for c in range(W):
        m.Add(sum(x[c::W]) == J['column_totals'][c])
    b = []
    for q in J['measurements']:
        v = m.NewBoolVar('')
        b.append(v)
        m.Add(sum((k * y for k, y in zip(q['mask'], x) if k)) == q['reading']).OnlyEnforceIf(v.Not())
    m.Add(sum(b) <= J['faults'])
    s = cp_model.CpSolver()
    s.parameters.num_workers = 2
    s.parameters.max_time_in_seconds = 400
    st = s.Solve(m)
    assert s.StatusName(st) in ('OPTIMAL', 'FEASIBLE')
    X = [s.Value(v) for v in x]
    bad = [q['id'] for q in J['measurements'] if sum((k * y for k, y in zip(q['mask'], X))) != q['reading']]
    A0 = ''.join(map(str, X)) + '|' + ','.join(sorted(bad))
    O = R[1]['observations']
    C = O[0]['json']
    B = set()
    for f in O[1:]:
        d = base64.b64decode(f['base64'])
        for rev in 'AB':
            if rev == 'A':
                t, o, l, c = struct.unpack('<BBHI', d[:8])
            else:
                c, o, t, l = struct.unpack('>IBBH', d[:8])
            p = d[8:]
            if l != len(p) or l % 2:
                continue
            k = (t ^ o * 29) & 255
            p = bytes((v ^ k for v in p))
            z = b''
            good = 1
            for i in range(0, l, 2):
                n, v = (p[i], p[i + 1]) if rev == 'A' else (p[i + 1], p[i])
                if n == 0:
                    good = 0
                    break
                z += bytes([v]) * n
            if not good:
                continue
            q = 0
            out = bytearray()
            for v in z:
                q ^= v
                out.append(q)
            if zlib.crc32(out) == c:
                B.add((o, t, c, bytes(out)))
    by = defaultdict(list)
    for q in B:
        by[q[0], q[1]].append(q)
    n = C['blocks']

    @lru_cache(None)
    def cnt(i, t):
        if i == n:
            return 0
        return sum(((1 if q[2] == C['terminal_crc32'] else 0) if i == n - 1 else cnt(i + 1, q[2] & 255) for q in by[i % 8, t]))

    def go(i, t, h, z):
        for q in by[i % 8, t]:
            h2 = h.copy()
            h2.update(q[3])
            if i == n - 1:
                if q[2] == C['terminal_crc32'] and h2.hexdigest() == C['archive_sha256']:
                    return z + q[3]
            elif cnt(i + 1, q[2] & 255):
                r = go(i + 1, q[2] & 255, h2, z + q[3])
                if r:
                    return r
    z = go(0, 0, hashlib.sha256(), b'')
    return [A0, z.decode()]


# Record 5: Detuned Pilot / Resonance Kernel
def record5(R):
    O = {x['name']: x for x in R[0]['observations']}
    C = O['receiver-card.json']['json']

    def wav(b):
        D = {}
        o = 12
        while o + 8 <= len(b):
            n = struct.unpack('<I', b[o + 4:o + 8])[0]
            D[b[o:o + 4]] = b[o + 8:o + 8 + n]
            o += 8 + n + (n & 1)
        ch, sr = struct.unpack('<HI', D[b'fmt '][2:8])
        return (sr, np.frombuffer(D[b'data'], '<i2').reshape(-1, ch).astype(float))
    sr, p = wav(base64.b64decode(O['pilot.wav']['base64']))
    d = p[:, 0] - p[:, 1]
    nz = np.flatnonzero(d)
    br = np.flatnonzero(np.diff(nz) > 20)
    runs = [(int(a[0]), int(a[-1]), len(a)) for a in np.split(nz, br + 1)]
    L = [b - a + 1 for a, b, _ in runs]
    rs = [l / n for l, n in zip(L, C['low_nominal_hz'] and C['nominal_pilot_samples'])]
    sr, x = wav(base64.b64decode(O['receiver.wav']['base64']))
    d = x[:, 0] - x[:, 1]
    al = C['alphabet']
    lo = C['low_nominal_hz']
    hi = C['high_nominal_hz']
    best = None
    for rr in sorted(set((round(v, 4) for l, n in zip(L, C['nominal_pilot_samples']) for v in (l / n, (l + 1) / n, (l + 2) / n)))):
        D = [rr * n for n in C['nominal_pilot_samples']]
        t = np.arange(len(d)) / sr
        cum = [np.r_[0, np.cumsum(d * np.exp(-2j * np.pi * f / rr * t))] for f in lo + hi]
        cum = np.array(cum)
        for first in (0, 1):
            for st in range(0, 1001, 4):
                e = [st]
                for i in range(61):
                    e.append(e[-1] + D[(i + first) % 2])
                e = np.round(e).astype(int)
                if e[-1] > len(d):
                    continue
                Z = abs(cum[:, e[1:]] - cum[:, e[:-1]])
                a = Z[:4].argmax(0)
                b = Z[4:].argmax(0)
                s = ''.join((al[i * 8 + j] for i, j in zip(a, b)))
                if s[:6] == C['sync']:
                    v = Z.max(0).sum()
                    m = s[6:54]
                    crc = 0
                    for c in s[54:]:
                        crc = crc * 32 + al.index(c)
                    good = zlib.crc32(m.encode()) == crc
                    if best is None or (good, v) > best[0]:
                        best = ((good, v), rr, first, st, m)
    J = R[1]['observations'][0]['json']
    T = J['trials']
    S = R[1]['observations'][1]['json']
    random.seed(2)
    A = np.array([t[0] + [1] for t in T], float)
    y = np.array([t[1] for t in T], float)
    y2 = y - A[:, 0]
    A2 = A[:, 1:]
    while 1:
        q = random.sample(range(len(T)), 9)
        try:
            k = np.linalg.solve(A2[q], y2[q])
        except Exception:
            continue
        k = k.round()
        e = (abs(A2 @ k - y2) > 0.01).sum()
        if e <= J['faults']:
            break
    K = [1] + [int(v) for v in k]
    s = S['samples']
    n = len(s)
    for r in range(n):
        h = S['history_oldest_first'][:]
        o = []
        for v in s[r:] + s[:r]:
            c = v - K[-1] - sum((K[i] * h[-i] for i in range(1, 9)))
            if not 0 <= c < 256:
                break
            h.append(c)
            o.append(c)
        if len(o) == n and zlib.crc32(bytes(o)) == S['message_crc32']:
            msg = bytes(o).decode()
    return [best[4], msg + '|' + ','.join(map(str, K))]


# Record 6: Feedback Alphabet / Lost Codebook
def record6(R):
    J = R[0]['observations'][0]['json']
    P = J['probes']
    tg = J['target']
    A0 = None
    q = 251
    for a in range(q):
        for p in range(5, 11):
            cs = [Counter() for _ in range(p)]
            tot = 0
            iv = Counter()
            for m, c in P:
                for i in range(1, len(m)):
                    cs[i % p][(c[i] - m[i] - a * c[i - 1]) % q] += 1
                    tot += 1
            ks = [x.most_common(1)[0] for x in cs]
            if tot - sum((v for _, v in ks)) > 4:
                continue
            k = [v for v, _ in ks]
            iv = Counter(((c[0] - m[0] - k[0]) % q for m, c in P)).most_common(1)[0][0]
            o = [(tg[0] - k[0] - iv) % q] + [(tg[i] - k[i % p] - a * tg[i - 1]) % q for i in range(1, len(tg))]
            t = bytes(o)
            if hashlib.sha256(t).hexdigest() == J['answer_sha256']:
                A0 = t.decode()
    J = R[1]['observations'][0]['json']
    b = J['transmitted_bits']
    n = len(b)
    PL = J['partial_lengths']
    miss = sorted((c for c in PL if PL[c] is None))
    lens = [(n - i + 3) // 4 for i in range(4)]
    off = [sum(lens[:i]) for i in range(4)]
    pos = [off[i % 4] + i // 4 for i in range(n)]
    W = [[(s, l) for l in J['burst_lengths'] for s in range(a, e - l + 1)] for a, e in J['burst_windows']]
    sol = set()
    for pm in set(itertools.permutations(J['erased_length_multiset'])):
        L = {**PL, **dict(zip(miss, pm))}
        code = 0
        pl = 0
        D = {}
        for l, c in sorted(((l, c) for c, l in L.items())):
            code <<= l - pl if pl else 0
            pl = l
            D[l, code] = c
            code += 1
        for w in itertools.product(*W):
            t = [int(x) for x in b]
            for s, l in w:
                for i in range(s, s + l):
                    t[i] ^= 1
            v = l = 0
            o = ''
            for i in pos:
                v = v * 2 + t[i]
                l += 1
                if (l, v) in D:
                    o += D[l, v]
                    v = l = 0
            if l == 0 and len(o) == J['plaintext_length'] and (zlib.crc32(o.encode()) == J['crc32']):
                sol.add(o + '|' + ','.join(('%d:%d' % x for x in w)) + '|' + ','.join(('%s:%d' % x for x in zip(miss, pm))))
    return [A0, *sol]


# Record 7: Overlapping Frames / Sequence Alignment
def record7(R):
    O = {x['name']: x for x in R[0]['observations']}
    C = O['receiver.json']['json']
    x = np.frombuffer(base64.b64decode(O['capture.i16']['base64']), '<i2').astype(float)
    p = np.frombuffer(base64.b64decode(O['pilot.i16']['base64']), '<i2')
    r = np.diff(np.r_[0, np.flatnonzero(np.diff(np.sign(p))) + 1, len(p)])
    base = r.min()
    P = [q for q in C['extra_period_candidates'] if all(((r[i] > base) == ((i + 1) % q == 0) for i in range(len(r) - 1)))]
    P = P[0]
    nb = 16 + C['payload_bytes'] * 14
    nc = nb * 31
    e = np.r_[0, np.cumsum([base + ((i + 1) % P == 0) for i in range(nc)])]
    cs = np.r_[0, np.cumsum(x)]
    sy = np.array([1 if c == '1' else -1 for c in C['sync']])
    res = []
    for ci, c in enumerate(C['chip_candidates']):
        c = np.array(c)
        for s in range(*C['start_interval']):
            if s + e[-1] > len(x):
                break
            ch = cs[s + e[1:]] - cs[s + e[:-1]]
            b = ch.reshape(-1, 31) @ c
            res.append((abs(b[:16] @ sy), ci, s, b))
    res.sort(key=lambda t: -t[0])
    A0 = None
    for v, ci, s, b in res[:40]:
        b = b * np.sign(b[:16] @ sy)
        bits = (b[16:] > 0).astype(int)
        m = bits.reshape(7, -1).T
        nb_ = []
        for w in m:
            w = list(w)
            z = 0
            for i in range(7):
                z ^= (i + 1) * w[i]
            if z:
                w[z - 1] ^= 1
            nb_.append(w[2] * 8 + w[4] * 4 + w[5] * 2 + w[6])
        d = bytes((nb_[i] * 16 + nb_[i + 1] for i in range(0, len(nb_), 2)))
        if zlib.crc32(d[:32]) == int.from_bytes(d[32:], 'big'):
            A0 = d[:32].decode()
            break
    J = R[1]['observations'][0]['json']
    a, b = (J['first'], J['second'])
    n, m = (len(a), len(b))
    S, D, I = (J['substitution'], J['deletion'], J['insertion'])
    F = [[0] * (m + 1) for _ in range(n + 1)]

    def opts(i, j):
        o = []
        if i < n:
            o.append((F[i + 1][j] + D[a[i]], 'D', i + 1, j))
        if j < m:
            o.append((F[i][j + 1] + I[b[j]], 'I', i, j + 1))
        if i < n and j < m:
            o.append((F[i + 1][j + 1] + S[a[i]][b[j]], 'M', i + 1, j + 1))
        return o
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i < n or j < m:
                F[i][j] = min(opts(i, j))[0]
    i = j = 0
    o = ''
    while i < n or j < m:
        _, c, i, j = min(opts(i, j))
        o += c
    A1 = f'{F[0][0]}|{o}'
    return [A0, A1]


# Record 8: Unwritten Parities / Fractional Press
def record8(R):
    J = R[0]['observations'][0]['json']
    K = {int(k): v for k, v in J['known'].items()}
    n = J['width'] ** 2
    piv = {}

    def add(r):
        for p, v in piv.items():
            if r >> p & 1:
                r ^= v
        l = r & (1 << n) - 1
        if l:
            p = l.bit_length() - 1
            for q in piv:
                if piv[q] >> p & 1:
                    piv[q] ^= r
            piv[p] = r
        else:
            assert r == 0
    for k, v in K.items():
        add(1 << k | v << n)
    for q in J['parities']:
        add(sum((1 << c for c in q['cells'])) | q['parity'] << n)
    A0 = ''.join((str(piv[i] >> n & 1) for i in range(n)))
    J = R[1]['observations'][0]['json']
    w = J['weights']
    T = sum(w)
    N = int(J['tag_hex'], 16)
    D = 1 << J['denominator_power']
    o = ''
    for _ in range(J['length']):
        N *= T
        c = 0
        for a, k in zip(J['alphabet'], w):
            if N < (c + k) * D:
                break
            c += k
        o += a
        N -= c * D
        D *= k
    return [A0, o]


# Record 9: Sheared Codebook / Triangular Function
def record9(R):
    O = {x['name']: x['json'] for x in R[0]['observations']}
    C = O['capture.json']
    K = O['codebook-calibration.json']

    def enc(v):
        a, b, c, d = (v >> 3 & 1, v >> 2 & 1, v >> 1 & 1, v & 1)
        return [a ^ b ^ d, a ^ c ^ d, a, b ^ c ^ d, b, c, d]
    T = K['training']
    pm = []
    po = []
    for j in range(7):
        s = sorted(((sum((enc(v)[i] ^ p == w[j] for v, w in T)), i, p) for i in range(7) for p in (0, 1)), reverse=True)
        pm.append(s[0][1])
        po.append(s[0][2])
    tg = {t['tag']: t['actual_plane'] for t in K['plane_tags']}
    n = C['word_count']
    pl = {tg[t]: C['bits'][k * n:k * n + n] for k, t in enumerate(C['planes'])}
    nb = []
    for i in range(n):
        w = [0] * 7
        for j in range(7):
            w[pm[j]] = int(pl[j][i]) ^ po[j]
        z = 0
        for k in range(7):
            z ^= (k + 1) * w[k]
        if z:
            w[z - 1] ^= 1
        nb.append(w[2] * 8 + w[4] * 4 + w[5] * 2 + w[6])
    d = bytes((nb[i] * 16 + nb[i + 1] for i in range(0, n, 2)))
    A0 = d[:-4].decode() + '|' + ','.join(map(str, pm)) + '|' + ''.join(map(str, po))
    J = R[1]['observations'][0]['json']
    P = J['probes']
    W = J['width']
    m = len(P)
    X = [sum(((x >> b & 1) << k for k, (x, _) in enumerate(P))) for b in range(W)]
    Y = [sum(((y >> b & 1) << k for k, (_, y) in enumerate(P))) for b in range(W)]
    B = []

    def red(v):
        c = 0
        for p, q, co in B:
            if v >> p & 1:
                v ^= q
                c ^= co
        return (v, c)

    def push(v, co):
        v, c = red(v)
        assert v
        B.append((v.bit_length() - 1, v, c ^ co))
    push((1 << m) - 1, 1 << W)
    F = []
    for i in range(W):
        y, c = red(Y[i] ^ X[i])
        cand = []
        if i < 2:
            assert y == 0
            cand = [(c, None)]
        else:
            for a, b in itertools.combinations(range(i), 2):
                z, e = red(X[a] & X[b])
                if z == y:
                    cand.append((c ^ e, (a, b)))
        F.append(cand[0])
        push(X[i], 1 << i)
    o = b''
    for y in J['target']:
        x = 0
        for i in range(W):
            c, ab = F[i]
            v = y >> i & 1 ^ bin(c & x).count('1') & 1 ^ c >> W & 1
            if ab:
                v ^= x >> ab[0] & 1 & (x >> ab[1] & 1)
            x |= v << i
        o += x.to_bytes(3, 'little')
    o = o.rstrip(b'\x00')
    return [A0, o.decode()]


# Record 10: Erased Stripes / Stripe Morgue
def record10(R):
    O = R[0]['observations']
    C = O[0]['json']
    S = defaultdict(dict)
    bs = C['block_bytes']
    for f in O[1:]:
        d = base64.b64decode(f['base64'])
        assert zlib.crc32(d[:-4]) == int.from_bytes(d[-4:], 'big')
        S[d[0] * 256 + d[1]][d[2]] = d[3:-4]
    z = b''
    D = C['data_lanes']
    for s in range(C['stripes']):
        L = S[s]
        miss = [i for i in range(D + 1) if i not in L]
        assert len(miss) < 2
        if miss:
            x = 0
            for v in L.values():
                x ^= int.from_bytes(v, 'big')
            L[miss[0]] = x.to_bytes(bs, 'big')
        z += b''.join((L[i] for i in range(D)))
    z = z[:C['size']]
    A0 = z[256:304].decode()
    O = R[1]['observations']
    C = O[0]['json']
    q = C['field']
    G = defaultdict(list)
    for f in O[1:]:
        d = base64.b64decode(f['base64'])
        G[d[:10]].append((d[10], struct.unpack('>20H', d[11:51]), f['name'].split('/')[-1][:-4]))

    def coef(xs):
        out = []
        for i, a in enumerate(xs):
            p = [1]
            den = 1
            for j, b in enumerate(xs):
                if i == j:
                    continue
                p = [((p[k - 1] if k else 0) - b * (p[k] if k < len(p) else 0)) % q for k in range(len(p) + 1)]
                den = den * (a - b) % q
            iv = pow(den, -1, q)
            out.append([v * iv % q for v in p])
        return out
    bad = []
    ch = {}
    for g, s in G.items():
        sol = []
        for rm in itertools.combinations(range(len(s)), C['corrupt_per_group']):
            k = [t for i, t in enumerate(s) if i not in rm]
            L = coef([t[0] for t in k[:8]])
            cf = [[sum((L[i][r] * k[i][1][c] for i in range(8))) % q for c in range(20)] for r in range(8)]
            if all((sum((cf[r][c] * pow(t[0], r, q) for r in range(8))) % q == t[1][c] for t in k[8:] for c in range(20))):
                sol.append((rm, cf))
        assert len(sol) == 1, (g, len(s), len(sol))
        rm, cf = sol[0]
        bad += [s[i][2] for i in rm]
        b = bytes((v for r in cf for v in r))
        n = b[1]
        assert zlib.crc32(b[:2 + n]) == int.from_bytes(b[2 + n:6 + n], 'big'), b
        ch[b[0]] = b[2:2 + n].decode()
    A1 = ''.join((ch[i] for i in sorted(ch))) + '|' + ','.join(sorted(bad))
    return [A0, A1]


# Record 11: Circular Multiplication / Spectrum Card
def record11(R):
    J = R[0]['observations'][0]['json']
    q = J['p']
    n = 17

    def solve(A, b):
        N = len(A)
        M = [r[:] + [v] for r, v in zip(A, b)]
        for c in range(N):
            p = next((i for i in range(c, N) if M[i][c] % q), None)
            if p is None:
                return None
            M[c], M[p] = (M[p], M[c])
            iv = pow(M[c][c], -1, q)
            M[c] = [v * iv % q for v in M[c]]
            for i in range(N):
                if i != c and M[i][c]:
                    f = M[i][c]
                    M[i] = [(a - f * b) % q for a, b in zip(M[i], M[c])]
        return [r[-1] for r in M]
    circ = lambda x: [[x[(i - j) % n] for j in range(n)] for i in range(n)]
    k = Counter((tuple(solve(circ(x), y) or ()) for x, y in J['probes'])).most_common(2)
    k = list(k[0][0])
    o = bytes((v if v < 256 else 0 for y in J['target'] for v in solve(circ(k), y))).rstrip(b'\x00')
    A0 = o.decode()
    O = {x['name']: x for x in R[1]['observations']}
    C = O['terminal-card.json']['json']

    def wav(b):
        D = {}
        o = 12
        while o + 8 <= len(b):
            l = struct.unpack('<I', b[o + 4:o + 8])[0]
            D[b[o:o + 4]] = b[o + 8:o + 8 + l]
            o += 8 + l + (l & 1)
        return (struct.unpack('<HHI', D[b'fmt '][:8]), np.frombuffer(D[b'data'], '<i2').astype(float))
    h, t = wav(base64.b64decode(O['training.wav']['base64']))
    h2, x = wav(base64.b64decode(O['recording.wav']['base64']))
    sr = h[2]
    TS = C['training_symbols']
    L = len(t) // 32
    f = L / C['nominal_training_samples']
    fr = C['nominal_frequency_candidates']

    def cum(s):
        k = np.arange(len(s)) / sr
        return np.array([np.r_[0, np.cumsum(s * np.exp(-2j * np.pi * g / f * k))] for g in fr])
    ct = cum(t)
    cb = {}
    for i, c in enumerate(TS):
        Z = abs(ct[:, (i + 1) * L] - ct[:, i * L])
        s = np.argsort(-Z)
        cb[c] = tuple(sorted((int(s[0]), int(s[1]))))
    assert len(set(cb.values())) == 32
    cx = cum(x)
    al = C['alphabet']
    I = np.array([cb[c] for c in al])
    N = 6 + C['payload_symbols'] + 7
    hit = {}
    for dl in C['actual_duration_delta_candidates']:
        for base in (L, L - dl, L - dl // 2):
            for first in (0, 1):
                du = [base + dl * ((i + first) % 2) for i in range(N)]
                for st in range(0, 601):
                    e = st + np.r_[0, np.cumsum(du)]
                    if e[-1] > len(x):
                        break
                    Z = abs(cx[:, e[1:]] - cx[:, e[:-1]]) ** 2
                    sc = Z[I[:, 0]] + Z[I[:, 1]]
                    s = ''.join((al[i] for i in sc.argmax(0)))
                    if s[:6] != C['sync']:
                        continue
                    m = s[6:-7]
                    crc = 0
                    for c in s[-7:]:
                        crc = crc * 32 + al.index(c)
                    if zlib.crc32(m.encode()) == crc:
                        hit[m] = max(hit.get(m, (0,)), (sc.max(0).sum(), base, dl, first, st))
    m, = hit
    A1 = m + '|' + ','.join(('%d/%d' % (fr[cb[c][0]], fr[cb[c][1]]) for c in al))
    return [A0, A1]


# Record 12: Calibration Film / Numbered Shares
def record12(R):
    O = R[0]['observations']
    C = O[0]['json']
    b = base64.b64decode(O[1]['base64'])
    W, H = (C['width'], C['height'])
    px = b[-W * H * 3:]
    red = px[::3]
    pr = {sorted(c['samples'])[1]: c['nibble'] for c in C['calibration']}
    nb = []
    for y in range(H):
        r = red[y * W:y * W + W]
        s = C['row_left_shifts'][y] % W
        r = r[-s:] + r[:-s] if s else r
        nb += [pr[min(pr, key=lambda p: abs(p - v))] for v in r]
    z = bytes((nb[i] * 16 + nb[i + 1] for i in range(0, len(nb) - 1, 2)))[:C['size']]
    A0 = z[256:304].decode()
    J = R[1]['observations'][0]['json']
    p = J['p']
    mp = {((x * x + 17 * x + 9) % p, (x ** 3 + 3 * x) % p): x for x in range(1, 101)}
    S = [(mp.get((a, b)), y) for a, b, y in J['shares']]
    S = [s for s in S if s[0]]
    random.seed(1)
    while 1:
        q = random.sample(S, 12)
        c = [0] * 12
        for i, (a, y) in enumerate(q):
            P = [1]
            d = 1
            for j, (b, _) in enumerate(q):
                if i != j:
                    P = [((P[k - 1] if k else 0) - b * (P[k] if k < len(P) else 0)) % p for k in range(len(P) + 1)]
                    d = d * (a - b) % p
            f = y * pow(d, -1, p)
            c = [(u + f * v) % p for u, v in zip(c, P)]
        if sum((sum((v * pow(x, k, p) for k, v in enumerate(c))) % p == y for x, y in S)) >= len(S) - 9:
            break
    A1 = ','.join(map(str, c))
    return [A0, A1]


# Record 13: Column Cipher / Scarred Inscription
def record13(R):
    J = R[0]['observations'][0]['json']
    n = 7
    S = []
    pr = [(a[i:i + n], b[i:i + n]) for a, b in J['probes'] for i in range(0, len(a), n)]

    def mp(i, j, f):
        f = dict(f)
        g = {v: k for k, v in f.items()}
        for a, b in pr:
            if f.setdefault(a[i], b[j]) != b[j] or g.setdefault(b[j], a[i]) != a[i]:
                return None
        return f

    def go(j, used, f):
        if j == n:
            S.append((used, f))
            return
        for i in range(n):
            if i not in used:
                g = mp(i, j, f)
                if g is not None:
                    go(j + 1, used + [i], g)
    go(0, [], {})
    pm, f = S[0]
    inv = {v: k for k, v in f.items()}
    o = ''
    for k in range(0, len(J['target']), n):
        w = [''] * n
        for j in range(n):
            w[pm[j]] = inv[J['target'][k + j]]
        o += ''.join(w)
    A0 = o[:J['length']]
    C = R[1]['observations'][0]['json']
    al = C['alphabet']
    L = C['original_length']

    def ed(a, b):
        p = list(range(len(b) + 1))
        for i, x in enumerate(a):
            q = [i + 1]
            for j, y in enumerate(b):
                q.append(min(p[j] + (x != y), p[j + 1] + 1, q[j] + 1))
            p = q
        return p[-1]
    out = {}
    for r in C['records']:
        c = max(r['copies'], key=len)
        base = {c[:i] + c[i + 1:] for i in range(len(c))} if len(c) > L else {c[:i] + a + c[i:] for i in range(L) for a in al}
        sol = {t for b in base for i in range(L) for a in al for t in [b[:i] + a + b[i + 1:]] if zlib.crc32(t.encode()) == r['crc32'] and all((ed(t, k) <= 2 for k in r['copies']))}
        out[r['index']] = sol.pop()
    A1 = ''.join((out[i] for i in sorted(out)))
    return [A0, A1]


# Record 14: Transposed Bitplanes / False Plates
def record14(R):
    O = R[0]['observations']
    C = O[0]['json']
    T = C['samples']
    n = C['size']
    z = bytearray(n)
    for j in range(8):
        s, i, p = max(((sum((a >> i & 1 ^ p == b >> j & 1 for a, b in T)), i, p) for i in range(8) for p in (0, 1)))
        d = base64.b64decode(O[j + 1]['base64'])
        bits = b''
        for k in range(0, len(d), 5):
            b, c = struct.unpack('<BI', d[k:k + 5])
            bits += bytes([b]) * c
        for k in range(n):
            z[k] |= (bits[k] ^ p) << i
    A0 = bytes(z[256:304]).decode()
    O = {x['name']: x for x in R[1]['observations']}
    C = O['plate-card.json']['json']
    fr = {}
    im = lambda n: np.array(Image.open(io.BytesIO(base64.b64decode(O[n]['base64']))).convert('RGB'))[:, :, ::-1].astype(int)
    for k in range(4):
        E = im(f'plate-{k}-exposed.bmp')
        F = im(f'plate-{k}-reference.bmp')
        h, w = F.shape[:2]
        P = [[(x, y) for y, x in np.argwhere((F == c).all(2)).tolist()] for c in C['fiducial_bgr']]
        D = (E ^ F) & 1
        for o, a, b in itertools.product(*P):
            u = (a[0] - o[0], a[1] - o[1])
            v = (b[0] - o[0], b[1] - o[1])
            if u[0] * v[0] + u[1] * v[1] or abs(u[0]) + abs(u[1]) != abs(v[0]) + abs(v[1]) or (u[0] and u[1]) or (v[0] and v[1]):
                continue
            pt = lambda x, y: (o[0] + x * u[0] + y * v[0], o[1] + x * u[1] + y * v[1])
            q = pt(15, 15)
            if not (0 <= q[0] < w and 0 <= q[1] < h):
                continue
            for c in range(3):
                bits = []
                for y in range(1, 16):
                    for x in range(1, 16):
                        X, Y = pt(x, y)
                        bits.append(int(D[Y, X, (x + 2 * y + c) % 3]))
                f = int(''.join(map(str, bits[:208])), 2).to_bytes(26, 'big')
                if zlib.crc32(f[:22]) == int.from_bytes(f[22:], 'big'):
                    fr.setdefault(f[0], set()).add(f[2:22])
    for t in itertools.product(*[fr[i] for i in range(3)]):
        s = b''.join(t)
        if zlib.crc32(s) == C['combined_crc32']:
            A1 = s.decode()
    return [A0, A1]


# Record 15: Rotated Bit Bus / Chirp Alphabet
def record15(R):
    J = R[0]['observations'][0]['json']
    P = J['probes']
    W = 32
    m = []
    for j in range(W):
        s = sorted(((sum((a >> i & 1 ^ p == b >> j & 1 for a, b in P)), i, p) for i in range(W) for p in (0, 1)), reverse=True)
        m.append(s[0])
    o = b''
    for t in J['target']:
        v = 0
        for j, (_, i, p) in enumerate(m):
            v |= (t >> j & 1 ^ p) << i
        o += v.to_bytes(4, 'little')
    o = o.rstrip(b'\x00')
    A0 = o.decode()
    J = R[1]['observations'][0]['json']
    N = len(J['pilot']) // 32
    p = np.array(J['pilot'], float).reshape(32, N)
    r = np.array(J['recording'], float).reshape(-1, N)
    t = np.arange(N) / N

    def slopes(X):
        s = np.arange(-16, 17)
        return np.array([abs((X * np.exp(-2j * np.pi * (14 * t + k * t * t / 2))).sum(1)) for k in s]).argmax(0)
    D = {int(k): c for k, c in zip(slopes(p), J['alphabet'])}
    A1 = ''.join((D[int(k)] for k in slopes(r)))
    return [A0, A1]


# Record 16: Twin Choirs / Textile Codec
def record16(R):
    J = R[0]['observations'][0]['json']
    q = J['modulus']
    d = J['degree_each']
    rows = [(r['x'], r['unordered_pair']) for r in J['rows'] if r['unordered_pair'] and None not in r['unordered_pair']]

    def interp(pt):
        n = len(pt)
        c = [0] * n
        for i, (a, y) in enumerate(pt):
            P = [1]
            D = 1
            for j, (b, _) in enumerate(pt):
                if i != j:
                    P = [((P[k - 1] if k else 0) - b * (P[k] if k < len(P) else 0)) % q for k in range(len(P) + 1)]
                    D = D * (a - b) % q
            f = y * pow(D, -1, q)
            c = [(u + f * v) % q for u, v in zip(c, P)]
        return c
    ev = lambda c, x: sum((v * pow(x, k, q) for k, v in enumerate(c))) % q
    random.seed(3)
    S = [(x, sum(p) % q) for x, p in rows]
    while 1:
        s = interp(random.sample(S, d + 1))
        bad = [x for x, y in S if ev(s, x) != y]
        if len(bad) <= J['bad_pairs']:
            break
    good = [(x, p) for x, p in rows if x not in bad]
    P = interp([(x, p[0] * p[1] % q) for x, p in good[:2 * d + 1]])
    assert all((ev(P, x) == p[0] * p[1] % q for x, p in good))
    D = [(sum((s[i] * s[k - i] for i in range(k + 1) if i <= d and k - i <= d)) - 4 * P[k]) % q for k in range(2 * d + 1)]
    r = [0] * (d + 1)
    r[d] = next((v for v in range(q) if v * v % q == D[2 * d]))
    iv = pow(2 * r[d], -1, q)
    for k in range(d - 1, -1, -1):
        r[k] = (D[d + k] - sum((r[i] * r[d + k - i] for i in range(k + 1, d)))) * iv % q
    h = pow(2, -1, q)
    f = [(a + b) * h % q for a, b in zip(s, r)]
    g = [(a - b) * h % q for a, b in zip(s, r)]
    assert all((sorted((ev(f, x), ev(g, x))) == sorted(p) for x, p in good))
    f, g = sorted((f, g))
    A0 = '|'.join((','.join(map(str, v)) for v in (f, g, sorted(bad))))
    O = {x['name']: x for x in R[1]['observations']}
    C = O['archive-card.json']['json']
    K = O['codec-calibration.json']['json']
    tab = {}
    for w in K['witnesses']:
        v, c = Counter(w['observations']).most_common(1)[0]
        assert c >= 3
        tab[w['index']] = v
    T0 = [tab[i] for i in range(len(tab))]
    B = set()
    for n, x in O.items():
        if not n.endswith('.dat'):
            continue
        b = base64.b64decode(x['base64'])
        crc, sz, par = struct.unpack('>IHB', b[:7])
        rs = b[7:]
        if len(rs) % 2 or sum(rs[::2]) != sz or 0 in rs[::2] or (max(rs[1::2]) >= len(T0)):
            continue
        ix = [i for c, i in zip(rs[::2], rs[1::2]) for _ in range(c)]
        t = T0[:]
        L = []
        for i in ix:
            v = t.pop(i)
            t.insert(0, v)
            L.append(v)
        o = sorted(range(sz), key=lambda i: (L[i], i))
        for st in range(sz):
            k = st
            out = []
            for _ in range(sz):
                k = o[k]
                out.append(L[k])
            if zlib.crc32(bytes(out)) == crc:
                B.add((crc, par, bytes(out)))
                break
    by = defaultdict(list)
    for c, p, t in sorted(B, key=lambda z: z[2]):
        by[int(t[:2])].append((c, p, t))

    def go(i, par, ch):
        if i == C['parts']:
            if ch[-1][0] != C['terminal_crc32']:
                return
            for z in (b''.join((t for _, _, t in ch)), b''.join((t[3:] for _, _, t in ch))):
                if hashlib.sha256(z).hexdigest() == C['archive_sha256']:
                    yield b''.join((t[3:] for _, _, t in ch)).decode()
            return
        for q_ in by[i]:
            if q_[1] == par:
                yield from go(i + 1, q_[0] & 255, ch + [q_])
    A = list(go(0, 0, []))
    return [A0, A[0]]


def main():
    token, inner = outer_layer(open(sys.argv[1], 'rb').read())
    print('[+] token', token, flush=True)
    prev, recs = inner_radio(inner)
    print('[+]', prev.decode(), len(recs), 'records', flush=True)
    solvers = [globals()[f'record{i}'] for i in range(1, 17)]
    for i, solve in enumerate(solvers, 1):
        answers = solve(puzzles(open_record(i, recs[i - 1], prev)))
        prev = '\n'.join(answers).encode()
        print(f'[+] record {i:2d} solved', flush=True)
    # a single wrong answer above makes this last decrypt fail
    print('[+] FLAG', open_record(17, recs[16], prev).decode())


if __name__ == '__main__':
    main()
